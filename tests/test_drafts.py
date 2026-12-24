import unittest

from contentflow.drafts import CreativePlanDraft, VisualPlanDraft, assemble_visual, narration_beats, strict_draft_format, pacing_target
from contentflow.channels import load_channel, resolve_brief
from pathlib import Path
from contentflow.agentic.contracts import ScriptAssessment


class DraftContractTests(unittest.TestCase):
    def test_strict_contract_has_only_creative_fields(self):
        schema = strict_draft_format(CreativePlanDraft.model_json_schema())["json_schema"]["schema"]
        self.assertEqual(set(schema["properties"]), {"headline", "scenes", "callToAction"})
        scene = schema["$defs"]["CreativeSceneDraft"]
        self.assertNotIn("captionWords", scene["properties"])
        self.assertNotIn("layout", scene["properties"])
        self.assertEqual(set(scene["required"]), set(scene["properties"]))
        self.assertFalse(scene["additionalProperties"])

    def test_script_rubric_weights_and_blocker(self):
        data = {field: {"score": 80, "evidence": "Actual phrase"} for field in
                ("hook","clarity","grounding","pacing","payoff","brand_fit")}
        data.update(blocking_issues=[], improvements=[], rationale="Evidence")
        self.assertTrue(ScriptAssessment.model_validate(data).as_review().passes(80))
        data["grounding"]["score"] = 60
        self.assertEqual(ScriptAssessment.model_validate(data).as_review().score, 75)
        data["grounding"]["score"] = 100
        data["blocking_issues"] = ["Critical"]
        self.assertFalse(ScriptAssessment.model_validate(data).as_review().passes(80))

    def test_visual_beats_reconstruct_narration_without_model_copying(self):
        narration = " ".join(f"word{i}" for i in range(61))
        beats = narration_beats(narration)
        self.assertEqual(" ".join(beat["spoken"] for beat in beats), narration)
        channel = load_channel(Path(__file__).resolve().parents[1], "wait-why")
        brief = resolve_brief({"topic":"Story","objective":"Explain"}, channel)
        data = {"scenes":[{"beatId":b["beatId"],"title":"Beat","body":"Action","accent":"#123456",
                            "durationSeconds":20} for b in beats]}
        plan = assemble_visual(VisualPlanDraft.model_validate(data), brief, "wait-why", "Headline", narration, "Follow")
        self.assertEqual(plan.narration, narration)
        data["scenes"][1]["beatId"] = 1
        with self.assertRaises(ValueError):
            assemble_visual(VisualPlanDraft.model_validate(data), brief, "wait-why", "Headline", narration, "Follow")

    def test_shorter_beats_preserve_words_and_target(self):
        narration = " ".join(f"word{i}" for i in range(139))
        beats = narration_beats(narration, 16)
        self.assertEqual(len(beats), 9)
        self.assertEqual(" ".join(b["spoken"] for b in beats), narration)
        channel = load_channel(Path(__file__).resolve().parents[1], "wait-why")
        brief = resolve_brief({"topic":"Story","objective":"Explain"}, channel)
        pacing = pacing_target(brief)
        self.assertEqual(pacing["target_spoken_words"], 157)
        self.assertEqual(pacing["minimum_spoken_words"], 136)
        draft = VisualPlanDraft.model_validate({"scenes":[{"beatId":b["beatId"],"title":"Beat","body":"Action","accent":"#123456","durationSeconds":7} for b in beats]})
        plan=assemble_visual(draft,brief,"wait-why","Headline",narration,"Follow",max_words=16)
        self.assertEqual(plan.narration,narration)
        self.assertEqual(len(plan.scenes),9)
