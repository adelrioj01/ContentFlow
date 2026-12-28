import json
import tempfile
import unittest
from pathlib import Path

from contentflow.agentic.contracts import Rank, WorkflowConfig
from contentflow.agentic.policy import ExecutionPolicy, ModelRate
from contentflow.assets import sha256_file
from contentflow.evals.routing_audit import audit, compare_orders, source_input


def write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def ranks(ids=("idea-a", "idea-b", "idea-c")):
    return [dict(idea_id=idea, relevance=90-i*10, novelty=90-i*10, hook=90-i*10, payoff=90-i*10,
                 feasibility=90-i*10, rationale="fixture") for i, idea in enumerate(ids)]


class RoutingAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        rate = ModelRate(input_per_million=1, output_per_million=1, price_as_of="fixture")
        self.policy = ExecutionPolicy(role_models={"rank": "small"}, rates={"main": rate, "small": rate}, max_estimated_usd=.4)

    def source(self, name="first", brief="same", idea_text="A", mode="live"):
        folder = self.root / "out/evals" / name / "case-a/agentic"
        write(folder.parent.parent / "experiment.json", {"mode": mode, "model": "main", "case_ids": ["case-a"]})
        write(folder / "workflow.json", {"config": WorkflowConfig(model="main").model_dump(),
                                           "brief": {"topic": brief}, "prompts": {"rank": "test"}})
        write(folder / "planning-report.json", {"ideas": [{"id": row["idea_id"], "hook": idea_text} for row in ranks()],
                                                  "rankings": ranks(), "selected": {"id": "idea-a"}})
        usage = {"calls": [{"role": "rank", "status": "success", "model": "main", "estimated_usd": .003, "elapsed_ms": 10}]}
        write(folder / "usage.json", usage)
        write(folder / "result.json", {"mode": mode, "case_id": "case-a", "arm": "agentic", "usage": usage})
        return folder

    def replay(self, folder, name="routed", order=("idea-a", "idea-c", "idea-b")):
        path = self.root / "out/routing" / name / "result.json"
        result = {"scope": "single_rank_replay_not_full_workflow", "status": "success", "source": str(folder.relative_to(self.root)),
                  "source_workflow_sha256": sha256_file(folder / "workflow.json"), "source_report_sha256": sha256_file(folder / "planning-report.json"),
                  "source_model": "main", "routed_model": "small", "source_selected_id": "idea-a", "selected_id": order[0],
                  "rankings": ranks(order), "usage": {"calls": [{"role": "rank", "status": "success", "model": "small", "estimated_usd": .001, "elapsed_ms": 20}]}}
        write(path, result)
        return path

    def test_orders_agreement_and_inversion(self):
        original = [Rank.model_validate(r) for r in ranks()]
        route = [Rank.model_validate(r) for r in ranks(("idea-c", "idea-b", "idea-a"))]
        result = compare_orders(original, route)
        self.assertFalse(result["top1_match"])
        self.assertEqual(result["kendall_tau_ordered_with_id_tie_break"], -1)
        self.assertEqual(result["top2_overlap_fraction"], .5)

    def test_real_input_dedup_and_distinct_brief_count(self):
        one = self.source("one")
        self.source("two", idea_text="Different candidates")
        self.source("three", mode="simulated")
        self.source("copy")
        self.replay(one)
        result = audit(self.root, self.policy, budget=.2)
        self.assertEqual(result["eligible_distinct_rank_inputs"], 2)
        self.assertEqual(result["eligible_distinct_briefs"], 1)
        self.assertEqual(result["completed_verified_replays"], 1)
        self.assertEqual(result["inputs_within_estimated_budget"], 1)
        self.assertEqual(result["generation_requests"], 0)
        self.assertFalse(result["production_routing_equivalence_proven"])

    def test_changed_source_replay_not_counted(self):
        folder = self.source()
        self.replay(folder)
        path = folder / "planning-report.json"
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        result = audit(self.root, self.policy, budget=.000001)
        self.assertEqual(result["completed_verified_replays"], 0)
        self.assertEqual(result["inputs_within_estimated_budget"], 0)
        self.assertEqual(len(result["excluded_replays"]), 1)

    def test_duplicate_replay_does_not_inflate_evidence(self):
        folder = self.source()
        self.replay(folder, "a")
        self.replay(folder, "b")
        result = audit(self.root, self.policy, budget=.2)
        self.assertEqual(result["completed_verified_replays"], 1)
        self.assertEqual(result["inputs_within_estimated_budget"], 0)
        self.assertEqual(len(result["excluded_replays"]), 1)

    def test_rejects_non_live_sources_and_unsafe_policy(self):
        folder = self.source(mode="simulated")
        with self.assertRaises(ValueError):
            source_input(self.root, folder)
        unsafe = self.policy.model_copy(update={"cache_responses": True})
        with self.assertRaises(ValueError):
            audit(self.root, unsafe, budget=.2)


if __name__ == "__main__":
    unittest.main()
