"""Offline inventory and comparison of saved real rank inputs/replays.

This module deliberately has no live execution mode. It estimates a bounded
future sample from existing inputs; no provider credentials or calls are used.
Repeated versions of a single brief are not independent benchmark cases.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
from statistics import mean

from ..agentic.contracts import Rank, Rankings, WorkflowConfig
from ..agentic.policy import ExecutionPolicy, canonical_request, conservative_input_estimate, request_key
from ..assets import resolve_inside, sha256_file

ROOT = Path(__file__).resolve().parents[2]


def read(path: Path, boundary: Path) -> dict:
    if path.is_symlink() or not path.resolve().is_relative_to(boundary.resolve()) or path.stat().st_size > 32_000_000:
        raise ValueError("Unsafe or oversized experiment metadata.")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected an experiment metadata object.")
    return value


def numeric(value, *, integer=False):
    return value if (type(value) is int and value >= 0 if integer else type(value) in (int, float) and math.isfinite(value) and value >= 0) else None


def digest(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def rank_order(rows: list[dict], ids: set[str]) -> list[Rank]:
    parsed = Rankings.model_validate({"rankings": [{k: v for k, v in row.items() if k != "weighted_score"} for row in rows]})
    if len(parsed.rankings) != len(ids) or set(r.idea_id for r in parsed.rankings) != ids:
        raise ValueError("Every source idea must be ranked exactly once.")
    return sorted(parsed.rankings, key=lambda r: (-r.total, r.idea_id))


def compare_orders(original: list[Rank], routed: list[Rank]) -> dict:
    o, r = [row.idea_id for row in original], [row.idea_id for row in routed]
    if len(o) < 2 or len(o) != len(set(o)) or len(r) != len(o) or set(o) != set(r):
        raise ValueError("Ranking coverage mismatch.")
    position = {idea: i for i, idea in enumerate(r)}
    discordant = sum(position[a] > position[b] for a, b in itertools.combinations(o, 2))
    count = len(o) * (len(o) - 1) // 2
    by_id = {row.idea_id: row.total for row in routed}
    return {"candidate_count": len(o), "top1_match": o[0] == r[0],
            "top2_overlap_fraction": len(set(o[:2]) & set(r[:2])) / 2,
            "kendall_tau_ordered_with_id_tie_break": round(1 - 2 * discordant / count, 4),
            "mean_absolute_weighted_score_difference": round(mean(abs(row.total - by_id[row.idea_id]) for row in original), 3)}


def source_input(root: Path, folder: Path) -> dict:
    folder = folder.resolve()
    boundary = (root / "out/evals").resolve()
    if not boundary.is_relative_to(root.resolve()) or folder.name != "agentic" or not folder.is_relative_to(boundary):
        raise ValueError("Expected local agentic benchmark arm.")
    experiment = read(folder.parent.parent / "experiment.json", boundary)
    if experiment.get("mode") != "live" or folder.parent.name not in experiment.get("case_ids", []):
        raise ValueError("Synthetic or non-live source excluded.")
    bundle, state, usage, result = [read(folder / name, folder) for name in ("workflow.json", "planning-report.json", "usage.json", "result.json")]
    if result.get("mode") != "live" or result.get("case_id") != folder.parent.name or result.get("arm") != "agentic" or result.get("usage") != usage:
        raise ValueError("Stored source result disagrees with usage or case provenance.")
    config = WorkflowConfig.model_validate(bundle["config"])
    if config.web_research or experiment.get("model") != config.model or config.model_for("rank") != config.model:
        raise ValueError("Source is not a fixed-model, no-web comparison.")
    if config.execution_policy and (config.execution_policy.cache_responses or config.execution_policy.role_models):
        raise ValueError("Cached or routed source excluded.")
    calls = [r for r in usage["calls"] if r["role"] == "rank"]
    if len(calls) != 1 or calls[0]["status"] != "success" or calls[0].get("model") not in (None, config.model):
        raise ValueError("Source has no single successful fixed-model rank call.")
    idea_ids = {row["id"] for row in state["ideas"]}
    if len(idea_ids) != len(state["ideas"]):
        raise ValueError("Repeated idea ID.")
    order = rank_order(state["rankings"], idea_ids)
    if state["selected"]["id"] != order[0].idea_id:
        raise ValueError("Source selection does not match stored ranking.")
    payload = {"brief": bundle["brief"], "ideas": state["ideas"], "evidence": state.get("evidence", []), "web_summary": state.get("web_summary", "")}
    prompt = bundle["prompts"]["rank"]
    # Hash only comparable request contents; model is intentionally excluded.
    input_hash = request_key(canonical_request("model-independent", "rank", prompt, payload, Rankings.model_json_schema(), config.max_output_tokens))
    return {"source": str(folder.relative_to(root)), "source_model": config.model, "source_call": calls[0],
            "brief_sha256": digest(bundle["brief"]), "input_sha256": input_hash,
            "workflow_sha256": sha256_file(folder / "workflow.json"), "report_sha256": sha256_file(folder / "planning-report.json"),
            "prompt": prompt, "payload": payload, "output_cap": config.max_output_tokens, "order": order, "idea_ids": idea_ids}


def audit(root: Path, policy: ExecutionPolicy, *, budget: float) -> dict:
    if (set(policy.role_models) != {"rank"} or policy.cache_responses or policy.max_estimated_usd is None
            or not 0 < budget <= 5 or policy.max_estimated_usd > .5):
        raise ValueError("Use a rank-only, uncached policy with per-request estimate cap <= 0.50 and aggregate cap <= 5 USD.")
    routed_model = policy.role_models["rank"]
    if routed_model not in policy.rates:
        raise ValueError("Missing routed model rate.")
    for boundary in (root / "out/evals", root / "out/routing"):
        if not boundary.resolve().is_relative_to(root.resolve()):
            raise ValueError("Unsafe local experiment directory.")
    sources, excluded, seen_inputs = [], [], set()
    by_path = {}
    for folder in sorted((root / "out/evals").glob("*/*/agentic")):
        try:
            source = source_input(root, folder)
            if source["source_model"] == routed_model or source["source_model"] not in policy.rates:
                raise ValueError("Source model is not a distinct rated model.")
            by_path[folder.resolve()] = source
            if source["input_sha256"] in seen_inputs:
                excluded.append({"source": source["source"], "reason": "duplicate_rank_input"})
                continue
            seen_inputs.add(source["input_sha256"])
            sources.append(source)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            excluded.append({"source": str(folder.relative_to(root)), "reason": type(exc).__name__})
    matches, invalid_replays = [], []
    seen_replays = set()
    for file in sorted((root / "out/routing").glob("*/result.json")):
        try:
            result = read(file, root / "out/routing")
            if result.get("scope") != "single_rank_replay_not_full_workflow" or result.get("status") != "success" or result.get("routed_model") != routed_model:
                raise ValueError("Not a matching successful single-role replay.")
            existing = by_path[resolve_inside(root, result["source"].replace("\\", "/"))]
            if (existing["workflow_sha256"] != result["source_workflow_sha256"] or existing["report_sha256"] != result["source_report_sha256"]
                    or existing["source_model"] != result["source_model"] or existing["order"][0].idea_id != result["source_selected_id"]):
                raise ValueError("Source provenance mismatch.")
            if existing["input_sha256"] in seen_replays:
                raise ValueError("Repeated rank input already counted.")
            routed = rank_order(result["rankings"], existing["idea_ids"])
            if routed[0].idea_id != result["selected_id"]:
                raise ValueError("Replay selection does not match stored ranks.")
            calls = result["usage"]["calls"]
            if len(calls) != 1 or calls[0]["role"] != "rank" or calls[0]["status"] != "success" or calls[0].get("model") != routed_model:
                raise ValueError("Unexpected recorded replay calls.")
            seen_replays.add(existing["input_sha256"])
            metrics = compare_orders(existing["order"], routed)
            original_cost, replay_cost = numeric(existing["source_call"].get("estimated_usd")), numeric(calls[0].get("estimated_usd"))
            matches.append({"source": existing["source"], "replay": str(file.parent.relative_to(root)),
                            "brief_sha256": existing["brief_sha256"], **metrics,
                            "original_estimated_usd": original_cost, "routed_estimated_usd": replay_cost,
                            "original_elapsed_ms": numeric(existing["source_call"].get("elapsed_ms"), integer=True), "routed_elapsed_ms": numeric(calls[0].get("elapsed_ms"), integer=True)})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            invalid_replays.append({"replay": file.parent.name, "reason": type(exc).__name__})
    prospective, total = [], 0.0
    for source in sources:
        raw = canonical_request(routed_model, "rank", source["prompt"], source["payload"], Rankings.model_json_schema(), source["output_cap"])
        reservation = policy.rates[routed_model].cost(conservative_input_estimate(raw), source["output_cap"])
        completed = source["input_sha256"] in seen_replays
        within = not completed and reservation <= policy.max_estimated_usd and total + reservation <= budget
        if within:
            total += reservation
        prospective.append({"source": source["source"], "source_model": source["source_model"],
                            "input_sha256": source["input_sha256"], "brief_sha256": source["brief_sha256"],
                            "candidate_count": len(source["order"]), "estimated_reservation_usd": round(reservation, 8),
                            "already_verified_replay": completed, "within_planning_budget": within})
    return {"scope": "offline_rank_replay_inventory_and_agreement", "generation_requests": 0,
            "routed_model": routed_model, "eligible_distinct_rank_inputs": len(sources),
            "eligible_distinct_briefs": len({s['brief_sha256'] for s in sources}),
            "future_sample_estimated_cap_usd": budget, "future_sample_estimated_reservation_usd": round(total, 8),
            "inputs_within_estimated_budget": sum(row["within_planning_budget"] for row in prospective),
            "prospective_inputs": prospective, "excluded_sources": excluded, "completed_verified_replays": len(matches),
            "replayed_distinct_briefs": len({r['brief_sha256'] for r in matches}),
            "top1_matches": sum(r["top1_match"] for r in matches), "existing_replay_metrics": matches,
            "excluded_replays": invalid_replays, "production_routing_equivalence_proven": False,
            "limitations": ["reservation is a list-price estimate, not billed cost", "rank agreement is not quality or retention",
                            "multiple candidate sets for one brief are not independent case evidence", "no future requests executed"]}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--policy", type=Path, required=True)
    p.add_argument("--budget-usd", type=float, required=True, help="Prospective planning cap only; no spend")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    policy = ExecutionPolicy.model_validate_json(args.policy.read_text(encoding="utf-8-sig"))
    result = audit(ROOT, policy, budget=args.budget_usd)
    payload = json.dumps(result, indent=2) + "\n"
    if args.output:
        destination = args.output.resolve()
        if not destination.is_relative_to((ROOT / "out").resolve()):
            p.error("Output must be underneath out/.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x", encoding="utf-8") as file:
            file.write(payload)
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
