"""Model-facing creative draft; renderer settings are assigned by application code."""
from __future__ import annotations

import math

from pydantic import Field

from .models import Brief, Color, Contract, NonEmpty, VideoPlan, VisualTemplate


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


def pacing_target(brief: Brief) -> dict:
    """Concrete guidance, not a measured audio-duration or structural gate."""
    seconds = brief.target_duration_seconds
    return {"target_seconds": seconds, "target_spoken_words": round(seconds * 145 / 60),
            "minimum_spoken_words": math.ceil(seconds * 125 / 60),
            "maximum_spoken_words": math.floor(seconds * 170 / 60),
            "note": "Count only spoken captions or narration, not visual instructions. Avoid padding."}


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


class VisualSceneDraft(Contract):
    beatId: int = Field(ge=1)
    title: NonEmpty
    body: NonEmpty
    durationSeconds: float = Field(ge=0.5, le=180)
    accent: Color


class VisualPlanDraft(Contract):
    scenes: list[VisualSceneDraft] = Field(min_length=1, max_length=60)


class GroundableVisualSceneDraft(VisualSceneDraft):
    visualTemplate: VisualTemplate


class GroundableVisualPlanDraft(Contract):
    scenes: list[GroundableVisualSceneDraft] = Field(min_length=1, max_length=60)


def narration_beats(narration: str, max_words: int = 26) -> list[dict]:
    """Partition ordered words, preferentially at sentence/clause boundaries."""
    if max_words < 1:
        raise ValueError("max_words must be positive")
    words = narration.split()
    beats = []
    pos = 0
    while pos < len(words):
        end = min(len(words), pos + max_words)
        if end < len(words):
            preferred = [i for i in range(pos + min(12, max_words), end + 1)
                         if words[i-1].rstrip('\"”’').endswith((".", "!", "?", ";", ":"))]
            if preferred:
                end = preferred[-1]
        beats.append({"beatId": len(beats) + 1, "spoken": " ".join(words[pos:end])})
        pos = end
    return beats


def assemble_visual(draft: VisualPlanDraft | GroundableVisualPlanDraft, brief: Brief, channel_id: str | None,
                    headline: str, narration: str, call_to_action: str, *, max_words: int = 26,
                    measured_beats: list[dict] | None = None) -> VideoPlan:
    beats = measured_beats if measured_beats is not None else narration_beats(narration, max_words)
    if [scene.beatId for scene in draft.scenes] != [beat["beatId"] for beat in beats]:
        raise ValueError("Visual draft must include each beat exactly once and in order.")
    scenes = [CreativeSceneDraft.model_validate(
        scene.model_dump(exclude={"beatId","visualTemplate"}) | {"caption": beat["spoken"]})
        for scene, beat in zip(draft.scenes, beats)]
    plan = assemble_draft(CreativePlanDraft(headline=headline, scenes=scenes,
                                           callToAction=call_to_action), brief, channel_id)
    data = plan.model_dump(exclude_none=True)
    if measured_beats is not None:
        data["narration"] = narration
        for scene, beat in zip(data["scenes"], measured_beats):
            start = beat["start_seconds"]
            scene.update(layout="story", durationSeconds=beat["suggested_seconds"],
                         wordTimings=[{"word": word["word"], "start": word["start"] - start,
                                       "end": word["end"] - start} for word in beat["word_timings"]])
    if isinstance(draft, GroundableVisualPlanDraft):
        if channel_id != "wait-why":
            raise ValueError("Groundable visual templates support Wait Why only.")
        for scene, candidate in zip(data["scenes"], draft.scenes):
            scene["visualTemplate"]=candidate.visualTemplate
    return VideoPlan.model_validate(data)


VISUAL_BEAT_INSTRUCTIONS = """
Return VisualPlanDraft containing one scene per supplied beat. Include beatId,
title, body, durationSeconds and six-digit hex accent. Preserve beat IDs in
order; do not copy, edit or generate spoken words, captions, headline or CTA.
Describe visually distinct actions, composition, numeric labels and readable
payoff in the body. The application attaches the original spoken words unchanged.
"""
