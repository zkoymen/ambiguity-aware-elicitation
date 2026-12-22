"""Deterministic vagueness checks that complement the model's own issue detection.

The term list collects unverifiable wording of the kind ISO/IEC/IEEE 29148 asks
specification writers to avoid. A statement that uses one of them without a
number nearby gets a `vague` issue, unless the model already raised one.
"""

from __future__ import annotations

import re

from .ledger import Issue, Ledger

VAGUE_TERMS = (
    "adequate", "appropriate", "as needed", "as appropriate", "best", "better", "clean",
    "easy", "easily", "efficient", "fast", "few", "flexible", "good", "if possible",
    "intuitive", "many", "maximize", "minimal", "minimize", "modern", "nice", "normal",
    "quick", "quickly", "rapid", "reasonable", "robust", "seamless", "several", "simple",
    "some", "sufficient", "typical", "user-friendly", "user friendly", "various", "etc",
)

_TERM_RE = re.compile(r"\b(" + "|".join(re.escape(t) for t in VAGUE_TERMS) + r")\b", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\d")


def vague_terms(statement: str) -> list[str]:
    """Vague terms in `statement`, ignoring statements that already carry a number."""
    if _NUMBER_RE.search(statement):
        return []
    return sorted({m.group(1).lower() for m in _TERM_RE.finditer(statement)})


def flag_vague_entries(ledger: Ledger, turn: int) -> list[Issue]:
    """Add a `vague` issue to entries written in `turn` that use vague wording."""
    added = []
    for entry in ledger.entries:
        if entry.turn != turn:
            continue
        terms = vague_terms(entry.statement)
        if not terms:
            continue
        if any(i.target == entry.id and i.kind == "vague" for i in ledger.issues):
            continue
        area = ledger.area(entry.area)
        issue = Issue(
            id=ledger._next_id("I", [i.id for i in ledger.issues]),
            kind="vague",
            target=entry.id,
            detail=f"uses unverifiable wording: {', '.join(terms)}",
            importance=area.importance if area else 2,
        )
        ledger.issues.append(issue)
        added.append(issue)
    return added
