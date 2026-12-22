"""Load agent instructions from Markdown files.

Every agent's behavioural instructions live in ``backend/study_agent/prompts``
as Markdown; no long prompt strings are embedded in Python source files.
Templates use ``$name`` placeholders (``string.Template``) so LaTeX braces and
JSON examples remain untouched.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from string import Template

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    path = PROMPTS_DIR / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Study Agent prompt file is missing: {path}")
    return path.read_text(encoding="utf-8").strip()


def render_prompt(name: str, **values: str) -> str:
    return Template(load_prompt(name)).safe_substitute(values)


def prompt_names() -> list[str]:
    return sorted(path.stem for path in PROMPTS_DIR.glob("*.md"))
