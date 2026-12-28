import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from contentflow.__main__ import ROOT, parser, run
from contentflow.media import check_assets, fit_to_audio, media_duration
from contentflow.models import Brief, VideoPlan
from contentflow.voice import synthesize
from contentflow.planner import create_plan

EXAMPLE = ROOT / "content" / "example.json"
BRIEF = ROOT / "content" / "brief.example.json"


class Contracts(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_examples(self):
        self.assertEqual(Brief.model_validate_json(BRIEF.read_text(encoding="utf-8")).brand_name, "AINSIDER")
        self.assertEqual(len(VideoPlan.model_validate(self.payload).scenes), 5)

    def test_invalid_duration_and_color(self):
        for key, value in [("durationSeconds", 0), ("accent", "garbage"), ("image", "../secret")]:
            with self.subTest(key=key):
                payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
                payload["scenes"][0][key] = value
                with self.assertRaises(ValidationError):
                    VideoPlan.model_validate(payload)

    def test_caption_mismatch(self):
        for scene in self.payload["scenes"]:
            scene["caption"] = "incorrect"
        with self.assertRaises(ValidationError):
            VideoPlan.model_validate(self.payload)

    def test_fit_audio(self):
        p = VideoPlan.model_validate(self.payload)
        fitted = fit_to_audio(p, 31.27)
        self.assertEqual(sum(round(s.durationSeconds * 30) for s in fitted.scenes), 939)
        self.assertEqual(p.scenes[0].durationSeconds, 5.5)

    def test_schema_files_current(self):
        for name, cls in [("brief", Brief), ("video-plan", VideoPlan)]:
            self.assertEqual(json.loads((ROOT / "schemas" / f"{name}.v1.json").read_text(encoding="utf-8")), cls.model_json_schema())


class Pipeline(unittest.TestCase):
    def test_dry_runs_make_no_calls(self):
        with patch("contentflow.__main__.create_plan") as planner, patch("contentflow.__main__.synthesize") as tts:
            for flag, path in [("--brief", BRIEF), ("--plan", EXAMPLE)]:
                self.assertIsNone(run(parser().parse_args([flag, str(path), "--dry-run"])))
            planner.assert_not_called()
            tts.assert_not_called()

    def test_prepare_without_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "public").mkdir()
            args = parser().parse_args(["--plan", str(EXAMPLE), "--voice-provider", "none", "--prepare-only"])
            jobs = [run(args, root), run(args, root)]
            self.assertNotEqual(jobs[0], jobs[1])
            for job in jobs:
                self.assertEqual(json.loads((job / "manifest.json").read_text(encoding="utf-8"))["status"], "prepared")
                self.assertNotIn("voiceover", json.loads((job / "props.json").read_text(encoding="utf-8")))

    def test_elevenlabs_adapter_no_network(self):
        calls = {}
        class FakeClient:
            def __init__(self, api_key, **kwargs):
                calls["key"] = api_key
                self.text_to_speech = self
            def convert(self, **kwargs):
                calls.update(kwargs)
                return iter([b"abc", b"def"])
        fake = types.SimpleNamespace(ElevenLabs=FakeClient)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"elevenlabs": fake}), patch.dict(os.environ, {"ELEVENLABS_API_KEY": "test-key", "ELEVENLABS_VOICE_ID": "test-voice"}):
            dest = Path(tmp) / "voice.mp3"
            synthesize("hola", dest, "elevenlabs")
            self.assertEqual(dest.read_bytes(), b"abcdef")
            self.assertEqual(calls["voice_id"], "test-voice")
            self.assertEqual(calls["text"], "hola")
            self.assertFalse(dest.with_suffix(".partial.mp3").exists())


    def test_planner_with_mocked_model(self):
        payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        payload.pop("voiceover", None)
        payload = {"headline": payload["headline"], "callToAction": "Follow", "scenes": [{"title": "Hook", "body": "Example", "durationSeconds": 10, "caption": payload["narration"], "accent": "#B7FF3C"}]}
        calls = {}
        class FakeOpenAI:
            def __init__(self, api_key, **kwargs):
                self.chat = types.SimpleNamespace(completions=self)
            def create(self, **kwargs):
                calls.update(kwargs)
                return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=json.dumps(payload)))])
        fake = types.SimpleNamespace(OpenAI=FakeOpenAI)
        brief = Brief.model_validate_json(BRIEF.read_text(encoding="utf-8"))
        with patch.dict(sys.modules, {"openai": fake}), patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "CONTENTFLOW_MODEL": "test-model"}):
            plan = create_plan(brief, ROOT / "prompts/v1/plan.md")
        self.assertEqual(plan.brandName, brief.brand_name)
        self.assertEqual(calls["model"], "test-model")
        self.assertEqual(calls["response_format"]["type"], "json_schema")
        self.assertTrue(calls["response_format"]["json_schema"]["strict"])

    def test_failed_voice_job_records_failure_without_secrets(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"ELEVENLABS_API_KEY": "test-key", "ELEVENLABS_VOICE_ID": "test-voice"}), patch("contentflow.__main__.synthesize", side_effect=RuntimeError("SECRET")):
            root = Path(tmp)
            (root / "public").mkdir()
            args = parser().parse_args(["--plan", str(EXAMPLE), "--prepare-only"])
            with self.assertRaises(RuntimeError):
                run(args, root)
            manifest = next((root / "out/jobs").glob("*/manifest.json")).read_text(encoding="utf-8")
            self.assertEqual(json.loads(manifest)["status"], "failed")
            self.assertNotIn("SECRET", manifest)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg missing")
    def test_existing_audio_prepare(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "public" / "audio").mkdir(parents=True)
            audio = root / "public" / "audio" / "voice.mp3"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=12", str(audio)], check=True)
            args = parser().parse_args(["--plan", str(EXAMPLE), "--voice-provider", "existing", "--prepare-only"])
            job = run(args, root)
            props = json.loads((job / "props.json").read_text(encoding="utf-8"))
            self.assertEqual(sum(round(s["durationSeconds"]*30) for s in props["scenes"]), __import__("math").ceil(media_duration(audio, "audio")*30))


if __name__ == "__main__":
    unittest.main()
