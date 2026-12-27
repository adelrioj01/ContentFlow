from dataclasses import replace
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.knowledge.evaluation import compare_profiles, evaluate, load_cases
from contentflow.knowledge.index import KnowledgeIndex
from contentflow.knowledge.sources import build_corpus

ROOT = Path(__file__).resolve().parents[1]


class KnowledgeProfileTests(unittest.TestCase):
    def test_default_and_experimental_profiles_preserve_scope(self):
        corpus = build_corpus(ROOT, "ainsider", include_history=False)
        default = KnowledgeIndex(corpus)
        explicit = KnowledgeIndex(corpus, profile="bm25-v1")
        experimental = KnowledgeIndex(corpus, profile="editorial-expansion-v2")
        self.assertEqual(default.search("audience promise"), explicit.search("audience promise"))
        for index in (default, experimental):
            self.assertEqual(index.search("OPENAI_API_KEY"), [])
            hits = index.search("audience promise", kind="guide")
            self.assertTrue(hits)
            self.assertTrue(all(h.chunk.source.channel_id == "ainsider" and h.chunk.source.kind == "guide" for h in hits))
        with self.assertRaises(ValueError):
            KnowledgeIndex(corpus, profile="unknown")

    def test_comparison_preserves_case_and_corpus_identity(self):
        cases = load_cases(ROOT, "evals/datasets/knowledge.v1.jsonl")
        report = compare_profiles(ROOT, cases, public_only=True)
        self.assertEqual(report["case_count"], 21)
        self.assertEqual(report["baseline"]["passed_cases"], 21)
        self.assertEqual(report["baseline"]["profile"], "bm25-v1")
        self.assertEqual(report["experimental"]["profile"], "editorial-expansion-v2")
        self.assertEqual(report["generation_requests"], 0)
        self.assertEqual(report["baseline"]["negative_pass_rate"], 1.0)
        self.assertEqual(report["experimental"]["negative_pass_rate"], 1.0)

    def test_rejects_corpus_drift(self):
        baseline = {"corpora": {"ainsider": {"corpus_sha256": "a"}}}
        changed = {"corpora": {"ainsider": {"corpus_sha256": "b"}}}
        with patch("contentflow.knowledge.evaluation.evaluate", side_effect=[baseline, changed]):
            with self.assertRaisesRegex(ValueError, "Corpus changed"):
                compare_profiles(ROOT, [])

    def test_transfer_dataset_and_negative_controls(self):
        cases = load_cases(ROOT, "evals/datasets/knowledge.transfer.v1.jsonl")
        report = compare_profiles(ROOT, cases, public_only=True)
        self.assertEqual(report["case_count"], 10)
        self.assertEqual(set(report["corpus_sha256"]), {"ainsider", "wait-why"})
        self.assertEqual(report["baseline"]["negative_pass_rate"], 1.0)
        self.assertEqual(report["experimental"]["negative_pass_rate"], 1.0)
        self.assertGreaterEqual(report["baseline"]["passed_cases"], 9)

    def test_precision_counts_chunks_while_recall_counts_groups(self):
        cases = load_cases(ROOT, "evals/datasets/knowledge.operator.v1.jsonl")
        positive = next(case for case in cases if case.case_id == "operator-ai-hook")
        negative = next(case for case in cases if case.expect_empty)
        overlapping = replace(positive, expected=positive.expected * 2)
        report = evaluate(ROOT, [overlapping, negative], public_only=True)
        row, control = report["cases"]
        self.assertEqual(row["relevant_ranks"], [1, 1])
        self.assertEqual(row["labeled_hit_ranks"], [1])
        self.assertEqual(row["labeled_group_recall_at_k"], 1.0)
        self.assertEqual(row["labeled_precision_at_k"], 0.2)
        self.assertIsNone(control["labeled_precision_at_k"])
        self.assertEqual(report["mean_labeled_precision_at_k"], 0.2)
        original = evaluate(ROOT, [positive, negative], public_only=True)
        self.assertNotEqual(report["cases_sha256"], original["cases_sha256"])

    def test_rejects_case_content_drift_even_with_same_ids(self):
        baseline = {"corpora": {}, "cases": [{"case_id": "id"}], "cases_sha256": "a"}
        changed = baseline | {"cases_sha256": "b"}
        with patch("contentflow.knowledge.evaluation.evaluate", side_effect=[baseline, changed]):
            with self.assertRaisesRegex(ValueError, "same cases"):
                compare_profiles(ROOT, [])


if __name__ == "__main__":
    unittest.main()
