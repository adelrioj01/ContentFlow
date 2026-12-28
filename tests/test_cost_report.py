import json
import shutil
import tempfile
import unittest
from pathlib import Path

from contentflow.evals.cost_report import report, summarize_rows

ROOT = Path(__file__).resolve().parents[1]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


class CostReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "channels", self.root / "channels")

    def experiment(self, id, *, channel="wait-why", mode="live", unknown=False):
        folder = self.root / "out/evals" / id
        write(folder / "experiment.json", {"mode": mode, "model": "model", "case_ids": ["case-a"],
                                          "rate_card": {"model": "model", "input_per_million": 1, "output_per_million": 2, "price_as_of": "fixture"}})
        write(folder / "case-a/agentic/workflow.json", {"channel_id": channel})
        for arm in ("baseline", "agentic"):
            usage = {"attempted_requests": 1, "complete_usage": not unknown, "input_tokens": 100, "output_tokens": 50,
                     "web_tool_calls": 0, "calls": [{"model": "model", "status": "success", "input_tokens": 100, "output_tokens": 50, "tool_calls": 0}]}
            write(folder / f"case-a/{arm}/usage.json", usage)
            write(folder / f"case-a/{arm}/result.json", {"mode": mode, "case_id": "case-a", "arm": arm, "usage": usage,
                                                        "status": "blocked", "estimated_cost_usd": .0002 if not unknown else None})
        return folder / "case-a/agentic"

    def test_scope_and_separate_paid_recovery_replay(self):
        folder = self.experiment("20261224T120000Z-00000001")
        self.experiment("20261224T120001Z-00000002", mode="simulated")
        self.experiment("20261224T120002Z-00000003", channel="ainsider")
        src = str(folder.relative_to(self.root))
        usage = {"complete_usage": True, "attempted_requests": 1, "estimated_cost_usd": .0001,
                 "input_tokens": 100, "output_tokens": 0, "web_tool_calls": 0,
                 "calls": [{"model": "model", "status": "success", "input_tokens": 100, "output_tokens": 0, "tool_calls": 0, "estimated_usd": .0001}]}
        rec = self.root / "out/recovery/20261224T120003Z-00000004"
        write(rec / "result.json", {"scope": "visual_only_recovery_not_paired_benchmark", "source_run": src,
                                   "usage": usage, "estimated_cost_usd": .0001})
        write(rec / "usage.json", usage)
        write(self.root / "out/routing/20261224T120004Z-00000005/result.json", {"scope": "single_rank_replay_not_full_workflow",
                                                                            "source": src, "usage": usage})
        output = report(self.root, "wait-why")
        self.assertEqual(output["summary"]["records"], 4)
        self.assertAlmostEqual(output["summary"]["all_records_estimated_usd"], .0006)
        self.assertEqual(output["summary"]["known_attempted_requests"], 4)
        self.assertFalse(output["invoice_verified"])

    def test_unknown_usage_keeps_all_records_total_unknown(self):
        self.experiment("20261224T120000Z-00000001")
        self.experiment("20261224T120001Z-00000002", unknown=True)
        output = report(self.root, "wait-why")
        self.assertIsNone(output["summary"]["all_records_estimated_usd"])
        self.assertEqual(output["summary"]["unknown_estimate_records"], 2)
        self.assertEqual(output["summary"]["known_subset_estimated_usd"], .0004)

    def test_inconsistent_estimate_or_mismatched_copied_usage_is_unknown(self):
        folder = self.experiment("20261224T120000Z-00000001")
        result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        result["estimated_cost_usd"] = .001
        write(folder / "result.json", result)
        output = report(self.root, "wait-why")
        self.assertEqual(output["summary"]["unknown_estimate_records"], 1)
        self.assertEqual(output["summary"]["known_subset_estimated_usd"], .0002)

    def test_empty_is_not_free(self):
        self.assertIsNone(summarize_rows([])["all_records_estimated_usd"])
        self.assertFalse(summarize_rows([])["attempt_count_complete"])


if __name__ == "__main__":
    unittest.main()
