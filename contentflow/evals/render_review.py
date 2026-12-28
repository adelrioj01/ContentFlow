"""Prepare private blinded editorial reviews of already rendered silent pairs.

No model calls, rendering, publication, or automatic editor scores. Only the
reviewer subdirectory should be shared with a reviewer; the coordinator keeps
the mapping and original outcomes separate. Anonymity is not guaranteed by
filename masking (content and embedded metadata may identify a source).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import secrets
import shutil
from pathlib import Path
from statistics import mean
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from ..assets import resolve_inside, sha256_file
from ..models import Contract, NonEmpty

ROOT = Path(__file__).resolve().parents[2]
ARMS = ("baseline", "agentic")
LABELS = ("a", "b")
TRIPLE_ARMS = (*ARMS, "agentic_routed")
TRIPLE_LABELS = (*LABELS, "c")
CRITERIA = ("hook", "visual_storytelling", "composition", "caption_readability", "continuity", "payoff")
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Reviewer = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]


class Observation(Contract):
    criterion: Literal["hook", "visual_storytelling", "composition", "caption_readability", "continuity", "payoff"]
    timestamp_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    observation: NonEmpty


class Rating(Contract):
    review_id: NonEmpty
    candidate: Literal["a", "b", "c"]
    video_sha256: Digest
    reviewer_id: Reviewer
    watched_full_cut_at_normal_speed: Literal[True]
    independent_of_generation: Literal[True]
    scores: dict[str, Annotated[int, Field(ge=0, le=100, strict=True)]]
    observations: list[Observation]
    blockers: list[NonEmpty]

    @field_validator("watched_full_cut_at_normal_speed", "independent_of_generation", mode="before")
    @classmethod
    def exact_attestation(cls, value):
        if value is not True:
            raise ValueError("An explicit true boolean attestation is required.")
        return value


def _read(path: Path, boundary: Path):
    location = _inside(path, boundary)
    if path.is_symlink() or location.stat().st_size > 4_000_000:
        raise ValueError("Unsafe or oversized review metadata.")
    return json.loads(location.read_text(encoding="utf-8"))


def _write(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _inside(path: Path, boundary: Path) -> Path:
    result = path.resolve()
    if not result.is_relative_to(boundary.resolve()) or result == boundary.resolve():
        raise ValueError("Path is outside the expected local experiment directory.")
    return result


def _checked_rubric(rubric: dict) -> dict:
    weights = rubric.get("weights", {})
    if (rubric.get("scope") != "silent_render_editorial_review" or set(weights) != set(CRITERIA)
            or any(type(v) is not int or v <= 0 for v in weights.values()) or sum(weights.values()) != 100
            or type(rubric.get("pass_threshold")) is not int or not 0 <= rubric["pass_threshold"] <= 100
            or set(rubric.get("criteria", {})) != set(CRITERIA)):
        raise ValueError("Invalid render review rubric.")
    return rubric


def _comparison(arm_names):
    """Only allow the established pair or the exact routed comparison."""
    names = set(arm_names)
    if names == set(ARMS):
        return ARMS, LABELS
    if names == set(TRIPLE_ARMS):
        return TRIPLE_ARMS, TRIPLE_LABELS
    raise ValueError("A complete pair or three-arm comparison is required.")


def prepare_review(root: Path, render_run: Path, output: Path, *, include_rejected: bool = False) -> dict:
    """Produce byte-identical cuts and a separate, provenance-bound mapping."""
    for boundary in (root / "out/render-evals", root / "out/render-reviews", root / "out/evals", root / "config"):
        _inside(boundary, root)
    render_run = _inside(render_run, root / "out/render-evals")
    output = _inside(output, root / "out/render-reviews")
    summary = _read(render_run / "summary.json", render_run)
    if summary.get("mode") != "real_local_silent_preview" or summary.get("publication_authorized") is not False:
        raise ValueError("Select a private real silent render run.")
    arms = summary.get("arms", {})
    arm_names, candidate_labels = _comparison(arms)
    inventory = arms[arm_names[0]].get("inventory_sha256", "")
    if (not isinstance(inventory, str) or not re.fullmatch(r"[0-9a-f]{64}", inventory)
            or any(inventory != arms[arm].get("inventory_sha256") for arm in arm_names)):
        raise ValueError("Comparison used different asset catalog versions.")
    source_case = resolve_inside(root, summary["source_case"].replace("\\", "/"))
    _inside(source_case, root / "out/evals")
    briefs = [_read(source_case / arm / ("baseline-workflow.json" if arm == "baseline" else "workflow.json"),
                    source_case)["brief"] for arm in arm_names]
    if any(brief != briefs[0] for brief in briefs):
        raise ValueError("All candidates must originate from the same brief.")
    verified = {}
    for arm in arm_names:
        entry = arms[arm]
        if entry.get("source_status") not in {"success", "blocked"}:
            raise ValueError("Unexpected source creative status.")
        original_result = _read(source_case / arm / "result.json", source_case)
        if arm_names == TRIPLE_ARMS and (original_result.get("mode") != "live" or original_result.get("arm") != arm):
            raise ValueError("Three-arm editorial review requires live source records, not fixture outputs.")
        if original_result.get("status") != entry["source_status"]:
            raise ValueError("Original creative status does not match the render record.")
        if entry["source_status"] != "success" and not include_rejected:
            raise ValueError("Rejected creative candidates require explicit review opt-in.")
        technical = entry.get("technical", {})
        measures = technical.get("measurements", {})
        duration = measures.get("duration_seconds")
        if (entry.get("status") != "technical_pass" or technical.get("decision") != "pass"
                or technical.get("blocking_issues") != [] or measures.get("has_audio") is not False
                or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0
                or (measures.get("width"), measures.get("height"), measures.get("fps")) != (1080, 1920, 30)):
            raise ValueError("All cuts must be technically passed silent vertical renders.")
        link = render_run / arm / "video.mp4"
        video = _inside(link, render_run)
        if link.is_symlink() or not video.is_file() or entry.get("video_bytes") != video.stat().st_size or entry.get("video_sha256") != sha256_file(video):
            raise ValueError("Rendered video missing or changed since its technical gate.")
        source = resolve_inside(root, entry["source_file"].replace("\\", "/"))
        _inside(source, source_case / arm)
        if entry.get("source_sha256") != sha256_file(source):
            raise ValueError("Original candidate provenance changed.")
        verified[arm] = {"video": video, "sha256": entry["video_sha256"], "duration_seconds": duration,
                         "source_status": entry["source_status"], "source_sha256": entry["source_sha256"]}
    rubric_path = root / "config/render-review-rubric.v1.json"
    rubric = _checked_rubric(_read(rubric_path, root / "config"))
    labels = list(arm_names)
    for i in range(len(labels) - 1, 0, -1):
        j = i - secrets.randbelow(i + 1)
        labels[i], labels[j] = labels[j], labels[i]
    review_id = "review-" + secrets.token_hex(8)
    output.mkdir(parents=True, exist_ok=False)
    reviewer_dir, private_dir = output / "reviewer", output / "coordinator-only"
    reviewer_dir.mkdir(); private_dir.mkdir()
    mapping = {"review_id": review_id, "source_run": str(render_run.relative_to(root)),
               "summary_sha256": sha256_file(render_run / "summary.json"), "labels": {}}
    manifest = {"review_id": review_id, "scope": "silent_render_editorial_review", "candidates": {},
                "rubric": rubric, "publication_authorized": False,
                "brief": {key: briefs[0][key] for key in ("topic", "objective", "audience", "language", "target_duration_seconds")}}
    for label, arm in zip(candidate_labels, labels):
        info = verified[arm]
        filename = f"cut-{label}.mp4"
        dest = reviewer_dir / filename
        shutil.copyfile(info["video"], dest)
        if sha256_file(dest) != info["sha256"]:
            raise RuntimeError("Copy verification failed.")
        manifest["candidates"][label] = {"filename": filename, "sha256": info["sha256"], "duration_seconds": info["duration_seconds"]}
        mapping["labels"][label] = {"arm": arm, "source_status": info["source_status"], "source_sha256": info["source_sha256"], "video_sha256": info["sha256"]}
    _write(reviewer_dir / "manifest.json", manifest)
    mapping["manifest_sha256"] = sha256_file(reviewer_dir / "manifest.json")
    _write(private_dir / "mapping.json", mapping)
    template = [{"review_id": review_id, "candidate": label, "video_sha256": manifest["candidates"][label]["sha256"],
                 "reviewer_id": "", "watched_full_cut_at_normal_speed": False, "independent_of_generation": False,
                 "scores": {key: None for key in CRITERIA}, "observations": [], "blockers": []} for label in candidate_labels]
    _write(reviewer_dir / "ratings.template.json", template)
    (reviewer_dir / "README.md").write_text(
        "# Blind silent-cut review\n\nWatch all cuts in full at normal speed (without audio). Do not look up the generation method. "
        "Read the shared brief and rubric in manifest.json. Copy ratings.template.json to ratings.json and complete every entry; "
        "use a pseudonymous reviewer ID, 0-100 integer scores, and at least one timestamped observation per criterion. "
        "Declare blockers explicitly. Do not select candidates on the basis of inferred authorship. Attest to independence only if true. "
        "This is a private editorial review, not permission to publish. Do not share source mapping with the reviewer.\n", encoding="utf-8")
    return {"review_id": review_id, "reviewer_directory": str(reviewer_dir.relative_to(root)),
            "scope": manifest["scope"], "ratings_completed": 0, "publication_authorized": False}


def summarize_review(output: Path, ratings_path: Path) -> dict:
    reviewer = _inside(output / "reviewer", output)
    manifest = _read(reviewer / "manifest.json", reviewer)
    mapping = _read(output / "coordinator-only/mapping.json", output)
    arm_names, candidate_labels = _comparison(v.get("arm") for v in mapping.get("labels", {}).values())
    if (mapping.get("manifest_sha256") != sha256_file(reviewer / "manifest.json")
            or manifest.get("review_id") != mapping.get("review_id")
            or set(mapping.get("labels", {})) != set(candidate_labels)
            or len(mapping["labels"]) != len(arm_names)
            or set(manifest.get("candidates", {})) != set(candidate_labels)
            or any(v.get("source_status") not in {"success", "blocked"} for v in mapping["labels"].values())):
        raise ValueError("Review mapping or manifest is invalid.")
    rubric = _checked_rubric(manifest["rubric"])
    for label in candidate_labels:
        info = manifest["candidates"][label]
        expected = mapping["labels"][label]["video_sha256"]
        clip = reviewer / f"cut-{label}.mp4"
        if clip.is_symlink() or info["sha256"] != expected or sha256_file(_inside(clip, reviewer)) != expected:
            raise ValueError("Review clip digest mismatch.")
    raw = _read(ratings_path, reviewer)
    if not isinstance(raw, list):
        raise ValueError("Ratings must be a JSON list.")
    pairs: dict = {}
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("A rating must be an object.")
        # A completely untouched template entry is not a real rating.
        if (not item.get("reviewer_id", "").strip() and all(v is None for v in item.get("scores", {}).values())
                and not item.get("observations") and not item.get("blockers")
                and item.get("watched_full_cut_at_normal_speed") is False and item.get("independent_of_generation") is False):
            continue
        rating = Rating.model_validate(item)
        if rating.candidate not in candidate_labels:
            raise ValueError("Rating refers to an unknown candidate.")
        info = manifest["candidates"][rating.candidate]
        if rating.review_id != manifest["review_id"] or rating.video_sha256 != info["sha256"]:
            raise ValueError("Rating refers to a different cut or review.")
        if set(rating.scores) != set(CRITERIA) or {o.criterion for o in rating.observations} != set(CRITERIA):
            raise ValueError("Every criterion requires a score and timestamped observation.")
        if any(o.timestamp_seconds >= info["duration_seconds"] for o in rating.observations):
            raise ValueError("Observation timestamp lies outside the clip.")
        arm = mapping["labels"][rating.candidate]["arm"]
        pair = pairs.setdefault(rating.reviewer_id, {})
        if arm in pair:
            raise ValueError("Duplicate rating for a reviewer and candidate.")
        score = sum(rating.scores[k] * rubric["weights"][k] for k in CRITERIA) / 100
        pair[arm] = {"score": score, "pass": score >= rubric["pass_threshold"] and not rating.blockers,
                     "criteria": rating.scores}
    complete = [p for p in pairs.values() if set(p) == set(arm_names)]
    triple = arm_names == TRIPLE_ARMS
    result = {"scope": "silent_render_human_ratings_only", "review_id": manifest["review_id"],
              ("complete_reviewer_triples" if triple else "complete_reviewer_pairs"): len(complete),
              ("incomplete_reviewer_triples" if triple else "incomplete_reviewer_pairs"): len(pairs) - len(complete),
              "source_creative_statuses": {v["arm"]: v["source_status"] for v in mapping["labels"].values()},
              "mean_paired_delta_agentic_minus_baseline": round(mean(p["agentic"]["score"] - p["baseline"]["score"] for p in complete), 3) if complete else None,
              "arms": {}, "publication_authorized": False, "production_quality_proven": False,
              "limitations": ["reviewer independence is self-attested", "trusted local coordinator mapping is not signed", "one matched case", "no audio or observed retention", "source creative gate unchanged"]}
    if triple:
        result["mean_paired_delta_routed_minus_baseline"] = round(mean(p["agentic_routed"]["score"] - p["baseline"]["score"] for p in complete), 3) if complete else None
        result["mean_paired_delta_routed_minus_agentic"] = round(mean(p["agentic_routed"]["score"] - p["agentic"]["score"] for p in complete), 3) if complete else None
    for arm in arm_names:
        result["arms"][arm] = {"mean_score": round(mean(p[arm]["score"] for p in complete), 3) if complete else None,
                               "editorial_passes": sum(p[arm]["pass"] for p in complete),
                               "mean_by_criterion": {k: round(mean(p[arm]["criteria"][k] for p in complete), 3) if complete else None for k in CRITERIA}}
    return result


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--render-run", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--include-rejected", action="store_true")
    summarize = sub.add_parser("summarize")
    summarize.add_argument("--review", type=Path, required=True)
    summarize.add_argument("--ratings", type=Path, required=True)
    args = p.parse_args()
    if args.command == "prepare":
        result = prepare_review(ROOT, args.render_run, args.output, include_rejected=args.include_rejected)
    else:
        _inside(ROOT / "out/render-reviews", ROOT)
        result = summarize_review(_inside(args.review, ROOT / "out/render-reviews"), args.ratings)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
