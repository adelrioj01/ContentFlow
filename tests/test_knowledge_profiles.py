import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.knowledge.evaluation import compare_profiles, load_cases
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


if __name__ == "__main__":
    unittest.main()
