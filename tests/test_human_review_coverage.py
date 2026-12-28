import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from contentflow.evals.human import summarize_human

ROOT = Path(__file__).resolve().parents[1]
RUBRIC = json.loads((ROOT / "config/eval-rubric.v1.json").read_text(encoding="utf-8"))


class HumanReviewCoverageTests(unittest.TestCase):
    def summarize(self, rows, mapping=None):
        if mapping is None:
            mapping = {
                "first": {"a": "baseline", "b": "agentic"},
                "second": {"a": "agentic", "b": "baseline"},
                "unrated": {"a": "agentic", "b": "baseline"},
            }
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            mapping_file = directory / "mapping.json"
            ratings_file = directory / "ratings.csv"
            mapping_file.write_text(json.dumps(mapping), encoding="utf-8")
            with ratings_file.open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(["case_id", "candidate", "reviewer_id", *RUBRIC["weights"], "blockers", "rationale"])
                writer.writerows(rows)
            return summarize_human(ratings_file, mapping_file, RUBRIC)

    def test_equal_case_weight_with_unequal_reviewer_counts(self):
        rows = []
        for reviewer in ("editor-1", "editor-2", "editor-3"):
            rows.extend([
                ["first", "a", reviewer, *([60] * 6), "", "Fixture"],
                ["first", "b", reviewer, *([90] * 6), "Unsupported claim", "Fixture"],
            ])
        rows.extend([
            ["second", "a", "editor-1", *([70] * 6), "", "Fixture"],
            ["second", "b", "editor-1", *([80] * 6), "", "Fixture"],
            ["unrated", "a", "editor-1", *([90] * 6), "", "Fixture"],
            ["unrated", "b", "", *([""] * 8)],
        ])
        result = self.summarize(rows)
        self.assertEqual(result["mean_paired_delta"], 20)
        self.assertEqual(result["case_weighted_mean_paired_delta"], 10)
        self.assertEqual(result["case_coverage"], 2 / 3)
        self.assertEqual(result["eligible_cases"], 3)
        self.assertEqual(result["cases_with_complete_pair"], 2)
        self.assertEqual(result["incomplete_reviewer_case_pairs"], 1)
        self.assertEqual(result["agentic_gate_passes"], 0)
        self.assertEqual(result["case_results"][-1], {
            "case_id": "unrated", "complete_reviewer_pairs": 0, "mean_paired_delta": None,
        })

    def test_blank_template_has_zero_coverage_and_no_effect(self):
        result = self.summarize([["first", "a", "", *([""] * 8)]])
        self.assertEqual(result["case_coverage"], 0)
        self.assertIsNone(result["case_weighted_mean_paired_delta"])

    def test_partial_candidate_rating_is_not_silently_discarded(self):
        with self.assertRaisesRegex(ValueError, "Incomplete human rating row 2"):
            self.summarize([["first", "a", "editor-1", *([""] * 6), "", "Fixture"]])

    def test_rejects_duplicate_arm_mapping(self):
        with self.assertRaisesRegex(ValueError, "distinct baseline and agentic"):
            self.summarize([], {"first": {"a": "baseline", "b": "baseline"}})
