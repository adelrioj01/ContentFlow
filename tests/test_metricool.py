import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from contentflow.metricool import FORMATS, check_handoff, prepare


class MetricoolHandoffTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.job = Path(directory.name)
        (self.job / "video.mp4").write_bytes(b"mock final artifact")
        (self.job / "props.json").write_text("{}", encoding="utf-8")
        (self.job / "manifest.json").write_text('{"channel_id":"wait-why"}', encoding="utf-8")
        when = (datetime.now(timezone.utc) + timedelta(days=2)).replace(second=0, microsecond=0).isoformat()
        self.intent = {"brand": "Wait Why", "destinations": [
            {"platform": network, "account": f"{network}-account", "visibility": "public", "publish_at": when,
             "metadata": {"caption": "Example", "format": form, "ai_label": False}}
            for network, form in FORMATS.items()
        ]}
        self.intent["destinations"][0]["metadata"].update(title="Example", made_for_kids=False)
        self.packet = prepare(self.job, self.intent)
        self.evidence = {"metricool_approval": {"packet_sha256": self.packet["packet_sha256"], "chat_reference": "user-message"}}

    def test_ready_uses_existing_release_review_and_performs_no_scheduling(self):
        accepted = {"publication_ready": True, "artifact_sha256": self.packet["video_sha256"],
                    "technical": {"technical": {"measurements": {"duration_seconds": 64.2}}}}
        with patch("contentflow.metricool.review_release", return_value=accepted) as review:
            result = check_handoff(self.job, self.packet, self.evidence)
            review.assert_called_once_with(self.job, self.evidence, self.packet["intent"]["destinations"], expect_audio=True)
        self.assertEqual(result["status"], "ready_for_metricool_planner")
        self.assertFalse(result["scheduled"])

    def test_missing_approval_changed_video_and_changed_destination_block_before_media_review(self):
        with patch("contentflow.metricool.review_release") as review:
            with self.assertRaisesRegex(ValueError, "user approval"):
                check_handoff(self.job, self.packet, {})
            changed = copy.deepcopy(self.packet)
            changed["intent"]["destinations"][1]["account"] = "different-account"
            with self.assertRaisesRegex(ValueError, "fresh approval"):
                check_handoff(self.job, changed, self.evidence)
            (self.job / "video.mp4").write_bytes(b"different final artifact")
            with self.assertRaisesRegex(ValueError, "fresh approval"):
                check_handoff(self.job, self.packet, self.evidence)
            review.assert_not_called()

    def test_draft_time_can_be_unset_but_cannot_be_scheduled(self):
        self.intent["destinations"][1]["publish_at"] = None
        packet = prepare(self.job, self.intent)
        evidence = {"metricool_approval": {"packet_sha256": packet["packet_sha256"], "chat_reference": "user-message"}}
        with self.assertRaisesRegex(ValueError, "scheduled time"):
            check_handoff(self.job, packet, evidence)

    def test_unready_release_and_other_channel_are_rejected(self):
        with patch("contentflow.metricool.review_release", return_value={"publication_ready": False}):
            with self.assertRaisesRegex(ValueError, "release review must pass"):
                check_handoff(self.job, self.packet, self.evidence)
        (self.job / "manifest.json").write_text(json.dumps({"channel_id": "ainsider"}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Wait Why jobs only"):
            prepare(self.job, self.intent)
