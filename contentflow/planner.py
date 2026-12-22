"""Single-call baseline planner, intentionally not a multi-agent orchestrator."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .channels import ChannelContext
from .models import Brief, VideoPlan


def create_plan(brief: Brief, prompt_path: Path, model: str | None = None, *, channel: ChannelContext | None = None) -> VideoPlan:
    key = os.getenv("OPENAI_API_KEY")
    selected = model or os.getenv("CONTENTFLOW_MODEL")
    if not key or not selected:
        raise RuntimeError("Set OPENAI_API_KEY and CONTENTFLOW_MODEL (or --model).")
    from openai import OpenAI

    prompt = prompt_path.read_text(encoding="utf-8")
    project_root = prompt_path.resolve().parents[2]
    general_guide = (project_root / "docs" / "production-guide.md").read_text(encoding="utf-8")
    create_skill = (project_root / "skills" / "create.md").read_text(encoding="utf-8")
    prompt += "\n\n# General production guide (planning-relevant rules only)\n" + general_guide
    prompt += "\n\n# Creation skill (planning-relevant rules only)\n" + create_skill
    if channel:
        prompt += "\n\n# Selected channel editorial guide\n" + channel.guide
    prompt += "\n\nOnly return the plan JSON now; do not simulate later stages, publish, or override the schema or hard production rules."
    response = OpenAI(api_key=key).chat.completions.create(
        model=selected,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps({"brief": brief.model_dump(), "schema": VideoPlan.model_json_schema()}, ensure_ascii=False)},
        ],
        response_format={"type": "json_object"},
    )
    plan = VideoPlan.model_validate_json(response.choices[0].message.content or "")
    # Brand identity is a deterministic constraint, not discretionary model output.
    plan.brandName = brief.brand_name
    plan.brandTagline = brief.brand_tagline
    plan.handle = brief.handle
    if not all(scene.caption for scene in plan.scenes):
        raise ValueError("Planner must supply narration captions for every scene.")
    if plan.voiceover or plan.music or any(scene.image for scene in plan.scenes):
        raise ValueError("Planner cannot invent asset paths; attach real assets in a saved plan.")
    return plan
