"""Single-call baseline planner, intentionally not a multi-agent orchestrator."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .channels import ChannelContext
from .models import Brief, VideoPlan
from .agentic.contracts import WorkflowConfig
from .agentic.providers import Ledger, OpenAIProvider
from .telemetry import usage_summary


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
    if job is not None:
        (job / "baseline-workflow.json").write_text(json.dumps({
            "model": selected, "max_output_tokens": max_output_tokens, "prompt": prompt,
            "brief": brief.model_dump()}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        ledger = Ledger(job / "usage.sqlite", 2)
        try:
            reply = ledger.request("baseline", provider.complete, "baseline", prompt, payload, schema)
        finally:
            (job / "usage.json").write_text(json.dumps(usage_summary(ledger.rows(), 2), indent=2) + "\n", encoding="utf-8")
    else:
        reply = provider.complete("baseline", prompt, payload, schema)
    plan = VideoPlan.model_validate_json(reply.content)
    # Brand identity is a deterministic constraint, not discretionary model output.
    plan.brandName = brief.brand_name
    plan.brandTagline = brief.brand_tagline
    plan.handle = brief.handle
    if not all(scene.caption for scene in plan.scenes):
        raise ValueError("Planner must supply narration captions for every scene.")
    if plan.asset_references() or any(scene.wordTimings is not None for scene in plan.scenes):
        raise ValueError("Planner cannot invent asset paths or measured word timings; attach real evidence in a saved plan.")
    return plan
