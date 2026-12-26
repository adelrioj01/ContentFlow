import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.assets import sha256_file
from contentflow.evals.release import review_release
from test_compliance import fixture


class ReleaseGate(unittest.TestCase):
    def test_exact_render_and_evidence_are_both_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            (job / "video.mp4").write_bytes(b"mock exact artifact")
            plan = {"headline":"Fixture", "narration":"Hello", "scenes":[{"title":"Fixture", "body":"Story", "durationSeconds":5, "caption":"Hello", "image":"sprite.png"}], "voiceover":"voice.mp3"}
            (job / "props.json").write_text(json.dumps(plan))
            evidence, destinations = fixture(("instagram",))
            digest = sha256_file(job / "video.mp4")
            evidence["artifact_sha256"] = digest
            evidence["approval"]["artifact_sha256"] = digest
            technical = {"status":"no_signal_warnings", "warnings":[]}
            with patch("contentflow.evals.release.inspect_media", return_value=technical):
                result = review_release(job, evidence, destinations)
                self.assertFalse(result["publication_ready"])
                self.assertEqual(result["issues"][0]["code"], "render_assets_not_reviewed")
                evidence["assets"][0]["path"] = "sprite.png"
                evidence["assets"][1]["path"] = "voice.mp3"
                result = review_release(job, evidence, destinations)
                self.assertTrue(result["publication_ready"])
                self.assertFalse(result["publication_authorized"])
                self.assertTrue((job / "release-review.json").is_file())
                self.assertIn("compliance_review", (job / "trace.jsonl").read_text(encoding="utf-8"))
                evidence["assets"][0]["rights_status"] = "denied"
                self.assertEqual(review_release(job,evidence,destinations)["status"], "block")

            technical = {"status":"technical_rejection", "warnings":[]}
            with patch("contentflow.evals.release.inspect_media", return_value=technical):
                self.assertFalse(review_release(job,evidence,destinations)["publication_ready"])


if __name__ == "__main__":
    unittest.main()
