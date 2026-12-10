"""Value-versus-burden question selection and the stop rule.

Each open issue and each uncovered agenda area is a candidate question target.
A candidate's score approximates the value of asking about it (how much a wrong
guess would cost, by kind and importance) minus the burden of asking again about
something the stakeholder has already been asked. This follows the expected-value
view of clarification, with a redundancy cost on repeated targets, adapted to
requirements that have no fixed parameter domain.
"""

from __future__ import annotations

from dataclasses import dataclass

from .ledger import Ledger


@dataclass(frozen=True)
class Policy:
    questions_per_turn: int = 1
    min_turns: int = 3
    stop_threshold: float = 1.0
    redundancy_cost: float = 1.0
    max_asks_per_target: int = 2
    weight_conflict: float = 3.0
    weight_missing_detail: float = 2.0
    weight_vague: float = 1.5
    weight_open_area: float = 1.5


@dataclass(frozen=True)
class Candidate:
    target: str        # issue id or area name
    kind: str          # conflict | missing_detail | vague | area
    description: str
    score: float


def candidates(ledger: Ledger, policy: Policy) -> list[Candidate]:
    weights = {
        "conflict": policy.weight_conflict,
        "missing_detail": policy.weight_missing_detail,
        "vague": policy.weight_vague,
    }
    found: list[Candidate] = []

    for issue in ledger.open_issues():
        if issue.asked >= policy.max_asks_per_target:
            continue
        target_area = ledger.area(issue.target)
        if target_area is not None and target_area.status == "declined":
            continue
        entry = ledger.entry(issue.target)
        about = entry.statement if entry else issue.target
        score = weights[issue.kind] * issue.importance - policy.redundancy_cost * issue.asked
        found.append(
            Candidate(issue.id, issue.kind, f"{issue.detail} (about: {about})", score)
        )

    for area in ledger.areas:
        if area.status != "open" or area.asked >= policy.max_asks_per_target:
            continue
        score = policy.weight_open_area * area.importance - policy.redundancy_cost * area.asked
        found.append(Candidate(area.name, "area", f"not yet discussed: {area.name}", score))

    return sorted(found, key=lambda c: c.score, reverse=True)


def select(ledger: Ledger, policy: Policy, turn: int) -> list[Candidate]:
    """Targets for the next message, or an empty list when the interview should stop."""
    ranked = [c for c in candidates(ledger, policy) if c.score > 0]
    if turn >= policy.min_turns:
        ranked = [c for c in ranked if c.score >= policy.stop_threshold]
    return ranked[: policy.questions_per_turn]
