"""Single-call baseline planner, intentionally not a multi-agent orchestrator."""
from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import ValidationError

from .channels import ChannelContext
from .models import Brief, VideoPlan, Scene, StoryLayer, WordTiming, FollowCta
from .agentic.contracts import WorkflowConfig
from .agentic.providers import Ledger, OpenAIProvider
from .telemetry import usage_summary


_PLAN_FIELDS = set().union(*(set(cls.model_fields) for cls in (VideoPlan, Scene, StoryLayer, WordTiming, FollowCta)))

def build_prompt(prompt_path: Path, channel: ChannelContext | None = None) -> str:
    prompt = prompt_path.read_text(encoding="utf-8")
    project_root = prompt_path.resolve().parents[2]
    general_guide = (project_root / "docs" / "production-guide.md").read_text(encoding="utf-8")
    create_skill = (project_root / "skills" / "create.md").read_text(encoding="utf-8")
    prompt += "\n\n# General production guide (planning-relevant rules only)\n" + general_guide
    prompt += "\n\n# Creation skill (planning-relevant rules only)\n" + create_skill
    if channel:
        prompt += "\n\n# Selected channel editorial guide\n" + channel.guide
    prompt += "\n\nOnly return the plan JSON now; do not simulate later stages, publish, or override the schema or hard production rules."
    return prompt


def create_plan(brief: Brief, prompt_path: Path, model: str | None = None, *,
                channel: ChannelContext | None = None, job: Path | None = None,
                provider=None, max_output_tokens: int = 4000) -> VideoPlan:
    selected = model or os.getenv("CONTENTFLOW_MODEL")
    if not selected:
        raise RuntimeError("Set CONTENTFLOW_MODEL (or --model).")
    config = WorkflowConfig(model=selected, max_output_tokens=max_output_tokens)
    provider = provider or OpenAIProvider(config)
    prompt = build_prompt(prompt_path, channel)
    payload = {"brief": brief.model_dump()}
    schema = VideoPlan.model_json_schema()
    def validate(reply):
        plan = VideoPlan.model_validate_json(reply.content)
        # Brand identity is a deterministic constraint, not discretionary model output.
        plan.brandName = brief.brand_name
        plan.brandTagline = brief.brand_tagline
        plan.handle = brief.handle
        if not all(scene.caption for scene in plan.scenes):
            raise ValueError("missing_scene_captions")
        if plan.asset_references() or any(scene.wordTimings is not None for scene in plan.scenes):
            raise ValueError("unverified_assets_or_word_timings")
        return plan

    if job is None:
        return validate(provider.complete("baseline", prompt, payload, schema))

    (job / "baseline-workflow.json").write_text(json.dumps({
        "model": selected, "max_output_tokens": max_output_tokens, "prompt": prompt,
        "brief": brief.model_dump(), "schema_repair_limit": 1}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ledger = Ledger(job / "usage.sqlite", 2)
    diagnostics = []
    try:
        # A schema-only repair is not a creative critic loop. Both paid attempts
        # (including transport retries) share the existing two-request ledger.
        for attempt in range(2):
            reply = ledger.request("baseline", provider.complete, "baseline", prompt, payload, schema)
            try:
                return validate(reply)
            except (ValidationError, ValueError) as exc:
                if isinstance(exc, ValidationError):
                    issues = [{"location": [part if isinstance(part, int) or
                              (isinstance(part, str) and part in _PLAN_FIELDS) else "<field>"
                              for part in error["loc"]], "type": error["type"]}
                              for error in exc.errors(include_input=False, include_context=False, include_url=False)]
                else:
                    issues = [{"location": [], "type": str(exc) if str(exc) in
                               {"missing_scene_captions", "unverified_assets_or_word_timings"} else "invalid_plan"}]
                diagnostics.append({"attempt": attempt + 1, "issues": issues})
                (job / "baseline-validation.json").write_text(json.dumps(diagnostics, indent=2) + "\n", encoding="utf-8")
                if attempt or len(ledger.rows()) >= ledger.limit:
                    raise
                # Prior generated text is input data only; preserve its creative
                # intent where valid, correct schema defects without inventing assets.
                payload = {"brief": brief.model_dump(), "previous_candidate": reply.content,
                           "validation_issues": issues, "repair": "Correct structure only; return a valid VideoPlan."}
    finally:
        (job / "usage.json").write_text(json.dumps(usage_summary(ledger.rows(), 2), indent=2) + "\n", encoding="utf-8")
