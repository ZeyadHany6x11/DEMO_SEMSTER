"""Central configuration for the Study Agent.

The Study Agent is scoped to the Qwen model configured in the project. Reuse
the existing provider key (APINEX_API_KEY, or OPENAI_API_KEY when that is the
configured alias); never hard-code or log the secret.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
RAG_ASSETS_DIR = BACKEND_DIR / "rag_assets"
RAG_VENDOR_DIR = BACKEND_DIR / "rag_vendor"
DEFAULT_DATA_DIR = BACKEND_DIR / ".data"

load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(PROJECT_DIR / ".env", override=False)


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else default


STUDY_DB_PATH = _env_path("SEMSTER_STUDY_DB", DEFAULT_DATA_DIR / "study_agent.sqlite3")
STUDY_FILES_DIR = _env_path("SEMSTER_STUDY_FILES", DEFAULT_DATA_DIR / "study_files")
STUDY_ARTIFACTS_DIR = _env_path("SEMSTER_STUDY_ARTIFACTS", DEFAULT_DATA_DIR / "study_artifacts")

QWEN_BASE_URL = os.environ.get("QWEN_API_BASE_URL", "https://api.apinex.bond/v1")
QWEN_MODEL = os.environ.get("QWEN_MODEL", "free/qwen4-35B-A3B")

MAX_UPLOAD_BYTES = int(os.environ.get("SEMSTER_STUDY_MAX_UPLOAD_BYTES", str(25 * 1024 * 1024)))
MAX_MESSAGE_CHARS = 4000

# Format -> stored file type label used by the UI.
SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".pptx": "pptx",
    ".txt": "txt",
    ".md": "md",
    ".markdown": "md",
    ".csv": "csv",
    ".json": "json",
    ".xlsx": "xlsx",
    ".html": "html",
    ".htm": "html",
    ".png": "image",
    ".jpg": "jpeg",
    ".jpeg": "image",
}


def api_key() -> str | None:
    """Return the existing provider key without adding new secret names."""

    key = os.environ.get("APINEX_API_KEY") or os.environ.get("OPENAI_API_KEY")
    return key.strip() if key and key.strip() else None


def ensure_vendor_path() -> None:
    """Expose the project-vendored LangChain/LangGraph packages to imports."""

    import sys

    vendor = str(RAG_VENDOR_DIR)
    if RAG_VENDOR_DIR.is_dir() and vendor not in sys.path:
        sys.path.insert(0, vendor)


def redact(text: str) -> str:
    """Remove configured secrets from a short error summary."""

    summary = " ".join(str(text).split())
    for name in ("APINEX_API_KEY", "OPENAI_API_KEY", "SEMSTER_ADMIN_TOKEN", "TAVILY_API_KEY", "EXA_API_KEY"):
        secret = os.environ.get(name)
        if secret:
            summary = summary.replace(secret, "[redacted]")
    return summary[:400]
