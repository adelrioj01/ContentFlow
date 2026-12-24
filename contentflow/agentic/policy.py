"""Explicit, local execution policy. Rates are user-supplied estimates, not billing."""
from __future__ import annotations

import hashlib
import json
from typing import Literal
from pydantic import Field
from ..models import Contract, NonEmpty

Role = Literal["baseline", "ideas", "rank", "script", "script_review",
               "visual", "visual_review", "web_research", "judge"]


class ModelRate(Contract):
    input_per_million: float = Field(ge=0, allow_inf_nan=False)
    output_per_million: float = Field(ge=0, allow_inf_nan=False)
    price_as_of: NonEmpty

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input_per_million + output_tokens * self.output_per_million) / 1e6


class ExecutionPolicy(Contract):
    version: Literal["1.0"] = "1.0"
    role_models: dict[Role, NonEmpty] = Field(default_factory=dict)
    rates: dict[str, ModelRate] = Field(default_factory=dict)
    max_estimated_usd: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    cache_responses: bool = False

    def model_for(self, role: str, default: str) -> str:
        return self.role_models.get(role, default)

    def validate_for(self, default: str, web_research: bool) -> None:
        if self.max_estimated_usd is not None:
            if web_research:
                raise ValueError("The estimated USD guard does not support web research (unbounded tool context).")
            if not {default, *self.role_models.values()} <= self.rates.keys():
                raise ValueError("Every selected model needs an explicit rate when using the USD guard.")


def canonical_request(model: str, role: str, prompt: str, payload: dict, schema: dict, output_cap: int) -> bytes:
    # Stable and exact, including the model, schema, output cap and all prompt context.
    return json.dumps({"format": "chat-json-v1", "model": model, "role": role,
                       "prompt": prompt, "payload": payload, "schema": schema,
                       "max_output_tokens": output_cap},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def request_key(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def conservative_input_estimate(raw: bytes) -> int:
    # One token per UTF-8 byte is deliberately conservative; add framing/schema
    # overhead. The provider may account for extra invisible tokens; this is
    # a preflight estimate, NOT a provider-enforced billing ceiling.
    return len(raw) + 2048
