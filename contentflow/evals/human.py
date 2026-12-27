"""Aggregate completed blind human rating pairs separately from model judges."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from .contracts import Judgment
from .metrics import weighted_judgment


def summarize_human(ratings_path: Path, mapping_path: Path, rubric: dict) -> dict:
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    arms = {"baseline", "agentic"}
    if not isinstance(mapping, dict) or any(
        labels not in ({"a": "baseline", "b": "agentic"}, {"a": "agentic", "b": "baseline"})
        for labels in mapping.values()
    ):
        raise ValueError("Each blind case must map a and b to distinct baseline and agentic arms.")
    scores = {}
    seen = set()
    rating_fields = ("reviewer_id", *rubric["weights"], "blockers", "rationale")
    required = {"case_id", "candidate", *rating_fields}
    with ratings_path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if (reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames)
                or not required.issubset(reader.fieldnames)):
            raise ValueError("Invalid human ratings CSV header.")
        for line, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Malformed human rating row {line}.")
            case, label, reviewer = row["case_id"], row["candidate"], row["reviewer_id"].strip()
            if case not in mapping or label not in mapping[case]:
                raise ValueError("Unknown blind case or label.")
            if all(not row[field].strip() for field in rating_fields):
                continue
            if not reviewer or not row["rationale"].strip() or any(not row[name].strip() for name in rubric["weights"]):
                raise ValueError(f"Incomplete human rating row {line}.")
            key = (case, label, reviewer)
            if key in seen:
                raise ValueError("Duplicate human rating.")
            seen.add(key)
            criteria = {name: int(row[name]) for name in rubric["weights"]}
            verdict = Judgment.model_validate(criteria | {"blockers": [v.strip() for v in row["blockers"].split(";") if v.strip()],
                                                         "rationale": row["rationale"]})
            scores.setdefault((case, reviewer), {})[mapping[case][label]] = weighted_judgment(verdict, rubric)
    by_case = defaultdict(list)
    for (case, _), pair in scores.items():
        if set(pair) == arms:
            by_case[case].append(pair)
    complete = [pair for pairs in by_case.values() for pair in pairs]
    case_results = []
    for case in sorted(mapping):
        pairs = by_case[case]
        case_results.append({
            "case_id": case,
            "complete_reviewer_pairs": len(pairs),
            "mean_paired_delta": mean(
                pair["agentic"]["weighted_score"] - pair["baseline"]["weighted_score"] for pair in pairs
            ) if pairs else None,
        })
    case_deltas = [row["mean_paired_delta"] for row in case_results if row["mean_paired_delta"] is not None]
    return {"scope": "human_ratings_only", "complete_reviewer_case_pairs": len(complete),
            "incomplete_reviewer_case_pairs": len(scores) - len(complete),
            "eligible_cases": len(mapping),
            "cases_with_complete_pair": len(case_deltas),
            "case_coverage": len(case_deltas) / len(mapping) if mapping else None,
            "case_weighted_mean_paired_delta": mean(case_deltas) if case_deltas else None,
            "case_results": case_results,
            "baseline_mean": mean(p["baseline"]["weighted_score"] for p in complete) if complete else None,
            "agentic_mean": mean(p["agentic"]["weighted_score"] for p in complete) if complete else None,
            "mean_paired_delta": mean(p["agentic"]["weighted_score"] - p["baseline"]["weighted_score"] for p in complete) if complete else None,
            "baseline_gate_passes": sum(p["baseline"]["pass"] for p in complete),
            "agentic_gate_passes": sum(p["agentic"]["pass"] for p in complete)}
