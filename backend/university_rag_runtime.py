"""Load the existing Agentic RAG notebook without changing its source files."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from backend.university_records import structured_university_lookup


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_RAG_ROOT = BACKEND_DIR / "rag_assets"
DEFAULT_RAG_SITE_PACKAGES = BACKEND_DIR / "rag_vendor"
NOTEBOOK_NAME = "university_agentic_rag.ipynb"
EMBEDDING_MODEL = "BAAI/bge-m3"
CHAT_MODEL = "free/muse-spark-1.3"
RESPONSE_STYLE_GUIDANCE = """## Answer presentation
- Keep the existing language, accuracy, retrieval, and conversation rules above.
- Reply in the same language as the question. Write natural, polished English or Arabic with clear spacing and readable Markdown.
- Start with the direct answer. Use a short, useful heading and concise bullets for multi-part answers; use a table only for complete lists or comparisons supported by records.
- Bold key course codes, credit-hour totals, and requirements sparingly. Avoid filler, repeated conclusions, decorative symbols, raw JSON, and internal tool descriptions.
- The interface displays verified source cards under the answer. Do not invent inline document titles, filenames, or page numbers, and avoid repeating a citation in the answer when the source card already identifies it.
- Keep course codes, amounts, program names, and official facts exactly as retrieved. Never fill gaps to make an answer look complete; say what the records do not specify.
- If a student field is blank or null, state only that it is not listed in the record. Do not infer why it is missing or predict what will happen later.
- Do not suggest offices, procedures, deadlines, or next steps unless a retrieved university record explicitly supports them.
- For a simple one-field question, answer that field directly and omit unrelated student details.
- Keep the answer focused and helpful. Do not narrate hidden reasoning or tool activity; the interface shows progress separately."""
RETRIEVAL_POLICY = """## Retrieval policy and private student context
- The Python router handles ordinary factual questions with Structured Lookup from the official SQLite records first.
- Descriptive and open-ended course-content questions use the hybrid keyword and semantic results supplied to you.
- Use your search tools for Agentic RAG only when the question actually needs multiple coordinated lookups, such as a personalized next-term recommendation that depends on the student's grades and course prerequisites.
- An authenticated student's academic record may be included with a request. It belongs only to that student. Use it for relevant personalization, never infer or reveal another student's record, and do not repeat private fields unless the student asks.
- Report the stored GPA value; the database has no supplied official formula for recalculating it. For course planning, distinguish recorded prerequisite checks from official registration eligibility, which is not established by this prototype.
- Never describe tool calls, searches, internal steps, or hidden reasoning in the answer. The interface shows progress separately."""

load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(BACKEND_DIR.parent / ".env", override=False)
_rag_site_packages = Path(
    DEFAULT_RAG_SITE_PACKAGES
).expanduser().resolve()
if _rag_site_packages.is_dir() and str(_rag_site_packages) not in sys.path:
    sys.path.insert(0, str(_rag_site_packages))

from sqlitesearch import TextSearchIndex


def _local_database_uri(path: Path) -> str:
    return f"{path.resolve().as_uri()}?mode=ro"


class ReadOnlyTextSearchIndex(TextSearchIndex):
    """Keep the notebook's TextSearchIndex search behavior on a read-only DB."""

    database_override: Path | None = None

    def __init__(self, *args: Any, db_path: str = "sqlitesearch.db", **kwargs: Any) -> None:
        path = self.database_override or Path(db_path)
        if not path.is_absolute():
            path = Path.cwd() / path
        super().__init__(*args, db_path=_local_database_uri(path), **kwargs)

    def _init_db(self) -> None:
        # The source notebook's constructor normally issues CREATE IF NOT EXISTS.
        # The database already exists, so opening this integration must not write.
        return None

    def _get_conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, "conn"):
            connection = sqlite3.connect(
                self.db_path,
                uri=True,
                timeout=15,
                check_same_thread=False,
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only = ON")
            self._local.conn = connection
        return self._local.conn


@dataclass
class RagRuntime:
    """The single loaded agent and tools shared by backend requests."""

    namespace: dict[str, Any]
    agent: Any
    tools: tuple[Any, ...]
    model: Any

    @classmethod
    def load(cls, rag_root: Path | None = None) -> "RagRuntime":
        root = (rag_root or DEFAULT_RAG_ROOT).expanduser().resolve()
        notebook_path = root / NOTEBOOK_NAME
        database_path = root / "university_keyword_index.db"
        embeddings_path = root / "university_embeddings.npz"
        helper_path = root / "university_assistant_instructions.py"
        model_path = root / "bge-m3"
        required = (notebook_path, database_path, embeddings_path, helper_path)
        missing = [str(path) for path in required if not path.is_file()]
        if not model_path.is_dir():
            missing.append(str(model_path))
        if missing:
            raise RuntimeError(f"The local university assistant files are missing: {', '.join(missing)}")

        load_dotenv(root / ".env", override=False)
        load_dotenv(BACKEND_DIR / ".env", override=False)
        load_dotenv(BACKEND_DIR.parent / ".env", override=False)
        api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("APINEX_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY or APINEX_API_KEY is missing. Add the key to the SEMSTER project .env file, then restart the backend."
            )
        # The existing Agentic RAG notebook reads OPENAI_API_KEY, while the SEMSTER
        # project stores its APInex-compatible key as APINEX_API_KEY.
        if not os.environ.get("OPENAI_API_KEY"):
            os.environ["OPENAI_API_KEY"] = api_key

        # Ensure both Transformers and Hugging Face Hub fail locally if the
        # already-downloaded model is incomplete; startup never fetches weights.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"

        try:
            notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Could not read the existing agent notebook at {notebook_path}: {exc}") from exc

        cells = notebook.get("cells", [])
        required_cells = {
            0: "SentenceTransformer",
            1: "university_embeddings.npz",
            2: "TextSearchIndex",
            4: 'SentenceTransformer("BAAI/bge-m3")',
            6: "search_university",
            7: "ChatOpenAI",
            8: "create_agent",
        }
        for index, marker in required_cells.items():
            source = "".join(cells[index].get("source", [])) if index < len(cells) else ""
            if index >= len(cells) or marker not in source:
                raise RuntimeError(
                    f"{NOTEBOOK_NAME} no longer matches the expected Agentic RAG cell {index}. "
                    "Review the notebook before starting the integration backend."
                )
            if index == 7 and f'model="{CHAT_MODEL}"' not in source:
                raise RuntimeError(f"Configure {CHAT_MODEL} in notebook cell 7 before starting SEMSTER AI.")

        namespace: dict[str, Any] = {
            "__name__": "semster_existing_agentic_rag",
            "__file__": str(notebook_path),
        }
        ReadOnlyTextSearchIndex.database_override = database_path
        rag_root_string = str(root)
        previous_cwd = Path.cwd()
        sys.path.insert(0, rag_root_string)
        try:
            os.chdir(root)
            for index in range(9):
                cell = cells[index]
                if cell.get("cell_type") != "code":
                    continue
                source = "".join(cell.get("source", []))
                if not source.strip():
                    continue

                if index == 2:
                    namespace["TextSearchIndex"] = ReadOnlyTextSearchIndex
                if index == 4:
                    try:
                        from sentence_transformers import SentenceTransformer as SentenceTransformerClass

                        def load_cached_model(name: str, *args: Any, **kwargs: Any) -> Any:
                            if name != EMBEDDING_MODEL:
                                raise RuntimeError(
                                    f"Only the existing local model {EMBEDDING_MODEL} is configured."
                                )
                            kwargs["local_files_only"] = True
                            return SentenceTransformerClass(str(model_path), *args, **kwargs)

                        namespace["SentenceTransformer"] = load_cached_model
                    except Exception as exc:
                        raise RuntimeError(
                            "Could not prepare local-only BGE-M3 loading. Confirm that "
                            "sentence-transformers is installed in the RAG environment."
                        ) from exc

                if index == 8:
                    original_instructions = namespace.get("instructions")
                    if not isinstance(original_instructions, str) or not original_instructions.strip():
                        raise RuntimeError("The existing Agentic RAG instructions could not be loaded.")
                    namespace["instructions"] = (
                        f"{original_instructions.rstrip()}\n\n{RETRIEVAL_POLICY}\n\n{RESPONSE_STYLE_GUIDANCE}"
                    )

                try:
                    exec(compile(source, f"{notebook_path}#cell-{index}", "exec"), namespace)
                except Exception as exc:
                    if index == 4:
                        raise RuntimeError(
                            "Could not load the project-local BGE-M3 model. "
                            "No model download was attempted. Restore the files in "
                            f"{model_path} and restart the backend."
                        ) from exc
                    if index == 2:
                        raise RuntimeError(
                            "Could not open the local university search index for read-only searches. "
                            "The integration does not create or rebuild the database."
                        ) from exc
                    raise RuntimeError(f"Could not initialize Agentic RAG notebook cell {index}: {exc}") from exc
        finally:
            os.chdir(previous_cwd)
            try:
                sys.path.remove(rag_root_string)
            except ValueError:
                pass

        embeddings = namespace.get("embeddings")
        metadata = namespace.get("metadata")
        if embeddings is None or metadata is None or len(embeddings) != len(metadata):
            raise RuntimeError("The existing embeddings and metadata are missing or have different document counts.")
        index = namespace.get("sqlite_index")
        if index is None or index.count() != 373:
            raise RuntimeError("The read-only SQLite index did not return the expected 373 existing documents.")
        agent = namespace.get("agent")
        tools = tuple(namespace.get("agent_tools", ()))
        if agent is None or len(tools) != 4:
            raise RuntimeError("The existing four-tool LangGraph agent did not initialize completely.")
        chat_model = namespace.get("llm")
        if chat_model is None:
            raise RuntimeError("The Muse Spark chat model did not initialize from the RAG notebook.")
        return cls(namespace=namespace, agent=agent, tools=tools, model=chat_model)

    def ask(
        self,
        student: dict[str, Any] | None,
        history: list[dict[str, str]],
        message: str,
    ) -> tuple[str, list[dict[str, str]]]:
        """Retrieve from SQLite first; use hybrid search for descriptions and the
        original agent only when the question needs several coordinated lookups."""
        mode = _retrieval_mode(message)
        student_text = _student_record_text(student)
        student_question = _asks_about_student(message)
        student_record = _student_source(student) if student and student_question else None

        if mode == "agentic":
            question = message
            if student_text:
                question += "\n\n[Authenticated student's academic record; private to this student. Use only when relevant.]\n" + student_text
            messages = [*history, {"role": "user", "content": question}]
            result = self.agent.invoke({"messages": messages})
            response_messages = result.get("messages", [])
            if not response_messages:
                raise RuntimeError("The university assistant returned no response messages.")
            answer = _message_text(response_messages[-1].content)
            sources = _sources_from_messages(response_messages[len(messages):])
            if student_record:
                sources.insert(0, student_record)
            if not answer:
                raise RuntimeError("The university assistant returned an empty answer.")
            return answer, sources

        program_id = _program_for_question(message, student.get("program_id") if student else None)
        records: list[dict[str, Any]]
        if mode == "hybrid":
            records = self._hybrid_search(message, program_id)
        else:
            records = structured_university_lookup(message, program_id=program_id)

        sources = [source for record in records if (source := _source_from_record(record))]
        if student_record:
            sources.insert(0, student_record)
        answer = self._answer_from_records(message, history, records, student_text)
        if not answer:
            raise RuntimeError("The university assistant returned an empty answer.")
        return answer, sources

    def _hybrid_search(self, query: str, program_id: str | None) -> list[dict[str, Any]]:
        keyword_tool = self.namespace["search_university"]
        keyword_args = {"query": query, "program_id": program_id, "num_results": 10} if program_id else {"query": query, "num_results": 10}
        keyword_results = _records_from_payload(keyword_tool.invoke(keyword_args))
        semantic_results = _records_from_payload(
            self.namespace["semantic_search"].invoke({"query": query, "top_k": 10})
        )
        scores: dict[str, tuple[float, dict[str, Any]]] = {}
        for ranked in (keyword_results, semantic_results):
            seen: set[str] = set()
            for rank, record in enumerate(ranked, start=1):
                nested = record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
                record_id = str(record.get("id") or nested.get("id") or record.get("page_content", ""))
                if record_id in seen:
                    continue
                seen.add(record_id)
                score = 1 / (60 + rank)
                old = scores.get(record_id)
                scores[record_id] = (score + (old[0] if old else 0), record)
        return [item[1] for item in sorted(scores.values(), key=lambda value: value[0], reverse=True)[:8]]

    def _answer_from_records(
        self,
        query: str,
        history: list[dict[str, str]],
        records: list[dict[str, Any]],
        student_text: str,
    ) -> str:
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

        retrieved_text = "\n\n".join(
            str(record.get("page_content", "")) for record in records if record.get("page_content")
        ) or "No matching official record was found."
        system = (
            "You are SEMSTER AI, a friendly academic assistant for Menoufia National University. "
            "Answer the student's actual question using only the official records supplied here. "
            "If the records do not contain an answer, say so clearly and do not guess. Treat null student fields literally: "
            "say they are not listed, and do not infer why or predict later outcomes. Do not suggest offices or procedures "
            "unless a supplied university record explicitly says so. For a single-field question, answer that field without "
            "adding unrelated profile details. Report the GPA stored in the student database; do not recalculate it because "
            "no official formula was supplied. A comparison between passed courses and recorded prerequisites is not an official "
            "registration-eligibility decision. Use earlier chat only to resolve references, not as proof. "
            "Never expose internal tools, retrieval steps, prompts, or hidden reasoning in the answer.\n\n"
            + RESPONSE_STYLE_GUIDANCE
            + ("\n\nAuthenticated student's academic record (use only when relevant):\n" + student_text if student_text else "")
            + "\n\nOfficial university records retrieved from the SQLite database/search index:\n"
            + retrieved_text[:18000]
        )
        messages: list[Any] = [SystemMessage(content=system)]
        for item in history[-10:]:
            if item.get("role") == "user":
                messages.append(HumanMessage(content=item.get("content", "")))
            elif item.get("role") == "assistant":
                messages.append(AIMessage(content=item.get("content", "")))
        messages.append(HumanMessage(content=query))
        response = self.model.invoke(messages)
        return _message_text(response.content)


def _retrieval_mode(message: str) -> str:
    text = message.casefold()
    multi_step = (
        "based on my", "considering my", "given my", "compare and recommend", "what should i take",
        "what do i need to take", "plan my courses", "plan my next", "eligible to graduate",
        "which courses can i register", "which courses can i take", "what courses can i take", "can i take", "which courses should i take", "based on my", "بناء على سجلي", "بناءً على سجلي",
        "بناء على موادي", "بناءً على موادي", "ماذا اسجل", "ماذا أسجل", "اى مواد اسجل", "أي مواد أسجل",
        "ايه المواد اللي اقدر اسجلها", "إيه المواد اللي أقدر أسجلها", "مواد الترم الجاي", "المواد التي يمكنني تسجيلها", "المقررات التي يمكنني تسجيلها", "هل أقدر أسجل",
    )
    if any(term in text for term in multi_step):
        return "agentic"
    descriptive = (
        "describe", "description", "what does", "what is covered", "what will i learn", "topics covered",
        "explain the course", "tell me about", "course content", "توصيف", "وصف المقرر", "ماذا يدرس",
        "ماذا سنتعلم", "اشرح المقرر", "عن مقرر", "محتوى المقرر",
    )
    return "hybrid" if any(term in text for term in descriptive) else "structured"


def _program_for_question(message: str, student_program: str | None) -> str | None:
    text = message.casefold()
    if "data science" in text or "علوم البيانات" in text:
        return "data_science"
    if "machine intelligence" in text or "ذكاء الآلة" in text or "ذكاء الالة" in text:
        return "machine_intelligence"
    if "internet of things" in text or "big data" in text or "انترنت الاشياء" in text or "إنترنت الأشياء" in text or any_word(text, "iot"):
        return "iot_big_data"
    return student_program


def any_word(text: str, word: str) -> bool:
    import re
    return bool(re.search(rf"\b{re.escape(word)}\b", text))


def _asks_about_student(message: str) -> bool:
    text = message.casefold()
    return any(term in text for term in (
        "my gpa", "my grades", "my academic", "my status", "my record", "my courses", "my progress",
        "what have i passed", "which courses have i passed", "have i passed", "what did i fail", "did i fail", "what am i enrolled", "my failed", "my passed", "my remaining",
        "which courses do i still need", "courses do i still need", "what courses are left", "remaining courses",
        "i failed", "i passed", "i retook", "retaken courses", "my attempts", "my enrollment", "my semester", "my current level", "my graduation",
        "am i graduated", "my transcript", "my current semester", "my current courses", "my level",
        "which courses can i take", "what courses can i take", "which courses can i register", "can i register", "can i take", "my prerequisites",
        "prerequisite for me", "eligible to graduate", "what should i take next", "my next semester", "next semester courses for me",
        "معدلي", "درجاتي", "سجلي الأكاديمي", "سجلي الاكاديمي", "حالتي الأكاديمية", "حالتي الاكاديمية",
        "موادي", "المواد التي نجحت", "المواد اللي نجحت", "المواد التي رسبت", "المواد اللي رسبت",
        "المواد المتبقية", "المقررات المتبقية", "الفصل الحالي", "مستواي", "تقدمي الدراسي", "تخرجي", "حالتي الجامعية",
        "نجحت في", "رسبت في", "أعدت مقرر", "اعدت مقرر", "المقررات المعادة", "محاولاتي", "مقرراتي الحالية",
        "اقدر اسجل", "أقدر أسجل", "المواد التي يمكنني تسجيلها", "المقررات التي يمكنني تسجيلها", "مواد الترم القادم", "مواد الفصل القادم",
        "المتطلبات السابقة لي", "هل استوفيت المتطلبات", "هل أستوفي المتطلبات", "ايه المواد اللي اقدر اخدها", "إيه المواد اللي أقدر أخدها",
    ))


def _student_record_text(student: dict[str, Any] | None) -> str:
    if not student:
        return ""
    fields = (
        "student_id", "display_name", "program_name", "program_name_ar", "academic_status",
        "enrollment_year", "current_level", "current_semester", "last_level_completed", "gpa", "gpa_scale", "graduation_year",
    )
    compact = {key: student.get(key) for key in fields}
    for field in ("passed_courses", "failed_courses", "course_attempts", "current_enrollments", "remaining_study_plan"):
        compact[field] = [
            {key: course.get(key) for key in (
                "course_code", "name_en", "name_ar", "outcome", "letter_grade", "grade_points",
                "attempt_number", "academic_term", "is_retake", "is_currently_enrolled",
                "prerequisite_status", "prerequisite_checks", "corequisite_checks",
            ) if course.get(key) is not None}
            for course in student.get(field, [])[:40]
        ]
    compact["record_classification"] = "synthetic_test_data"
    return json.dumps(compact, ensure_ascii=False)


def _student_source(student: dict[str, Any]) -> dict[str, str]:
    text = _student_record_text(student)
    name = _string(student.get("display_name")) or _string(student.get("student_id"))
    gpa = student.get("gpa")
    return {
        "id": f"student-record-{_string(student.get('student_id'))}",
        "title": f"Academic record · {name}",
        "type": "Student Record",
        "program": _string(student.get("program_name")),
        "location": "Student academic database",
        "reference": "Student academic database",
        "snippet": f"Academic status: {student.get('academic_status')}; GPA: {gpa if gpa is not None else 'not listed'}; program: {student.get('program_name')}.",
        "content": text,
    }


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [item.get("text", "") for item in content if isinstance(item, dict)]
        return "\n".join(part for part in parts if isinstance(part, str)).strip()
    return str(content).strip() if content is not None else ""


def _sources_from_messages(messages: list[Any]) -> list[dict[str, str]]:
    sources: list[dict[str, str]] = []
    seen: set[str] = set()
    for message in messages:
        if getattr(message, "type", None) != "tool":
            continue
        for record in _records_from_payload(getattr(message, "content", None)):
            source = _source_from_record(record)
            if source and source["id"] not in seen:
                seen.add(source["id"])
                sources.append(source)
    return sources


def _records_from_payload(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, str):
        try:
            return _records_from_payload(json.loads(payload))
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(payload, list):
        records: list[dict[str, Any]] = []
        for item in payload:
            records.extend(_records_from_payload(item))
        return records
    if not isinstance(payload, dict):
        return []
    if "page_content" in payload and ("id" in payload or "metadata" in payload):
        return [payload]
    records = []
    for value in payload.values():
        if isinstance(value, (dict, list)):
            records.extend(_records_from_payload(value))
    return records


def _source_from_record(record: dict[str, Any]) -> dict[str, str] | None:
    nested = record.get("metadata")
    metadata = {**record, **(nested if isinstance(nested, dict) else {})}
    source_id = _string(metadata.get("id"))
    content = _string(metadata.get("page_content"))
    if not source_id or not content:
        return None

    course_code = _string(metadata.get("course_code"))
    course_name = _string(metadata.get("course_name_en")) or _string(metadata.get("course_name_ar"))
    title = " · ".join(part for part in (course_code, course_name) if part)
    document_type = _string(metadata.get("document_type"))
    if not title and document_type == "study_plan":
        plan_parts = [
            _string(metadata.get("program_name_en"))
            or _string(metadata.get("program_id")),
            f"Level {_string(metadata.get('level'))}" if metadata.get("level") is not None else "",
            f"Semester {_string(metadata.get('semester'))}" if metadata.get("semester") is not None else "",
        ]
        title = " · ".join(part for part in plan_parts if part)
    if not title:
        title = (
            _string(metadata.get("title"))
            or _string(metadata.get("section_en"))
            or _string(metadata.get("section_ar"))
            or course_name
            or _string(metadata.get("program_name_en"))
            or _string(metadata.get("program_name_ar"))
            or source_id
        )

    page_values = metadata.get("source_pages")
    if page_values is None or page_values == "":
        page_values = metadata.get("source_page")
    pages = _string(page_values)

    return {
        "id": source_id,
        "title": title,
        "type": document_type.replace("_", " "),
        "program": _string(metadata.get("program_name_en"))
        or _string(metadata.get("program_name_ar"))
        or _string(metadata.get("program_id")),
        "location": f"Pages {pages}" if pages else "",
        "reference": _string(metadata.get("source_file")),
        "snippet": content[:420].rstrip() + ("…" if len(content) > 420 else ""),
        "content": content,
    }


def _string(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float)):
        return str(value).strip()
    if isinstance(value, list):
        return ", ".join(str(item) for item in value if item is not None).strip()
    return ""
