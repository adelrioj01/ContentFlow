import unittest

from contentflow.drafts import CreativePlanDraft, strict_draft_format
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
