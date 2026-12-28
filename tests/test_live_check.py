import os
import unittest
from unittest.mock import patch

from contentflow.live_check import probe_openai, probe_voice


class LiveCheckTests(unittest.TestCase):
    def test_openai_missing_config_does_not_call_sdk(self):
        with patch.dict(os.environ, {}, clear=True), patch("openai.OpenAI") as factory:
            self.assertEqual(probe_openai("model")["status"], "missing_configuration")
            factory.assert_not_called()

    def test_openai_metadata_only(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "private"}, clear=True):
            with patch("openai.OpenAI") as factory:
                client = factory.return_value.__enter__.return_value
                self.assertEqual(probe_openai("model"), {"status": "verified"})
                client.models.retrieve.assert_called_once_with("model")
                client.chat.completions.create.assert_not_called()

    def test_error_body_is_not_exposed(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "private"}, clear=True):
            with patch("openai.OpenAI", side_effect=RuntimeError("private")):
                result = probe_openai("model")
                self.assertEqual(result["status"], "not_verified")
                self.assertNotIn("private", str(result))

    def test_voice_metadata_only(self):
        with patch.dict(os.environ, {"ELEVENLABS_API_KEY": "private", "ELEVENLABS_WAIT_WHY_VOICE_ID": "voice"}, clear=True):
            with patch("elevenlabs.ElevenLabs") as factory:
                client = factory.return_value
                self.assertEqual(probe_voice("wait-why"), {"status": "verified"})
                client.voices.get.assert_called_once_with("voice", request_options={"max_retries": 0})
                client.text_to_speech.convert.assert_not_called()
