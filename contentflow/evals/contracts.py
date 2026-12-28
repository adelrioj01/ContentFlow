"""Versioned benchmark input and independent judge contracts."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from ..channels import ChannelBrief
from ..models import Contract, NonEmpty

CaseId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]
Score = Annotated[int, Field(ge=0, le=100)]


class Case(Contract):
    case_id: CaseId
    split: Literal["dev", "test"]
    category: NonEmpty
    provenance: Literal["synthetic"]
    brief: ChannelBrief


class Judgment(Contract):
    hook: Score
    clarity: Score
    payoff: Score
    grounding: Score
    brand_fit: Score
    visual_storytelling: Score
    blockers: list[str] = Field(default_factory=list)
    rationale: NonEmpty


class PairJudgment(Contract):
    a: Judgment
    b: Judgment


class RateCard(Contract):
    model: NonEmpty
    currency: Literal["USD"] = "USD"
    input_per_million: float = Field(ge=0)
    output_per_million: float = Field(ge=0)
    web_tool_per_call: float = Field(default=0, ge=0)
    price_as_of: NonEmpty


class FrameJudgment(Contract):
    visual_relevance: Score
    text_readability: Score
    visual_variation: Score
    observations: list[str] = Field(default_factory=list)
    blocking_issues: list[str] = Field(default_factory=list)
    rationale: NonEmpty
