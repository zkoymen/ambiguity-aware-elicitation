"""Load prompt templates from prompts/.

A template file has a `# system` and a `# user` section. Placeholders are written
as {{name}} so that JSON examples inside a prompt need no escaping.
"""

from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path

from .config import REPO_ROOT

PROMPT_DIR = REPO_ROOT / "prompts"
_SECTION_RE = re.compile(r"^# (system|user)\s*$", re.MULTILINE)
_SLOT_RE = re.compile(r"\{\{(\w+)\}\}")


@lru_cache(maxsize=None)
def _load(name: str) -> tuple[str, str]:
    text = (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    parts = _SECTION_RE.split(text)
    sections = dict(zip(parts[1::2], (p.strip() for p in parts[2::2])))
    if set(sections) != {"system", "user"}:
        raise ValueError(f"prompts/{name}.md needs exactly a '# system' and a '# user' section")
    return sections["system"], sections["user"]


def render(name: str, **slots: str) -> list[dict[str, str]]:
    system, user = _load(name)

    def fill(match: re.Match) -> str:
        key = match.group(1)
        if key not in slots:
            raise KeyError(f"prompts/{name}.md expects a value for {{{{{key}}}}}")
        return str(slots[key])

    return [
        {"role": "system", "content": _SLOT_RE.sub(fill, system)},
        {"role": "user", "content": _SLOT_RE.sub(fill, user)},
    ]


def version(name: str) -> str:
    """Short content hash, recorded in run traces to tie results to prompt text."""
    data = (PROMPT_DIR / f"{name}.md").read_bytes()
    return hashlib.sha256(data).hexdigest()[:10]
