import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.knowledge.evaluation import diagnose_depth


class KnowledgeDepthTests(unittest.TestCase):
    def test_depths_use_one_ranking_and_preserve_missing_groups(self):
        rows = [
            {"case_id": "p1", "channel_id": "ainsider", "expect_empty": False,
             "relevant_ranks": [1, 7], "hits": [{"asset_id": None}]},
            {"case_id": "p2", "channel_id": "wait-why", "expect_empty": False,
             "relevant_ranks": [None], "hits": []},
            {"case_id": "n1", "channel_id": "ainsider", "expect_empty": True,
             "relevant_ranks": [], "hits": [{"asset_id": None}]},
            {"case_id": "n2", "channel_id": "wait-why", "expect_empty": True,
             "relevant_ranks": [], "hits": []},
        ]
        with patch("contentflow.knowledge.evaluation.evaluate", return_value={
            "scope": "public-only", "backend": "test", "corpora": {}, "cases": rows,
        }) as evaluate:
            result = diagnose_depth(Path("."), [], public_only=True, depths=(1, 5, 10))
            evaluate.assert_called_once_with(Path("."), [], top_k=10, public_only=True)
        first, _, last = result["depths"]
        self.assertEqual(first["overall"]["passed_cases"], 1)
        self.assertEqual(last["overall"]["passed_cases"], 2)
        self.assertEqual(first["overall"]["mean_labeled_group_recall"], .25)
        self.assertEqual(last["overall"]["mean_labeled_group_recall"], .5)
        self.assertEqual(last["by_channel"]["ainsider"]["passed_cases"], 1)
        self.assertEqual(result["negative_cases_with_hits"], ["n1"])
        self.assertEqual(result["positive_groups_missing_within_max_depth"],
                         [{"case_id": "p2", "channel_id": "wait-why", "missing_groups": 1}])
        self.assertEqual(result["generation_requests"], 0)

    def test_invalid_depths_fail_before_evaluation(self):
        with patch("contentflow.knowledge.evaluation.evaluate") as evaluate:
            for depths in ((), (3, 1), (5, 5), (True,), (21,)):
                with self.subTest(depths=depths), self.assertRaises(ValueError):
                    diagnose_depth(Path("."), [], depths=depths)
            evaluate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
