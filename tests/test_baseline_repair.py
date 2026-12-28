import json
import tempfile
import unittest
from pathlib import Path

from contentflow.agentic.providers import Reply
from contentflow.channels import load_channel, resolve_brief
from contentflow.planner import create_plan

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = load_channel(ROOT, "wait-why")
BRIEF = resolve_brief({"topic":"Fictional story", "objective":"Explain a choice"}, CHANNEL)


class BaselineRepairTests(unittest.TestCase):
    def test_schema_repair_records_safe_errors_and_counts_both_calls(self):
        class Provider:
            def __init__(self):
                self.payloads = []
            def complete(self, role, prompt, payload, schema):
                self.payloads.append(payload)
                plan = {"headline":"Story", "callToAction":"Follow",
                        "scenes":[{"title":"Hook","body":"Action","durationSeconds":10,"caption":"A useful story.","accent":"#B7FF3C"}]}
                if len(self.payloads) == 1:
                    plan["unexpected_private_field"] = "private content"
                return Reply(json.dumps(plan), 10, 10)
        provider = Provider()
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            result = create_plan(BRIEF, ROOT/"prompts/v1/plan.md", "mock",
                                 channel=CHANNEL, job=job, provider=provider)
            self.assertEqual(result.narration, "A useful story.")
            self.assertEqual(result.scenes[0].captionWords, 2)
            self.assertEqual(result.scenes[0].layout, "story")
            self.assertEqual(len(provider.payloads), 2)
            diagnostics = (job/"baseline-validation.json").read_text(encoding="utf-8")
            self.assertNotIn("private", diagnostics)
            self.assertIn("extra_forbidden", diagnostics)
            self.assertEqual(json.loads((job/"usage.json").read_text(encoding="utf-8"))["attempted_requests"], 2)

    def test_invalid_second_response_fails_without_exceeding_limit(self):
        class Provider:
            def complete(self, *args):
                return Reply("{}", 10, 10)
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            with self.assertRaises(ValueError):
                create_plan(BRIEF, ROOT/"prompts/v1/plan.md", "mock",
                            channel=CHANNEL, job=job, provider=Provider())
            self.assertEqual(json.loads((job/"usage.json").read_text(encoding="utf-8"))["attempted_requests"], 2)
            self.assertEqual(len(json.loads((job/"baseline-validation.json").read_text(encoding="utf-8"))), 2)
