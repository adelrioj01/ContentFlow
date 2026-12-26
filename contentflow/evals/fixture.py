"""Deterministic wiring-only provider; not a model or quality demonstration."""
from __future__ import annotations

import json

from ..agentic.providers import Reply


class FixtureProvider:
    def __init__(self, config=None):
        self.config = config

    def request_spec(self, role, *args):
        # Record the selected synthetic model label, without inventing token
        # usage, rates, cache hits or real provider behavior.
        return {"model": self.config.model_for(role)} if self.config else {}

    def complete(self, role, prompt, payload, schema):
        brief = payload["brief"]
        english = brief.get("language", "").lower().split("-")[0] == "en"
        narration = (f"Synthetic example about {brief['topic']}. This output only checks the wiring of the system." if english else
                     f"Ejemplo sintético sobre {brief['topic']}. Esta salida comprueba únicamente el funcionamiento del sistema.")
        headline = "Fixture: " + brief["topic"]
        if role in {"baseline", "visual"}:
            if role == "visual":
                headline = payload["approved_script"]["headline"]
                narration = payload["approved_script"]["narration"]
            result = {"headline": headline, "narration": narration,
                      "brandName": brief["brand_name"], "brandTagline": brief["brand_tagline"], "handle": brief["handle"],
                      "scenes": [{"title": "Synthetic example" if english else "Ejemplo sintético", "body": "Integration test" if english else "Prueba de integración",
                                  "durationSeconds": brief["target_duration_seconds"], "caption": narration}]}
            if schema.get("title") == "VisualPlanDraft":
                result = {"scenes":[{"beatId":beat["beatId"],"title":"Synthetic",
                          "body":"Integration test","accent":"#B7FF3C",
                          "durationSeconds":brief["target_duration_seconds"]/len(payload["beats"])}
                          for beat in payload["beats"]]}
            elif schema.get("title") == "CreativePlanDraft":
                result = {"headline": headline, "callToAction": "Follow",
                          "scenes": [scene | {"accent": "#B7FF3C"} for scene in result["scenes"]]}
        elif role == "ideas":
            result = {"candidates": [{"id": f"fixture-{i}", "angle": f"Fixture {i}", "hook": "Fixture hook",
                                      "payoff": "Fixture payoff", "visual_direction": "Fixture visual"}
                                     for i in range(1, 4)]}
        elif role == "rank":
            result = {"rankings": [{"idea_id": idea["id"], "relevance": 80, "novelty": 80, "hook": 80,
                                    "payoff": 80, "feasibility": 80, "rationale": "Fixed synthetic ranking"}
                                   for idea in payload["ideas"]]}
        elif role == "script":
            result = {"headline": headline, "narration": narration, "call_to_action": "Follow" if english else "Sígueme para más", "claims": []}
        elif role in {"script_review", "visual_review"}:
            result = {"score": 100, "blocking_issues": [], "improvements": [], "rationale": "Routing fixture, not a quality score"}
            if schema.get("title") == "ScriptAssessment":
                result.pop("score")
                result |= {name: {"score":100,"evidence":"Synthetic fixture"} for name in
                           ("hook","clarity","grounding","pacing","payoff","brand_fit")}
        else:
            raise ValueError(f"Unknown fixture role: {role}")
        return Reply(json.dumps(result, ensure_ascii=False))
