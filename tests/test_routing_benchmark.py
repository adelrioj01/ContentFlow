"""Verify three-arm wiring without any provider or media subprocess."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.evals.runner import run_benchmark

ROOT = Path(__file__).resolve().parents[1]


class RoutingBenchmarkTests(unittest.TestCase):
    def test_three_arm_routing_selects_only_rank_for_both_channels(self):
        for dataset in ("briefs.v1.jsonl", "wait-why.v1.jsonl"):
            with self.subTest(dataset=dataset), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "run"
                with patch("contentflow.evals.runner.OpenAIProvider") as live:
                    summary = run_benchmark(ROOT, ROOT / "evals/datasets" / dataset, output,
                                            mode="simulated", limit=1, compare_routing=True)
                    live.assert_not_called()
                self.assertEqual(set(summary["arms"]), {"baseline", "agentic", "agentic_routed"})
                self.assertEqual(summary["external_provider_requests"], 0)
                self.assertFalse(summary["quality_comparison_available"])
                self.assertFalse((output / "human-ratings.template.csv").exists())
                for arm, metrics in summary["arms"].items():
                    self.assertEqual(metrics["contract_passes"], 1)
                    self.assertIsNone(metrics["estimated_total_usd"])
                    self.assertIsNone(metrics["known_input_tokens"])
                rows = json.loads((output / "results.json").read_text(encoding="utf-8"))
                for row in rows:
                    for call in row["usage"]["calls"]:
                        routed = row["arm"] == "agentic_routed" and call["role"] == "rank"
                        self.assertEqual(call["model"], "fixture-routed-rank" if routed else "fixture")
                    self.assertIsNone(row["judgment"])
                fixed = next(r for r in rows if r["arm"] == "agentic")
                routed = next(r for r in rows if r["arm"] == "agentic_routed")
                self.assertEqual([c["role"] for c in fixed["usage"]["calls"]],
                                 [c["role"] for c in routed["usage"]["calls"]])
                self.assertIn("simulated rank-role", (output / "report.md").read_text(encoding="utf-8"))

    def test_three_arm_rejects_live_and_custom_providers_before_execution(self):
        with tempfile.TemporaryDirectory() as tmp, patch("contentflow.evals.runner.OpenAIProvider") as live:
            output = Path(tmp) / "run"
            for mode, extra in (("live", {}), ("simulated", {"provider_factory": lambda _: None})):
                with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "fixture-only"):
                    run_benchmark(ROOT, ROOT / "evals/datasets/briefs.v1.jsonl", output,
                                  mode=mode, limit=1, compare_routing=True, **extra)
            self.assertFalse(output.exists())
            live.assert_not_called()


if __name__ == "__main__":
    unittest.main()
