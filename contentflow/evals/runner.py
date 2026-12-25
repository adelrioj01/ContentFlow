"""Paired, reproducible benchmark; paid execution is explicit."""
from __future__ import annotations

import csv
import hashlib
import json
import random
import time
from pathlib import Path

from ..agentic.contracts import WorkflowConfig
from ..agentic.providers import Ledger, OpenAIProvider
from ..agentic.policy import ExecutionPolicy, ModelRate
from ..agentic.workflow import PlanningRejected, create_agentic_plan
from ..channels import load_channel, resolve_brief
from ..planner import create_plan
from ..telemetry import TraceRecorder, usage_summary
from .contracts import Case, PairJudgment, RateCard
from .fixture import FixtureProvider
from .metrics import estimate_cost, plan_metrics, summarize, weighted_judgment


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_cases(path: Path, split: str, limit: int | None):
    cases = [Case.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len({c.case_id for c in cases}) != len(cases):
        raise ValueError("Duplicate benchmark case ID.")
    cases = [case for case in cases if split == "all" or case.split == split]
    if not cases:
        raise ValueError("No matching benchmark cases.")
    return cases[:limit] if limit is not None else cases


def run_arm(root, output, case, arm, channel, brief, config, mode, rubric, rate, provider_factory):
    job = output / case.case_id / arm
    job.mkdir(parents=True)
    trace = TraceRecorder(job / "trace.jsonl")
    provider = provider_factory(config) if provider_factory else (FixtureProvider(config) if mode == "simulated" else OpenAIProvider(config))
    start = time.monotonic()
    plan = None
    status, error_type = "success", None
    try:
        with trace.span("planning"):
            if arm == "baseline":
                plan = create_plan(brief, root / "prompts/v1/plan.md", config.model, channel=channel,
                                   job=job, provider=provider, max_output_tokens=config.max_output_tokens, execution_policy=config.execution_policy)
            else:
                plan = create_agentic_plan(root, job, brief, channel, config, provider)
        write_json(job / "plan.json", plan.model_dump(exclude_none=True))
    except Exception as exc:
        status = "blocked" if isinstance(exc, PlanningRejected) else "failed"
        error_type = type(exc).__name__
        plan = None
    usage_path = job / "usage.json"
    usage = json.loads(usage_path.read_text(encoding="utf-8")) if usage_path.is_file() else None
    row = {"case_id": case.case_id, "category": case.category, "split": case.split, "arm": arm, "mode": mode,
           "status": status, "error_type": error_type, "elapsed_ms": round((time.monotonic() - start) * 1000),
           "usage": usage, "metrics": plan_metrics(plan, brief, rubric) if plan is not None else None,
           "estimated_cost_usd": estimate_cost(usage, rate, config.model, mode), "judgment": None}
    write_json(job / "result.json", row)
    return row, plan


def judge_pair(root, output, case, channel, brief, pairs, rubric, judge_model, seed, provider_factory=None):
    if any(plan is None or not row["metrics"]["contract_pass"] for row, plan in pairs.values()):
        return {"status": "not_comparable", "reason": "one_or_both_contracts_failed"}
    order = ["baseline", "agentic"]
    random.Random(f"{seed}:{case.case_id}:judge").shuffle(order)
    job = output / case.case_id / "judge"
    job.mkdir()
    config = WorkflowConfig(model=judge_model, max_output_tokens=2500)
    provider = provider_factory(config) if provider_factory else OpenAIProvider(config)
    prompt = (root / "prompts/v2/benchmark-judge.md").read_text(encoding="utf-8")
    payload = {"brief": brief.model_dump(), "editorial_guide": channel.guide if channel else "",
               "rubric": rubric, "candidate_a": pairs[order[0]][1].model_dump(),
               "candidate_b": pairs[order[1]][1].model_dump()}
    # Save the label mapping separately; the judge never receives it.
    write_json(job / "blind-mapping.json", {"a": order[0], "b": order[1]})
    write_json(job / "judge-workflow.json", {"model": judge_model, "prompt": prompt, "payload": payload})
    ledger = Ledger(job / "usage.sqlite", 2)
    try:
        with TraceRecorder(job / "trace.jsonl").span("independent_judge"):
            reply = ledger.request("judge", provider.complete, "judge", prompt, payload, PairJudgment.model_json_schema())
            verdict = PairJudgment.model_validate_json(reply.content)
        for label, arm in zip(("a", "b"), order):
            pairs[arm][0]["judgment"] = weighted_judgment(getattr(verdict, label), rubric)
        result = {"status": "success"}
        write_json(job / "judgment.json", verdict.model_dump())
    except Exception as exc:
        result = {"status": "failed", "error_type": type(exc).__name__}
    finally:
        write_json(job / "usage.json", usage_summary(ledger.rows(), 2))
    return result


def write_csv(path, rows):
    fields = ["case_id", "split", "category", "arm", "mode", "status", "error_type", "elapsed_ms",
              "attempted_requests", "input_tokens", "output_tokens", "estimated_cost_usd",
              "contract_pass", "duration_error_seconds", "estimated_wpm", "judge_score"]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            usage, metrics, judgment = row.get("usage") or {}, row.get("metrics") or {}, row.get("judgment") or {}
            writer.writerow({**{k: row.get(k) for k in fields[:8]}, "attempted_requests": usage.get("attempted_requests"),
                             "input_tokens": usage.get("input_tokens") if usage.get("complete_usage") else None,
                             "output_tokens": usage.get("output_tokens") if usage.get("complete_usage") else None,
                             "estimated_cost_usd": row.get("estimated_cost_usd"), "contract_pass": metrics.get("contract_pass"),
                             "duration_error_seconds": metrics.get("absolute_duration_error_seconds"),
                             "estimated_wpm": metrics.get("estimated_words_per_minute"), "judge_score": judgment.get("weighted_score")})


def render_report(summary):
    def val(value):
        if value is None:
            return "—"
        return f"{value:.2f}" if isinstance(value, float) else str(value)
    lines = ["# ContentFlow paired benchmark", "", f"Mode: **{summary['mode']}** · Cases: {summary['cases']}", ""]
    if summary["mode"] == "simulated":
        lines += ["**Wiring-only synthetic run. No model quality, actual latency, token usage, or cost evidence.**", ""]
    arms = list(summary["arms"])
    lines += ["| Metric | " + " | ".join(arm.replace("_", " ").title() for arm in arms) + " |",
              "|---|" + "---:|" * len(arms)]
    for field in ("runs", "contract_passes", "blocked_or_failed", "contract_pass_rate", "median_elapsed_ms",
                  "attempted_model_requests", "complete_usage_runs", "known_input_tokens", "known_output_tokens",
                  "judged_runs", "mean_judged_score", "estimated_total_usd"):
        lines.append(f"| {field.replace('_', ' ')} | " + " | ".join(val(summary["arms"][arm][field]) for arm in arms) + " |")
    if "agentic_routed" in arms:
        lines[0] = "# ContentFlow three-arm benchmark"
        lines += ["", "Routed arm: simulated rank-role selection only; no real provider routing, quality comparison or cost saving."]
    lines += ["", f"Paired judged cases: {summary['paired_judged_cases']}. Mean paired agentic-minus-baseline score: {val(summary['paired_mean_agentic_minus_baseline'])}.",
              "", "Judge scores are heuristic, not retention or factual accuracy. Missing usage is unknown; estimates exclude TTS/render and judge charges."]
    return "\n".join(lines) + "\n"


def run_benchmark(root: Path, dataset: Path, output: Path, *, mode: str, split: str = "dev",
                  limit: int | None = None, model: str = "fixture", judge_model: str | None = None,
                  seed: int = 42, rate: RateCard | None = None, provider_factory=None, judge_factory=None,
                  max_arm_usd: float | None = None, compare_routing: bool = False):
    if mode not in {"live", "simulated"}:
        raise ValueError("Invalid benchmark mode.")
    if limit is not None and not 1 <= limit <= 100:
        raise ValueError("Limit must be 1–100.")
    if mode == "live" and (limit is None or limit > 40):
        raise ValueError("Live runs require explicit --limit (1–40).")
    if mode == "simulated" and judge_model:
        raise ValueError("Do not judge synthetic fixtures as generated model outputs.")
    if compare_routing and (mode != "simulated" or provider_factory is not None or judge_factory is not None):
        raise ValueError("Three-arm routing comparison is strictly fixture-only until live routing is validated.")
    cases = load_cases(dataset, split, limit)
    if max_arm_usd is not None and (mode != "live" or not rate or rate.model != model or judge_model):
        raise ValueError("An arm USD guard requires live fixed-model matching rates and no separately billed judge.")
    policy = None
    if mode == "live" and rate and rate.model == model:
        policy = ExecutionPolicy(rates={model: ModelRate(input_per_million=rate.input_per_million,
                                 output_per_million=rate.output_per_million, price_as_of=rate.price_as_of)},
                                 max_estimated_usd=max_arm_usd)
    config = WorkflowConfig(model=model, web_research=False, execution_policy=policy)
    arm_configs = {"baseline": config, "agentic": config}
    if compare_routing:
        arm_configs["agentic_routed"] = WorkflowConfig(
            model=model, web_research=False,
            execution_policy=ExecutionPolicy(role_models={"rank": "fixture-routed-rank"}))
    rubric = json.loads((root / "config/eval-rubric.v1.json").read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "experiment.json", {"mode": mode, "model": model, "judge_model": judge_model,
               "seed": seed, "split": split, "case_ids": [c.case_id for c in cases], "workflow_config": config.model_dump(),
               "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(), "rubric": rubric,
               "rate_card": rate.model_dump() if rate else None, "web_research": False,
               "comparison_scope": "fixture_routing_wiring_only" if compare_routing else "paired_planning",
               "arm_configs": {arm: value.model_dump() for arm, value in arm_configs.items()}})
    rows, judges, review_mapping = [], [], {}
    for case in cases:
        channel = load_channel(root, case.brief.channel_id) if case.brief.channel_id else None
        brief = resolve_brief(case.brief.model_dump(exclude_none=True), channel)
        order = list(arm_configs)
        random.Random(f"{seed}:{case.case_id}:execution").shuffle(order)
        pairs = {}
        for arm in order:
            pairs[arm] = run_arm(root, output, case, arm, channel, brief, arm_configs[arm], mode, rubric, rate, provider_factory)
        if not compare_routing and all(plan is not None and row["metrics"]["contract_pass"] for row, plan in pairs.values()):
            labels = list(order)
            random.Random(f"{seed}:{case.case_id}:human").shuffle(labels)
            review_dir = output / "human-review" / case.case_id
            review_dir.mkdir(parents=True)
            write_json(review_dir / "brief.json", brief.model_dump())
            for label, arm in zip(("a", "b"), labels):
                write_json(review_dir / f"candidate-{label}.json", pairs[arm][1].model_dump())
            review_mapping[case.case_id] = dict(zip(("a", "b"), labels))
            write_json(output / "human-review-mapping.json", review_mapping)
        if judge_model:
            judged = judge_pair(root, output, case, channel, brief, pairs, rubric, judge_model, seed, judge_factory)
            judges.append({"case_id": case.case_id, **judged})
        for arm, (row, _) in pairs.items():
            write_json(output / case.case_id / arm / "result.json", row)
            rows.append(row)
        # Flush after each case so interrupted experiments retain completed results.
        write_json(output / "results.json", rows)
        write_csv(output / "results.csv", rows)
        summary = summarize(rows, mode, arms=arm_configs)
        if compare_routing:
            summary["comparison_scope"] = "fixture_routing_wiring_only"
            summary["quality_comparison_available"] = False
            summary["human_review_available"] = False
            summary["external_provider_requests"] = 0
        summary["judge_statuses"] = judges
        write_json(output / "summary.json", summary)
        (output / "report.md").write_text(render_report(summary), encoding="utf-8")
    if not compare_routing:
        with (output / "human-ratings.template.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["case_id", "candidate", "reviewer_id", "hook", "clarity", "payoff", "grounding", "brand_fit", "visual_storytelling", "blockers", "rationale"])
            for case_id in review_mapping:
                for label in ("a", "b"):
                    writer.writerow([case_id, label, "", "", "", "", "", "", "", "", ""])
    return summary
