import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.operations import overview

ROOT = Path(__file__).resolve().parents[1]


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "channels", self.root / "channels")

    def job(self, id, *, channel="wait-why", usage=None, video=False, status="completed", **extra):
        folder = self.root / "out/jobs" / id
        folder.mkdir(parents=True)
        profile = (self.root / "channels" / f"{channel}.json").read_text(encoding="utf-8")
        guide = (self.root / "channels" / f"{channel}.md").read_text(encoding="utf-8")
        (folder / "channel.json").write_text(profile, encoding="utf-8")
        (folder / "channel-guide.md").write_text(guide, encoding="utf-8")
        manifest = {"job_id": id, "channel_id": channel, "channel_version": json.loads(profile)["profile_version"],
                    "channel_guide_sha256": hashlib.sha256(guide.encode()).hexdigest(), "status": status,
                    "stage": "done", "workflow": "agentic", "source": "PRIVATE_TEXT", "publication_ready": False}
        if video:
            manifest["video"] = "video.mp4"
            (folder / "video.mp4").write_bytes(b"mock video")
            (folder / "artifact-review.json").write_text(json.dumps({"decision": "pass"}), encoding="utf-8")
        manifest.update(extra)
        (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        if usage is not None:
            (folder / "usage.json").write_text(json.dumps(usage), encoding="utf-8")
        return folder

    def test_scope_and_cost_unknown_not_zero(self):
        one = self.job("20261224T110000Z-00000001", video=True, usage={"complete_usage": True, "estimated_cost_usd": .2,
                                                                 "attempted_requests": 3, "cache_hits": 1, "prompt": "PRIVATE"})
        self.job("20261224T110001Z-00000002", status="failed")
        self.job("20261224T110002Z-00000003", channel="ainsider", usage={"complete_usage": True, "estimated_cost_usd": 99})
        result = overview(self.root, "wait-why", limit=1)
        self.assertEqual(result["jobs_total"], 2)
        self.assertEqual(result["jobs_returned"], 1)
        self.assertEqual(result["jobs_with_video_present_unverified"], 1)
        self.assertEqual(result["known_subset_llm_estimated_usd"], .2)
        self.assertIsNone(result["all_jobs_llm_estimated_usd"])
        self.assertFalse(result["current_publication_authorized"])
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_channel_snapshot_mismatch_and_manifest_path_not_followed(self):
        folder = self.job("20261224T110000Z-00000001", video=True)
        # Edit the stored video reference to an unsafe path.
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        manifest["video"] = "../secret.mp4"
        (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertFalse(overview(self.root, "wait-why")["jobs"][0]["video_present_unverified"])
        (folder / "channel-guide.md").write_text("changed", encoding="utf-8")
        result = overview(self.root, "wait-why")
        self.assertEqual(result["jobs_total"], 0)
        self.assertEqual(result["inconsistent_channel_jobs_excluded"], 1)

    def test_legacy_and_other_channel_never_read_usage(self):
        other = self.job("20261224T110000Z-00000001", channel="ainsider")
        called = []
        from contentflow import operations
        real_read = operations._read
        def watch(folder, name, **kwargs):
            called.append((folder, name))
            return real_read(folder, name, **kwargs)
        with patch("contentflow.operations._read", side_effect=watch):
            result = overview(self.root, "wait-why")
        self.assertEqual(result["jobs_total"], 0)
        self.assertEqual(called, [(other, "manifest.json")])

    def test_all_known_usage_including_zero(self):
        self.job("20261224T110000Z-00000001", usage={"complete_usage": True, "estimated_cost_usd": 0, "attempted_requests": 0})
        result = overview(self.root, "wait-why")
        self.assertEqual(result["all_jobs_llm_estimated_usd"], 0)
        self.assertEqual(result["jobs_with_complete_llm_cost_estimate"], 1)


if __name__ == "__main__":
    unittest.main()
