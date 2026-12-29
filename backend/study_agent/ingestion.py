"""File parsing, structure-aware chunking, and ingestion for study materials.

Optional format libraries are imported lazily. If a parser is unavailable the
file is marked ``FAILED`` with a clear message; we never mark a file READY
unless text was actually extracted and indexed.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from . import embeddings, store
from .config import redact


class UnsupportedFormat(RuntimeError):
    pass


@dataclass
class ExtractedPage:
    text: str
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None


@dataclass
class Chunk:
    content: str
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in {"script", "style"}:
            self._skip += 1
        if tag in {"p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        return re.sub(r"[ \t]+", " ", "".join(self.parts)).strip()


def _read_text(path: Path) -> str:
    """Decode text files, including legacy Arabic (Windows-1256) files."""

    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1256"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _extract_pdf(path: Path) -> list[ExtractedPage]:
    try:
        import fitz  # type: ignore[import-not-found]

        document = fitz.open(path)
        pages = [
            ExtractedPage(text=(page.get_text("text") or "").strip(), page_number=index + 1)
            for index, page in enumerate(document)
        ]
        document.close()
        return [page for page in pages if page.text]
    except ImportError:
        pass
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]

        reader = PdfReader(str(path))
        pages = []
        for index, page in enumerate(reader.pages):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(ExtractedPage(text=text, page_number=index + 1))
        return pages
    except ImportError as exc:
        raise UnsupportedFormat(
            "PDF parsing requires PyMuPDF (fitz) or pypdf in the backend environment."
        ) from exc


def _extract_docx(path: Path) -> list[ExtractedPage]:
    try:
        from docx import Document  # type: ignore[import-not-found]
    except ImportError as exc:
        raise UnsupportedFormat("DOCX parsing requires python-docx in the backend environment.") from exc
    document = Document(str(path))
    parts: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (paragraph.style.name if paragraph.style is not None else "") or ""
        if style.lower().startswith("heading"):
            parts.append(f"## {text}")
        else:
            parts.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    text = "\n\n".join(parts).strip()
    return [ExtractedPage(text=text)] if text else []


def _extract_pptx(path: Path) -> list[ExtractedPage]:
    try:
        from pptx import Presentation  # type: ignore[import-not-found]
    except ImportError as exc:
        raise UnsupportedFormat("PPTX parsing requires python-pptx in the backend environment.") from exc
    presentation = Presentation(str(path))
    pages: list[ExtractedPage] = []
    for index, slide in enumerate(presentation.slides, start=1):
        texts: list[str] = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and str(shape.text).strip():
                texts.append(str(shape.text).strip())
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                texts.append(f"Notes: {notes}")
        text = "\n\n".join(texts).strip()
        if text:
            pages.append(ExtractedPage(text=text, slide_number=index))
    return pages


def _extract_xlsx(path: Path) -> list[ExtractedPage]:
    try:
        from openpyxl import load_workbook  # type: ignore[import-not-found]
    except ImportError as exc:
        raise UnsupportedFormat("XLSX parsing requires openpyxl in the backend environment.") from exc
    workbook = load_workbook(filename=str(path), read_only=True, data_only=True)
    pages: list[ExtractedPage] = []
    for sheet in workbook.worksheets:
        rows: list[str] = []
        for row in sheet.iter_rows(values_only=True):
            values = [str(value) for value in row if value is not None]
            if values:
                rows.append(" | ".join(values))
        if rows:
            pages.append(ExtractedPage(text="\n".join(rows), sheet_name=sheet.title))
    workbook.close()
    return pages


def _extract_csv(path: Path) -> list[ExtractedPage]:
    text = _read_text(path)
    reader = csv.reader(io.StringIO(text))
    rows = [" | ".join(cell.strip() for cell in row if cell.strip()) for row in reader]
    rows = [row for row in rows if row]
    return [ExtractedPage(text="\n".join(rows))] if rows else []


def _extract_html(path: Path) -> list[ExtractedPage]:
    parser = _HTMLText()
    parser.feed(_read_text(path))
    text = parser.text()
    return [ExtractedPage(text=text)] if text else []


def _extract_json(path: Path) -> list[ExtractedPage]:
    try:
        data = json.loads(_read_text(path))
        text = json.dumps(data, ensure_ascii=False, indent=2)
    except json.JSONDecodeError:
        text = _read_text(path)
    return [ExtractedPage(text=text)] if text.strip() else []


def extract_pages(path: Path, filename: str) -> list[ExtractedPage]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        pages = _extract_pdf(path)
        if not pages:
            raise UnsupportedFormat(
                "No extractable text was found in this PDF. It looks scanned or "
                "image-only, and OCR is not configured. Upload a text-based PDF, "
                "DOCX, PPTX, or text file instead."
            )
        return pages
    if suffix == ".docx":
        return _extract_docx(path)
    if suffix == ".pptx":
        return _extract_pptx(path)
    if suffix == ".xlsx":
        return _extract_xlsx(path)
    if suffix == ".csv":
        return _extract_csv(path)
    if suffix in {".html", ".htm"}:
        return _extract_html(path)
    if suffix == ".json":
        return _extract_json(path)
    if suffix in {".txt", ".md", ".markdown"}:
        text = _read_text(path).strip()
        return [ExtractedPage(text=text)] if text else []
    if suffix in {".png", ".jpg", ".jpeg"}:
        raise UnsupportedFormat(
            "Image OCR is not configured. Upload a text-based PDF, DOCX, PPTX, or text file instead."
        )
    raise UnsupportedFormat(f"Unsupported file type: {suffix or 'unknown'}")


_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
_TITLE_LINE = re.compile(r"^[A-Z][^.!?]{2,70}$")


def _split_blocks(text: str) -> list[str]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n+", text) if block.strip()]
    return blocks or ([text.strip()] if text.strip() else [])


def _hard_split(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split an oversize unit at word boundaries, then by characters.

    Guarantees every piece fits ``max_chars`` even for a 10k-character
    token with no spaces or punctuation, with a small overlap so context
    is not lost at the seam.
    """

    if len(text) <= max_chars:
        return [text]
    overlap = max(0, min(overlap, max_chars // 4))
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):
            boundary = text.rfind(" ", start + max_chars // 2, end)
            if boundary > start:
                end = boundary
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
        # Snap the overlap start to a word boundary when possible.
        space = text.find(" ", start, end)
        if space != -1:
            start = space + 1
    return pieces


def _split_long_block(block: str, max_chars: int) -> list[str]:
    if len(block) <= max_chars:
        return [block]
    # Keep line structure (headings, lists, code) instead of flattening the
    # block into one paragraph; only over-long lines are sentence-split.
    units: list[str] = []
    for line in block.splitlines():
        line = line.rstrip()
        if not line.strip():
            continue
        if len(line) <= max_chars:
            units.append(line)
            continue
        for sentence in re.split(r"(?<=[.!?؟])\s+", line):
            sentence = sentence.strip()
            if sentence:
                units.extend(_hard_split(sentence, max_chars, overlap=160))
    pieces: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n{unit}" if current else unit
        if len(candidate) > max_chars and current:
            pieces.append(current.strip())
            current = unit
        else:
            current = candidate
    if current.strip():
        pieces.append(current.strip())
    return pieces or _hard_split(block, max_chars, overlap=160)


def chunk_pages(pages: list[ExtractedPage], max_chars: int = 1400, overlap: int = 160) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        blocks = _split_blocks(page.text)
        current = ""
        section: str | None = None
        block_sections: list[tuple[str, str | None]] = []
        for block in blocks:
            first_line = block.splitlines()[0].strip() if block.splitlines() else ""
            match = _HEADING.match(first_line)
            block_section = section
            if match:
                section = match.group(2).strip()[:120]
                block_section = section
            elif len(first_line) <= 70 and _TITLE_LINE.match(first_line) and not first_line.endswith(":"):
                # Treat short standalone title lines as section labels too.
                if len(block.splitlines()) == 1 or len(block) < 120:
                    section = first_line[:120]
                    block_section = section
            for piece in _split_long_block(block, max_chars):
                block_sections.append((piece, block_section))

        for piece, block_section in block_sections:
            candidate = f"{current}\n\n{piece}".strip() if current else piece
            if len(candidate) > max_chars and current:
                chunks.append(
                    Chunk(
                        content=current.strip(),
                        page_number=page.page_number,
                        slide_number=page.slide_number,
                        sheet_name=page.sheet_name,
                        metadata={"section": _section_of(current, block_section)},
                    )
                )
                tail = current[-overlap:] if overlap and len(current) > overlap else ""
                if tail and " " in tail:
                    tail = tail.split(" ", 1)[1]  # start at a word boundary
                # The overlap must never push the chunk past max_chars.
                room = max_chars - len(piece) - 2
                tail = tail[-room:] if room > 0 else ""
                current = f"{tail}\n\n{piece}".strip() if tail else piece
            else:
                current = candidate
        if current.strip():
            chunks.append(
                Chunk(
                    content=current.strip(),
                    page_number=page.page_number,
                    slide_number=page.slide_number,
                    sheet_name=page.sheet_name,
                    metadata={"section": _section_of(current, section)},
                )
            )
    return chunks


def _section_of(text: str, fallback: str | None) -> str | None:
    for line in text.splitlines():
        match = _HEADING.match(line.strip())
        if match:
            return match.group(2).strip()[:120]
    return fallback


def _outline_from_chunks(chunks: list[Chunk]) -> list[str]:
    topics: list[str] = []
    for chunk in chunks:
        section = (chunk.metadata or {}).get("section")
        if section and section not in topics:
            topics.append(section)
    if len(topics) < 2:
        for chunk in chunks:
            first_line = chunk.content.splitlines()[0].strip() if chunk.content else ""
            if 3 <= len(first_line) <= 70 and first_line not in topics:
                topics.append(first_line[:70])
            if len(topics) >= 5:
                break
    return topics[:8]


def ingest_file_safely(owner_id: str, file_id: str, path: Path, filename: str) -> None:
    """Background ingestion entry point; failures are persisted as FAILED."""

    try:
        ingest_file(owner_id, file_id, path, filename)
    except UnsupportedFormat as exc:
        store.update_file_status(owner_id, file_id, "FAILED", error=redact(str(exc)))
    except Exception as exc:  # pragma: no cover - defensive boundary for workers
        store.update_file_status(owner_id, file_id, "FAILED", error=redact(f"Processing failed: {exc}"))


def ingest_file(owner_id: str, file_id: str, path: Path, filename: str) -> None:
    store.update_file_status(owner_id, file_id, "PROCESSING")
    pages = extract_pages(path, filename)
    if not pages:
        raise UnsupportedFormat("No extractable text was found in this file.")
    chunks = chunk_pages(pages)
    if not chunks:
        raise UnsupportedFormat("The file did not contain enough text to index.")

    vectors = embeddings.embed_texts([chunk.content for chunk in chunks])
    store.replace_chunks(owner_id, file_id, chunks, vectors)

    page_count = max(
        [page.page_number for page in pages if page.page_number]
        or [page.slide_number for page in pages if page.slide_number]
        or [len(pages)]
    )
    status = "READY" if vectors is not None else "PARTIALLY_PROCESSED"
    error = None if vectors is not None else "Stored with keyword search only; BGE-M3 embeddings were unavailable."
    store.update_file_status(owner_id, file_id, status, page_count=page_count, error=error)
    store.seed_progress(owner_id, file_id, _outline_from_chunks(chunks))
