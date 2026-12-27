import http.client
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.studio import create_server
from contentflow.tooling.audit_summary import summarize_audit


class StudioTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.audit_path = self.root / "audit.jsonl"
        self.audit_path.write_text("", encoding="utf-8")
        self.server = create_server(self.root, "wait-why", 0, self.audit_path)
        self.worker = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01})
        self.worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.worker.join)
        self.addCleanup(self.server.shutdown)

    def request(self, path, *, method="GET", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.headers, response.read().decode("utf-8")
        finally:
            connection.close()

    def test_selected_channel_and_redacted_metadata(self):
        report = {
            "channel_id": "ainsider", "jobs_total": 1, "jobs_returned": 1,
            "inconsistent_channel_jobs_excluded": 0, "status_counts": {"failed": 1, "blocked": 0},
            "jobs_with_complete_llm_cost_estimate": 0, "known_subset_llm_estimated_usd": None,
            "jobs": [{
                "job_id": "<untrusted>", "workflow": "agentic", "status": "failed", "stage": "render",
                "attempted_model_requests": 2, "cache_hits": 0, "llm_estimated_usd": None,
                "guide_matches_current": True, "video_present_unverified": False,
                "recorded_technical_gate": None, "recorded_release_ready": False, "prompt": "PRIVATE",
            }],
        }
        with patch("contentflow.studio.overview", return_value=report) as read:
            status, headers, body = self.request("/?channel=ainsider")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertIn('value="ainsider" selected', body)
        self.assertIn("&lt;untrusted&gt;", body)
        self.assertNotIn("<untrusted>", body)
        self.assertNotIn("PRIVATE", body)
        self.assertIn("Unknown", body)
        read.assert_called_once_with(self.root, "ainsider")

    def test_invalid_requests_never_touch_job_data(self):
        with patch("contentflow.studio.overview") as read:
            self.assertEqual(self.request("/", headers={"Host": "other.example"})[0], 400)
            self.assertEqual(self.request("/?channel=../other")[0], 400)
            self.assertEqual(self.request("/?channel=wait-why&channel=ainsider")[0], 400)
            self.assertEqual(self.request("/media/video.mp4")[0], 404)
            self.assertEqual(self.request("/", method="POST")[0], 501)
        read.assert_not_called()

    def test_empty_real_repository_view(self):
        source = Path(__file__).resolve().parents[1] / "channels"
        shutil.copytree(source, self.root / "channels")
        status, _, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("No verified job records for this channel.", body)
        self.assertIn('value="wait-why" selected', body)

    def test_operator_selected_mcp_audit_is_filtered_by_selected_channel(self):
        source = Path(__file__).resolve().parents[1] / "channels"
        shutil.copytree(source, self.root / "channels")
        with patch("contentflow.studio.summarize_audit", wraps=summarize_audit) as read:
            status, _, body = self.request("/?channel=ainsider")
        self.assertEqual(status, 200)
        self.assertIn("Median recorded latency", body)
        read.assert_called_once_with(self.audit_path, "ainsider")
