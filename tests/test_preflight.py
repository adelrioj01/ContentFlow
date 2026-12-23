import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.preflight import load_env_files, readiness

ROOT = Path(__file__).resolve().parents[1]


class PreflightTests(unittest.TestCase):
    def test_explicit_files_and_process_precedence(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"OPENAI_API_KEY": "process"}, clear=True):
            first, second = Path(tmp)/"first", Path(tmp)/"second"
            first.write_text("OPENAI_API_KEY=file\nCONTENTFLOW_MODEL='model-a'\nUNRELATED=ignored\n", encoding="utf-8")
            second.write_text("CONTENTFLOW_MODEL=model-b\nELEVENLABS_API_KEY=secret\n", encoding="utf-8")
            load_env_files([first, second])
            self.assertEqual(os.environ["OPENAI_API_KEY"], "process")
            self.assertEqual(os.environ["CONTENTFLOW_MODEL"], "model-a")
            self.assertEqual(os.environ["ELEVENLABS_API_KEY"], "secret")
            self.assertNotIn("UNRELATED", os.environ)

    def test_invalid_file_is_atomic_and_does_not_expose_values(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            source = Path(tmp)/"env"
            source.write_text("OPENAI_API_KEY=private\nOPENAI_API_KEY=private2\n", encoding="utf-8")
            with self.assertRaises(ValueError) as error:
                load_env_files([source])
            self.assertNotIn("private", str(error.exception))
            self.assertNotIn("OPENAI_API_KEY", os.environ)

    def test_readiness_does_not_echo_credentials_or_validate_remotely(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY":"private", "CONTENTFLOW_MODEL":"model",
                                      "ELEVENLABS_API_KEY":"private", "ELEVENLABS_WAIT_WHY_VOICE_ID":"private"}, clear=True):
            result = readiness(ROOT, "wait-why")
            self.assertTrue(result["planning_configured"])
            self.assertTrue(result["rendering"]["channel_voice_present"])
            self.assertFalse(result["credentials_validated"])
            self.assertEqual(result["api_calls"], 0)
            self.assertNotIn("private", str(result))
            self.assertFalse(readiness(ROOT, "ainsider")["rendering"]["channel_voice_present"])
