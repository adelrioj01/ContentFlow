"""Read historical local experiment cost records for one channel.

No provider, invoice or billing API calls. Includes live paired planning runs,
separate visual recovery and rank replay attempts; excludes simulations,
operator production jobs, TTS, media generation/render and subscriptions.
Missing estimates are unknown, not zero. Separate cost scope from job overview.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path

from ..assets import resolve_inside
from ..channels import load_channel
from .contracts import RateCard

ROOT = Path(__file__).resolve().parents[2]
CASE_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
RUN_ID = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{8}\Z")


def read(path: Path, root: Path):
    boundary=(root / "out").resolve()
    if not boundary.is_relative_to(root.resolve()) or path.is_symlink() or not path.resolve().is_relative_to(boundary) or path.stat().st_size > 32_000_000:
        raise ValueError("Unsafe experiment metadata path.")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected an experiment metadata object.")
    return value


def number(value, *, integer=False):
    if integer:
        return value if type(value) is int and value >= 0 else None
    return value if type(value) in (float, int) and math.isfinite(value) and value >= 0 else None


def channel_for_arm(root: Path, folder: Path) -> str | None:
    folder = folder.resolve()
    if folder.name != "agentic" or not folder.is_relative_to((root / "out/evals").resolve()):
        return None
    experiment = read(folder.parent.parent / "experiment.json", root)
    if experiment.get("mode") != "live" or folder.parent.name not in experiment.get("case_ids", []):
        return None
    bundle = read(folder / "workflow.json", root)
    channel = bundle.get("channel_id")
    if not isinstance(channel, str) or not CASE_ID.fullmatch(channel):
        return None
    return channel


def fixed_rate_cost(usage: dict, rate: RateCard | None, model: str) -> float | None:
    if not rate or rate.model != model or usage.get("complete_usage") is not True:
        return None
    counts = [number(usage.get(key), integer=True) for key in ("input_tokens", "output_tokens", "web_tool_calls")]
    if any(v is None for v in counts):
        return None
    calls = usage.get("calls", [])
    if not calls or not all(isinstance(row, dict) and row.get("model") in {None, model} and row.get("status") in {"success", "cached"} for row in calls):
        return None
    for key, expected in zip(("input_tokens", "output_tokens", "tool_calls"), counts):
        per_call = [number(row.get(key), integer=True) for row in calls]
        if any(v is None for v in per_call) or sum(per_call) != expected:
            return None
    calculated = round((counts[0]*rate.input_per_million + counts[1]*rate.output_per_million)/1e6 + counts[2]*rate.web_tool_per_call, 8)
    recorded = number(usage.get("estimated_cost_usd"))
    if recorded is not None and abs(recorded-calculated) >= 1e-8:
        return None
    return number(calculated)


def summarize_rows(rows: list[dict]) -> dict:
    costs = [r["estimated_usd"] for r in rows if r["estimated_usd"] is not None]
    attempts = [r["attempted_requests"] for r in rows if r["attempted_requests"] is not None]
    return {"records": len(rows), "complete_estimate_records": len(costs), "unknown_estimate_records": len(rows)-len(costs),
            "known_subset_estimated_usd": round(sum(costs), 8) if costs else None,
            "all_records_estimated_usd": round(sum(costs), 8) if costs and len(costs) == len(rows) else None,
            "known_attempted_requests": sum(attempts) if attempts else None,
            "attempt_count_complete": bool(rows) and len(attempts) == len(rows)}


def report(root: Path, channel_id: str) -> dict:
    load_channel(root, channel_id)
    rows = []
    incomplete_attribution = 0
    for experiment in sorted((root / "out/evals").glob("*/experiment.json")):
        if not RUN_ID.fullmatch(experiment.parent.name) or not experiment.resolve().is_relative_to((root / "out/evals").resolve()):
            continue
        try:
            config = read(experiment, root)
            if config.get("mode") != "live":
                continue
            case_ids = config["case_ids"]
            if len(set(case_ids)) != len(case_ids) or not all(isinstance(s, str) and CASE_ID.fullmatch(s) for s in case_ids):
                raise ValueError("Invalid case IDs.")
            rate = RateCard.model_validate(config["rate_card"]) if config.get("rate_card") else None
            model = config["model"]
        except (OSError, ValueError, TypeError, KeyError):
            incomplete_attribution += 1
            continue
        for case in case_ids:
            folder = experiment.parent / case
            try:
                selected = channel_for_arm(root, folder / "agentic")
            except (OSError, ValueError, TypeError):
                selected = None
            if selected != channel_id:
                if selected is None:
                    incomplete_attribution += 1
                continue
            for arm in ("baseline", "agentic"):
                usage = None
                cost = None
                try:
                    usage = read(folder / arm / "usage.json", root)
                    result = read(folder / arm / "result.json", root)
                    if (result.get("mode") == "live" and result.get("case_id") == case and result.get("arm") == arm
                            and result.get("usage") == usage):
                        calculated = fixed_rate_cost(usage, rate, model)
                        recorded = number(result.get("estimated_cost_usd"))
                        if calculated is not None and recorded is not None and abs(calculated-recorded) < 1e-8:
                            cost = recorded
                except (OSError, ValueError, TypeError, KeyError):
                    pass
                rows.append({"scope": "paired_planning", "run": experiment.parent.name, "case_id": case, "arm": arm,
                             "attempted_requests": number((usage or {}).get("attempted_requests"), integer=True), "estimated_usd": cost})
            # A separate optional paid judge has its own ledger and must not
            # disappear from cost reporting. No historical run required it yet.
            judge = folder / "judge"
            if config.get("judge_model") and judge.is_dir():
                usage = None
                try:
                    usage = read(judge / "usage.json", root)
                except (OSError, ValueError, TypeError):
                    pass
                rows.append({"scope": "independent_judge", "run": experiment.parent.name, "case_id": case,
                             "attempted_requests": number((usage or {}).get("attempted_requests"), integer=True),
                             "estimated_usd": number((usage or {}).get("estimated_cost_usd")) if (usage or {}).get("complete_usage") is True else None})
    for dirname, scope, source_key, request_scope in (
            ("recovery", "visual_recovery", "source_run", "visual_only_recovery_not_paired_benchmark"),
            ("routing", "rank_replay", "source", "single_rank_replay_not_full_workflow")):
        parent = root / "out" / dirname
        for result_path in sorted(parent.glob("*/result.json")):
            if not RUN_ID.fullmatch(result_path.parent.name) or not result_path.resolve().is_relative_to(parent.resolve()):
                continue
            try:
                result = read(result_path, root)
                if result.get("scope") != request_scope:
                    continue
                source = resolve_inside(root, result[source_key].replace("\\", "/"))
                selected = channel_for_arm(root, source)
                if selected != channel_id:
                    if selected is None:
                        incomplete_attribution += 1
                    continue
                usage = result.get("usage") or {}
                if not isinstance(usage, dict):
                    raise ValueError("Invalid usage object.")
                if dirname == "recovery" and usage != read(result_path.parent / "usage.json", root):
                    cost = None
                elif usage.get("complete_usage") is True and dirname == "recovery":
                    experiment = read(source.parent.parent / "experiment.json", root)
                    rate = RateCard.model_validate(experiment["rate_card"]) if experiment.get("rate_card") else None
                    calculated = fixed_rate_cost(usage, rate, experiment["model"])
                    recorded = number(result.get("estimated_cost_usd"))
                    cost = recorded if calculated is not None and recorded is not None and abs(calculated-recorded) < 1e-8 else None
                elif usage.get("complete_usage") is True and dirname == "routing":
                    recorded = number(usage.get("estimated_cost_usd"))
                    calls = usage.get("calls", [])
                    costs = [number(row.get("estimated_usd")) for row in calls if isinstance(row, dict)]
                    cost = recorded if (calls and len(costs)==len(calls) and all(v is not None for v in costs)
                                        and recorded is not None and abs(sum(costs)-recorded) < 1e-8) else None
                else:
                    cost = None
                rows.append({"scope": scope, "run": result_path.parent.name,
                             "attempted_requests": number(usage.get("attempted_requests"), integer=True), "estimated_usd": cost})
            except (OSError, ValueError, TypeError, KeyError):
                incomplete_attribution += 1
                continue
    by_scope = defaultdict(list)
    for row in rows:
        by_scope[row["scope"]].append(row)
    return {"scope": "historical_live_experiment_records_only", "channel_id": channel_id, "provider_requests_now": 0,
            "summary": summarize_rows(rows), "by_scope": {k: summarize_rows(v) for k, v in sorted(by_scope.items())},
            "records": rows, "experiment_records_with_unknown_channel_or_metadata_excluded": incomplete_attribution,
            "invoice_verified": False, "total_channel_cost_verified": False,
            "limitations": ["not a provider invoice or account-wide bill", "rank replay estimates reconcile stored per-call costs, not independent historical pricing", "excludes normal production jobs, TTS, renderer and subscriptions",
                            "only locally recorded experiments, not all possible API calls", "missing or unattributable records may mean additional cost"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", required=True)
    args = parser.parse_args()
    print(json.dumps(report(ROOT, args.channel), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
