"""Aggregate completed blind human rating pairs separately from model judges."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from statistics import mean

from .contracts import Judgment
from .metrics import weighted_judgment


def summarize_human(ratings_path: Path, mapping_path: Path, rubric: dict) -> dict:
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    scores = {}
    seen = set()
    with ratings_path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            case, label, reviewer = row["case_id"], row["candidate"], row["reviewer_id"].strip()
            if not reviewer or not row["hook"].strip():
                continue  # blank template rows have not been assessed
            if case not in mapping or label not in ("a", "b"):
                raise ValueError("Unknown blind case or label.")
            key = (case, label, reviewer)
            if key in seen:
                raise ValueError("Duplicate human rating.")
            seen.add(key)
            criteria = {name: int(row[name]) for name in rubric["weights"]}
            verdict = Judgment.model_validate(criteria | {"blockers": [v.strip() for v in row["blockers"].split(";") if v.strip()],
                                                         "rationale": row["rationale"]})
            scores.setdefault((case, reviewer), {})[mapping[case][label]] = weighted_judgment(verdict, rubric)
    complete = [pair for pair in scores.values() if set(pair) == {"baseline", "agentic"}]
    return {"scope": "human_ratings_only", "complete_reviewer_case_pairs": len(complete),
            "incomplete_reviewer_case_pairs": len(scores) - len(complete),
            "baseline_mean": mean(p["baseline"]["weighted_score"] for p in complete) if complete else None,
            "agentic_mean": mean(p["agentic"]["weighted_score"] for p in complete) if complete else None,
            "mean_paired_delta": mean(p["agentic"]["weighted_score"] - p["baseline"]["weighted_score"] for p in complete) if complete else None,
            "baseline_gate_passes": sum(p["baseline"]["pass"] for p in complete),
            "agentic_gate_passes": sum(p["agentic"]["pass"] for p in complete)}
