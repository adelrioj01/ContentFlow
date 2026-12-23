import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.assets import stage_assets
from contentflow.channels import load_channel, resolve_brief, resolve_voice_id
from contentflow.__main__ import ROOT, SetupError, parser, run


class WaitWhy(unittest.TestCase):
    def test_channel_defaults_and_isolated_voice(self):
        channel = load_channel(ROOT, "wait-why")
        brief = resolve_brief({"topic": "Why installments add up", "objective": "Explain the monthly total"}, channel)
        self.assertEqual((brief.brand_name, brief.language, brief.target_duration_seconds), ("Wait, Why?", "en", 65))
        self.assertIn("Professor Eustace", channel.guide)
        self.assertIn("Johnny", channel.guide)
        self.assertEqual(channel.profile.elevenlabs_model_id, "eleven_v4")
        with patch.dict(os.environ, {"ELEVENLABS_VOICE_ID": "legacy", "ELEVENLABS_AINSIDER_VOICE_ID": "other"}, clear=True):
            self.assertIsNone(resolve_voice_id(None, "elevenlabs", channel))
            self.assertEqual(resolve_voice_id("approved", "elevenlabs", channel), "approved")
        self.assertIsNone(run(parser().parse_args(["--brief", str(ROOT / "content/brief.wait-why.example.json"), "--workflow", "agentic", "--dry-run"])))

    def test_stage_assets_preserves_original_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "legacy"
            source.mkdir()
            public = root / "public"
            raw = b"original sprite bytes"
            (source / "sprite.png").write_bytes(raw)
            entry = {"id": "sprite", "source": "sprite.png", "bytes": len(raw),
                     "sha256": hashlib.sha256(raw).hexdigest(), "purpose": "local_preview",
                     "public_path": "channel-assets/wait-why/sprite.png"}
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"schema_version":"1.0", "channel_id":"wait-why", "assets":[entry]}))
            preview = public / entry["public_path"]
            self.assertEqual(stage_assets(manifest,source,public)["copied"],0)
            self.assertFalse(preview.exists())
            self.assertEqual(stage_assets(manifest,source,public,materialize=True)["copied"],1)
            self.assertEqual(preview.read_bytes(),raw)
            self.assertEqual(stage_assets(manifest,source,public,materialize=True)["copied"],0)
            preview.write_bytes(b"other")
            with self.assertRaises(ValueError):
                stage_assets(manifest,source,public,materialize=True)
            self.assertEqual(preview.read_bytes(),b"other")
            self.assertEqual((source / "sprite.png").read_bytes(),raw)

    def test_story_without_verified_visuals_stops_before_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "plan.json"
            plan.write_text(json.dumps({"headline": "Story", "narration": "Hello", "scenes": [
                {"title": "Scene", "body": "Attach art later", "durationSeconds": 5, "caption": "Hello", "layout": "story"}]}))
            with patch("contentflow.__main__.synthesize") as voice:
                with self.assertRaisesRegex(SetupError, "verified local visuals"):
                    run(parser().parse_args(["--plan", str(plan), "--voice-provider", "none", "--prepare-only"]), root)
                voice.assert_not_called()


if __name__ == "__main__":
    unittest.main()
