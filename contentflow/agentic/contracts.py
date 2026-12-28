"""Structured contracts for the planning agents."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from ..models import Contract, NonEmpty
from .policy import ExecutionPolicy

Score = Annotated[int, Field(ge=0, le=100)]
IdeaId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]


class WorkflowConfig(Contract):
    version: Literal["2.0"] = "2.0"
    model: NonEmpty
    web_research: bool = False
    max_calls: int = Field(default=13, ge=6, le=30)
    max_output_tokens: int = Field(default=4000, ge=500, le=12000)
    max_script_revisions: int = Field(default=1, ge=0, le=3)
    max_visual_revisions: int = Field(default=1, ge=0, le=3)
    pass_threshold: int = Field(default=80, ge=1, le=100)
    execution_policy: ExecutionPolicy | None = None
    structured_visuals: bool = False
    audio_first: bool = False

    @model_validator(mode="after")
    def check_policy(self):
        if self.execution_policy:
            self.execution_policy.validate_for(self.model, self.web_research)
        return self

    def model_for(self, role: str) -> str:
        return self.execution_policy.model_for(role, self.model) if self.execution_policy else self.model


class Idea(Contract):
    id: IdeaId
    angle: NonEmpty
    hook: NonEmpty
    payoff: NonEmpty
    visual_direction: NonEmpty
    source_ids: list[str] = Field(default_factory=list)
    claims_to_verify: list[str] = Field(default_factory=list)


class Ideas(Contract):
    candidates: list[Idea] = Field(min_length=3, max_length=5)


class Rank(Contract):
    idea_id: IdeaId
    relevance: Score
    novelty: Score
    hook: Score
    payoff: Score
    feasibility: Score
    rationale: NonEmpty

    @property
    def total(self) -> float:
        return (self.relevance * 30 + self.novelty * 15 + self.hook * 25
                + self.payoff * 20 + self.feasibility * 10) / 100


class Rankings(Contract):
    rankings: list[Rank] = Field(min_length=3, max_length=5)


class Claim(Contract):
    statement: NonEmpty
    kind: Literal["fact", "hypothesis"] = "fact"
    source_ids: list[str] = Field(default_factory=list)


class Script(Contract):
    headline: NonEmpty
    narration: NonEmpty
    call_to_action: NonEmpty
    claims: list[Claim] = Field(default_factory=list)


class Review(Contract):
    score: Score
    blocking_issues: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    rationale: NonEmpty

    def passes(self, threshold: int) -> bool:
        return self.score >= threshold and not self.blocking_issues


class ScriptCriterion(Contract):
    score: Score
    evidence: NonEmpty


class ScriptAssessment(Contract):
    hook: ScriptCriterion
    clarity: ScriptCriterion
    grounding: ScriptCriterion
    pacing: ScriptCriterion
    payoff: ScriptCriterion
    brand_fit: ScriptCriterion
    blocking_issues: list[str]
    improvements: list[str]
    rationale: NonEmpty

    def as_review(self) -> Review:
        weights = {"hook": 15, "clarity": 20, "grounding": 25,
                   "pacing": 15, "payoff": 15, "brand_fit": 10}
        score = sum(getattr(self, name).score * weight for name, weight in weights.items()) // 100
        return Review(score=score, blocking_issues=self.blocking_issues,
                      improvements=self.improvements, rationale=self.rationale)
