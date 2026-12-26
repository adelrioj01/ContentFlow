import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.__main__ import ROOT, SetupError, parser, run
from contentflow.channels import ChannelBrief, ChannelProfile, load_channel, resolve_brief, resolve_voice_id, verify_plan_channel
from contentflow.models import VideoPlan
from contentflow.planner import create_plan

BRIEF = ROOT / "content" / "brief.ainsider.example.json"
PLAN = ROOT / "content" / "example.json"
PROFILE = ROOT / "channels" / "ainsider.json"


class Channels(unittest.TestCase):
    def setUp(self):
        self.channel = load_channel(ROOT, "ainsider")
        self.raw = json.loads(BRIEF.read_text(encoding="utf-8"))

    def test_profile_defaults_and_brief_overrides(self):
        brief = resolve_brief(self.raw, self.channel)
        self.assertEqual(brief.brand_name, "AINSIDER")
        self.assertEqual(brief.language, "es")
        self.assertEqual(brief.target_duration_seconds, 30)
        brief = resolve_brief(self.raw | {"language": "en", "target_duration_seconds": 60}, self.channel)
        self.assertEqual(brief.language, "en")
        self.assertEqual(brief.target_duration_seconds, 60)

    def test_conflicting_brand_or_channel_rejected(self):
        for change in ({"brand_name": "OTHER"}, {"handle": "@other"}, {"channel_id": "other"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                resolve_brief(self.raw | change, self.channel)

    def test_plan_branding_rejected_if_mismatched(self):
        plan = VideoPlan.model_validate_json(PLAN.read_text(encoding="utf-8"))
        verify_plan_channel(plan, self.channel)
        with self.assertRaises(ValueError):
            verify_plan_channel(plan.model_copy(update={"handle": "@other"}), self.channel)

    def test_invalid_slug_or_missing_channel(self):
        for slug in ("../ainsider", "missing", "/etc/passwd"):
            with self.subTest(slug=slug), self.assertRaises(ValueError):
                load_channel(ROOT, slug)

    def test_per_channel_voice_does_not_fall_back_to_global(self):
        with patch.dict(os.environ, {"ELEVENLABS_VOICE_ID": "legacy"}, clear=True):
            self.assertIsNone(resolve_voice_id(None, "elevenlabs", self.channel))
            self.assertEqual(resolve_voice_id(None, "elevenlabs", None), "legacy")
            self.assertEqual(resolve_voice_id("override", "elevenlabs", self.channel), "override")
        with patch.dict(os.environ, {"ELEVENLABS_AINSIDER_VOICE_ID": "channel-voice"}, clear=True):
            self.assertEqual(resolve_voice_id(None, "elevenlabs", self.channel), "channel-voice")
            self.assertIsNone(resolve_voice_id(None, "edge", self.channel))

    def test_channel_schema_exports(self):
        for name, cls in [("channel-profile", ChannelProfile), ("channel-brief", ChannelBrief)]:
            self.assertEqual(json.loads((ROOT / "schemas" / f"{name}.v1.json").read_text(encoding="utf-8")), cls.model_json_schema())

    def test_snapshot_and_second_channel_without_pipeline_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "public").mkdir()
            (root / "channels").mkdir()
            shutil.copy(PROFILE, root / "channels" / "ainsider.json")
            shutil.copy(ROOT / "channels" / "ainsider.md", root / "channels" / "ainsider.md")
            alternate = self.channel.profile.model_dump() | {
                "channel_id": "test-channel", "brand_name": "TEST", "brand_tagline": "TEST BRAND",
                "handle": "@test", "elevenlabs_voice_id_env": "ELEVENLABS_TEST_VOICE_ID"}
            (root / "channels" / "test-channel.json").write_text(json.dumps(alternate))
            (root / "channels" / "test-channel.md").write_text("Different guide")
            legacy_plan = json.loads(PLAN.read_text(encoding="utf-8"))
            outputs = []
            for channel_id, identity in [("ainsider", self.channel.profile.model_dump()), ("test-channel", alternate)]:
                plan = root / f"{channel_id}.json"
                plan.write_text(json.dumps(legacy_plan | {"brandName": identity["brand_name"], "brandTagline": identity["brand_tagline"], "handle": identity["handle"]}))
                args = parser().parse_args(["--plan", str(plan), "--channel", channel_id, "--voice-provider", "none", "--prepare-only"])
                job = run(args, root)
                outputs.append(job)
                manifest = json.loads((job / "manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["channel_id"], channel_id)
                self.assertEqual(json.loads((job / "channel.json").read_text(encoding="utf-8"))["channel_id"], channel_id)
                self.assertEqual((job / "channel-guide.md").read_text(encoding="utf-8"), load_channel(root, channel_id).guide)
                self.assertEqual(manifest["channel_guide_sha256"], load_channel(root, channel_id).guide_sha256)
                self.assertEqual(json.loads((job / "props.json").read_text(encoding="utf-8"))["handle"], identity["handle"])
            self.assertNotEqual(*outputs)

    def test_dry_run_and_conflicting_cli_channel(self):
        with patch("contentflow.__main__.create_plan") as planner, patch("contentflow.__main__.synthesize") as tts:
            self.assertIsNone(run(parser().parse_args(["--brief", str(BRIEF), "--dry-run"])))
            with self.assertRaises(SetupError):
                run(parser().parse_args(["--brief", str(BRIEF), "--channel", "different", "--dry-run"]))
            planner.assert_not_called()
            tts.assert_not_called()

    def test_cli_passes_resolved_brief_and_selected_channel_to_planner(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "public").mkdir()
            shutil.copytree(ROOT / "channels", root / "channels")
            plan = VideoPlan.model_validate_json(PLAN.read_text(encoding="utf-8"))
            with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "CONTENTFLOW_MODEL": "test-model"}), patch("contentflow.__main__.create_plan", return_value=plan) as planner:
                job = run(parser().parse_args(["--brief", str(BRIEF), "--voice-provider", "none", "--prepare-only"]), root)
            brief = planner.call_args.args[0]
            self.assertEqual(brief.brand_name, "AINSIDER")
            self.assertEqual(planner.call_args.kwargs["channel"].profile.channel_id, "ainsider")
            self.assertEqual(json.loads((job / "brief.json").read_text(encoding="utf-8"))["audience"], self.channel.profile.audience)
            self.assertEqual(json.loads((job / "manifest.json").read_text(encoding="utf-8"))["channel_id"], "ainsider")

    def test_invalid_non_object_brief_cannot_pass_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.json"
            path.write_text("null")
            with self.assertRaises(ValueError):
                run(parser().parse_args(["--brief", str(path), "--dry-run"]))

    def test_selected_channel_guide_appears_in_planner_prompt(self):
        calls = {}
        payload = json.loads(PLAN.read_text(encoding="utf-8"))
        payload.pop("voiceover", None)
        payload = {"headline": payload["headline"], "callToAction": "Follow", "scenes": [{"title": "Hook", "body": "Example", "durationSeconds": 10, "caption": payload["narration"], "accent": "#B7FF3C"}]}
        class FakeOpenAI:
            def __init__(self, api_key, **kwargs):
                self.chat = types.SimpleNamespace(completions=self)
            def create(self, **kwargs):
                calls.update(kwargs)
                return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=json.dumps(payload)))])
        with patch.dict(sys.modules, {"openai": types.SimpleNamespace(OpenAI=FakeOpenAI)}), patch.dict(os.environ, {"OPENAI_API_KEY": "test", "CONTENTFLOW_MODEL": "test"}):
            create_plan(resolve_brief(self.raw, self.channel), ROOT / "prompts/v1/plan.md", channel=self.channel)
        prompt = calls["messages"][0]["content"]
        self.assertIn(self.channel.guide, prompt)
        self.assertIn("General production guide", prompt)
        self.assertIn("Creation skill", prompt)
        self.assertNotIn("ELEVENLABS_AINSIDER_VOICE_ID", calls["messages"][1]["content"])


if __name__ == "__main__":
    unittest.main()
