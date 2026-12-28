"""Comparable plan metrics; missing usage is never interpreted as free."""
from __future__ import annotations

from statistics import mean, median
from typing import Any

from ..models import Brief, VideoPlan
from .contracts import Judgment, RateCard


def plan_metrics(plan: VideoPlan, brief: Brief, rubric: dict) -> dict:
    duration = sum(scene.durationSeconds for scene in plan.scenes)
    words = len(plan.narration.split())
    wpm = words * 60 / duration
    captions = [scene.caption for scene in plan.scenes]
    caption_match = all(captions) and " ".join(" ".join(captions).split()) == " ".join(plan.narration.split())
    branding = (plan.brandName, plan.brandTagline, plan.handle) == (brief.brand_name, brief.brand_tagline, brief.handle)
    asset_refs = bool(plan.asset_references())
    blockers = [name for name, failed in [("caption_contract", not caption_match), ("brand_mismatch", not branding),
                                           ("unverified_asset_path", asset_refs),
                                           ("unmeasured_word_timings", any(s.wordTimings is not None for s in plan.scenes))] if failed]
    warnings = []
    error = abs(duration - brief.target_duration_seconds)
    if error > max(rubric["minimum_duration_tolerance_seconds"], brief.target_duration_seconds * rubric["duration_relative_tolerance"]):
        warnings.append("planned_duration_deviation")
    low, high = rubric["narration_wpm_warning_range"]
    if not low <= wpm <= high:
        warnings.append("estimated_speaking_rate_outside_range")
    rates = [len(s.caption or "") / s.durationSeconds for s in plan.scenes]
    if rates and max(rates) > rubric["caption_chars_per_second_warning"]:
        warnings.append("estimated_caption_density")
    return {"contract_pass": not blockers, "blockers": blockers, "warnings": warnings, "publication_ready": False,
            "planned_seconds": round(duration, 3), "target_seconds": brief.target_duration_seconds,
            "absolute_duration_error_seconds": round(error, 3), "estimated_words_per_minute": round(wpm, 1),
            "scene_count": len(plan.scenes), "maximum_estimated_caption_chars_per_second": round(max(rates), 1),
            "scope": "plan_estimates_not_rendered_media"}


def weighted_judgment(judgment: Judgment, rubric: dict) -> dict:
    weights = rubric["weights"]
    if sum(weights.values()) != 100:
        raise ValueError("Rubric weights must sum to 100.")
    score = sum(getattr(judgment, key) * weight for key, weight in weights.items()) / 100
    return judgment.model_dump() | {"weighted_score": round(score, 2),
                                    "pass": score >= rubric["pass_threshold"] and not judgment.blockers}


def estimate_cost(usage: dict | None, rate: RateCard | None, model: str, mode: str) -> float | None:
    if mode != "live" or not usage or not usage.get("complete_usage"):
        return None
    if usage.get("estimated_cost_usd") is not None:
        return usage["estimated_cost_usd"]
    if not rate or rate.model != model:
        return None
    # Legacy jobs or mocked providers have no selected-model field. Never
    # apply a single rate to a mixed-model run.
    if any(row.get("model") not in {None, model} for row in usage.get("calls", [])):
        return None
    return round((usage["input_tokens"] * rate.input_per_million + usage["output_tokens"] * rate.output_per_million) / 1e6
                 + usage["web_tool_calls"] * rate.web_tool_per_call, 8)


def summarize(rows: list[dict], mode: str, arms=("baseline", "agentic")) -> dict:
    summary = {"mode": mode, "cases": len({row["case_id"] for row in rows}), "arms": {}}
    for arm in arms:
        group = [r for r in rows if r["arm"] == arm]
        accepted = [r for r in group if r["status"] == "success" and r["metrics"]["contract_pass"]]
        judged = [r["judgment"]["weighted_score"] for r in accepted if r.get("judgment")]
        complete = [r for r in group if r.get("usage") and r["usage"].get("complete_usage")]
        costs = [r["estimated_cost_usd"] for r in group if r.get("estimated_cost_usd") is not None]
        summary["arms"][arm] = {
            "runs": len(group), "contract_passes": len(accepted),
            "blocked_or_failed": sum(r["status"] != "success" for r in group),
            "contract_pass_rate": len(accepted) / len(group) if group else None,
            "median_elapsed_ms": median([r["elapsed_ms"] for r in group]) if group else None,
            "attempted_model_requests": sum((r.get("usage") or {}).get("attempted_requests", 0) for r in group),
            "complete_usage_runs": len(complete),
            "known_input_tokens": sum(r["usage"]["input_tokens"] for r in complete) if complete else None,
            "known_output_tokens": sum(r["usage"]["output_tokens"] for r in complete) if complete else None,
            "mean_judged_score": mean(judged) if judged else None, "judged_runs": len(judged),
            "estimated_total_usd": round(sum(costs), 8) if costs and len(costs) == len(group) else None,
        }
    by_case = {}
    for row in rows:
        by_case.setdefault(row["case_id"], {})[row["arm"]] = row
    deltas = []
    for pair in by_case.values():
        a, b = pair.get("baseline"), pair.get("agentic")
        if a and b and a.get("judgment") and b.get("judgment"):
            deltas.append(b["judgment"]["weighted_score"] - a["judgment"]["weighted_score"])
    summary["paired_judged_cases"] = len(deltas)
    summary["paired_mean_agentic_minus_baseline"] = mean(deltas) if deltas else None
    summary["agentic_judged_wins"] = sum(d > 0 for d in deltas) if deltas else None
    summary["baseline_judged_wins"] = sum(d < 0 for d in deltas) if deltas else None
    summary["judged_ties"] = sum(d == 0 for d in deltas) if deltas else None
    return summary
