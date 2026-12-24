"""Single-call baseline planner, intentionally not a multi-agent orchestrator."""
from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import ValidationError

from .channels import ChannelContext
from .models import Brief, VideoPlan
from .drafts import CreativePlanDraft, CreativeSceneDraft, DRAFT_INSTRUCTIONS, assemble_draft, pacing_target
from .agentic.contracts import WorkflowConfig
from .agentic.providers import Ledger, OpenAIProvider
from .agentic.policy import ExecutionPolicy
from .telemetry import usage_summary


_PLAN_FIELDS = set().union(*(set(cls.model_fields) for cls in (CreativePlanDraft, CreativeSceneDraft)))

def build_prompt(prompt_path: Path, channel: ChannelContext | None = None) -> str:
    prompt = prompt_path.read_text(encoding="utf-8")
    project_root = prompt_path.resolve().parents[2]
    general_guide = (project_root / "docs" / "production-guide.md").read_text(encoding="utf-8")
    create_skill = (project_root / "skills" / "create.md").read_text(encoding="utf-8")
    prompt += "\n\n# General production guide (planning-relevant rules only)\n" + general_guide
    prompt += "\n\n# Creation skill (planning-relevant rules only)\n" + create_skill
    if channel:
        prompt += "\n\n# Selected channel editorial guide\n" + channel.guide
    prompt += "\n\nOnly return the creative draft JSON now; do not simulate later stages, publish, or override the schema or hard production rules.\n" + DRAFT_INSTRUCTIONS
    return prompt


def create_plan(brief: Brief, prompt_path: Path, model: str | None = None, *,
                channel: ChannelContext | None = None, job: Path | None = None,
                provider=None, max_output_tokens: int = 4000, execution_policy: ExecutionPolicy | None = None) -> VideoPlan:
    selected = model or os.getenv("CONTENTFLOW_MODEL")
    if not selected:
        raise RuntimeError("Set CONTENTFLOW_MODEL (or --model).")
    config = WorkflowConfig(model=selected, max_output_tokens=max_output_tokens, execution_policy=execution_policy)
    provider = provider or OpenAIProvider(config)
    prompt = build_prompt(prompt_path, channel)
    payload = {"brief": brief.model_dump(), "pacing_target": pacing_target(brief)}
    schema = CreativePlanDraft.model_json_schema()
    def validate(reply):
        draft = CreativePlanDraft.model_validate_json(reply.content)
        return assemble_draft(draft, brief, channel.profile.channel_id if channel else None)

    if job is None:
        if execution_policy:
            raise ValueError("Execution policy requires a persisted job ledger.")
        return validate(provider.complete("baseline", prompt, payload, schema))

    (job / "baseline-workflow.json").write_text(json.dumps({
        "model": selected, "max_output_tokens": max_output_tokens, "prompt": prompt,
        "brief": brief.model_dump(), "execution_policy": execution_policy.model_dump() if execution_policy else None, "schema_repair_limit": 1, "plan_contract": "creative-draft-v1"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ledger = Ledger(job / "usage.sqlite", 2, execution_policy)
    diagnostics = []
    try:
        # A schema-only repair is not a creative critic loop. Both paid attempts
        # (including transport retries) share the existing two-request ledger.
        for attempt in range(2):
            reply = ledger.request("baseline", provider.complete, "baseline", prompt, payload, schema, cache_validate=validate)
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
                if attempt or sum(row["status"] != "cached" for row in ledger.rows()) >= ledger.limit:
                    raise
                # Prior generated text is input data only; preserve its creative
                # intent where valid, correct schema defects without inventing assets.
                payload = {"brief": brief.model_dump(), "pacing_target": pacing_target(brief), "previous_candidate": reply.content,
                           "validation_issues": issues, "repair": "Correct structure only; return a valid CreativePlanDraft."}
    finally:
        (job / "usage.json").write_text(json.dumps(usage_summary(ledger.rows(), 2), indent=2) + "\n", encoding="utf-8")
