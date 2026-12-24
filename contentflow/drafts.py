"""Model-facing creative draft; renderer settings are assigned by application code."""
from __future__ import annotations

from pydantic import Field

from .models import Brief, Color, Contract, NonEmpty, VideoPlan


class CreativeSceneDraft(Contract):
    title: NonEmpty
    body: NonEmpty
    durationSeconds: float = Field(ge=0.5, le=180)
    accent: Color
    caption: NonEmpty


class CreativePlanDraft(Contract):
    headline: NonEmpty
    scenes: list[CreativeSceneDraft] = Field(min_length=1, max_length=60)
    callToAction: NonEmpty


DRAFT_INSTRUCTIONS = """
Return only CreativePlanDraft: headline, scenes and callToAction. Each scene
contains title, body, durationSeconds, accent (six-digit hex color), caption
(exact spoken words). Do not return narration separately, brand fields, layout,
captionWords, captionY, asset paths, word timings, voice settings or other
renderer options. The application assembles narration from the captions and
configures the renderer. Preserve the brief and spoken content. For a visual
planner, captions concatenated with spaces must reproduce the approved
narration exactly, and the headline must match.
"""


def assemble_draft(draft: CreativePlanDraft, brief: Brief, channel_id: str | None) -> VideoPlan:
    scenes = [s.model_dump() for s in draft.scenes]
    if channel_id == "wait-why":
        for scene in scenes:
            scene.update(layout="story", captionWords=2)
    return VideoPlan.model_validate({
        "headline": draft.headline,
        "narration": " ".join(s.caption for s in draft.scenes),
        "scenes": scenes,
        "callToAction": draft.callToAction,
        "brandName": brief.brand_name,
        "brandTagline": brief.brand_tagline,
        "handle": brief.handle,
    })


def strict_draft_format(schema: dict, name: str = "creative_plan_draft") -> dict:
    """Only for this small fully-required contract; Pydantic enforces bounds."""
    unsupported = {"minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum", "pattern"}
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in unsupported}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    return {"type": "json_schema", "json_schema": {
        "name": name, "strict": True, "schema": clean(schema)}}
