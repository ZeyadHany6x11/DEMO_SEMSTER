"""SEMSTER Study Agent: modular, file-scoped study assistant backend.

Each capability lives in its own module under ``agents/``. Shared concerns
(model access, embeddings, retrieval, persistence, ingestion) live in the
sibling modules so agents never duplicate provider or storage logic.
"""

from __future__ import annotations

__all__ = ["__version__"]
__version__ = "0.1.0"
