"""JSON contracts between the agent and the model.

Every structured model output is parsed into one of these classes. A reply that
does not validate is retried once with the validation error attached; after that
the agent falls back to a safe default instead of guessing.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PlannedArea(BaseModel):
    name: str
    importance: int = Field(ge=1, le=3)


class Plan(BaseModel):
    areas: list[PlannedArea] = Field(min_length=1)


class NewRequirement(BaseModel):
    area: str
    statement: str
    evidence: str = ""


class RevisedRequirement(BaseModel):
    id: str
    statement: str
    evidence: str = ""


class NewIssue(BaseModel):
    kind: Literal["vague", "missing_detail", "conflict"]
    target: str
    detail: str
    importance: int = Field(default=2, ge=1, le=3)


class Analysis(BaseModel):
    new_requirements: list[NewRequirement] = Field(default_factory=list)
    revised_requirements: list[RevisedRequirement] = Field(default_factory=list)
    resolved_issues: list[str] = Field(default_factory=list)
    new_issues: list[NewIssue] = Field(default_factory=list)
    covered_areas: list[str] = Field(default_factory=list)
    declined_areas: list[str] = Field(default_factory=list)


class Questions(BaseModel):
    message: str = Field(min_length=1)
