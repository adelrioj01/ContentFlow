"""Read-only local operator overview for one explicitly selected channel.

This is a channel filter and provenance check for a trusted local operator,
not an authentication boundary or a multi-tenant web service. It never reads
scripts, prompts, media content, voice identifiers, credentials or other
channels' usage reports; does not resume jobs, publish, or call providers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

from .channels import ChannelProfile, load_channel

ROOT = Path(__file__).resolve().parents[1]
JOB_ID = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{8}\Z")
STATUSES = {"running", "awaiting_approved_audio", "planned", "prepared", "completed", "blocked", "failed"}
STAGES = {"planning", "planning_resume", "audio", "visual_binding", "voice", "render", "technical_review", "done"}


def _file(folder: Path, name: str, *, max_bytes: int = 2_000_000) -> Path:
    path = folder / name
    resolved = path.resolve()
    if not resolved.is_relative_to(folder.resolve()) or path.is_symlink() or not path.is_file() or path.stat().st_size > max_bytes:
        raise ValueError("Missing or unsafe local metadata file.")
    return resolved


def _read(folder: Path, name: str, *, max_bytes: int = 2_000_000) -> dict:
    value = json.loads(_file(folder, name, max_bytes=max_bytes).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Metadata must be an object.")
    return value


def _nonnegative(value, *, integer=False):
    if integer:
        return value if type(value) is int and value >= 0 else None
    return value if type(value) in (float, int) and math.isfinite(value) and value >= 0 else None


def _usage(folder: Path) -> dict:
    try:
        record = _read(folder, "usage.json")
        attempts, hits = [_nonnegative(record.get(key), integer=True) for key in ("attempted_requests", "cache_hits")]
        complete = record.get("complete_usage") is True
        cost = _nonnegative(record.get("estimated_cost_usd")) if complete else None
        return {"usage_record_present": True, "complete_usage": complete, "attempted_model_requests": attempts,
                "cache_hits": hits, "llm_estimated_usd": cost}
    except (OSError, ValueError, TypeError):
        return {"usage_record_present": False, "complete_usage": False, "attempted_model_requests": None,
                "cache_hits": None, "llm_estimated_usd": None}


def _snapshot(folder: Path, manifest: dict, selected: str) -> bool:
    try:
        profile = ChannelProfile.model_validate(_read(folder, "channel.json", max_bytes=100_000))
        guide = _file(folder, "channel-guide.md", max_bytes=1_000_000).read_text(encoding="utf-8")
        expected = hashlib.sha256(guide.encode("utf-8")).hexdigest()
        return (profile.channel_id == selected and profile.profile_version == manifest.get("channel_version")
                and expected == manifest.get("channel_guide_sha256"))
    except (OSError, ValueError, TypeError):
        return False


def overview(root: Path, channel_id: str, *, limit: int = 50) -> dict:
    if not 1 <= limit <= 500:
        raise ValueError("Limit must be 1-500.")
    channel = load_channel(root, channel_id)
    repository_jobs = (root / "out/jobs").resolve()
    if not repository_jobs.is_relative_to(root.resolve()) or (root / "out/jobs").is_symlink():
        raise ValueError("Unsafe jobs directory.")
    rows, inconsistent = [], 0
    for folder in sorted(repository_jobs.iterdir(), reverse=True) if repository_jobs.is_dir() else []:
        if not JOB_ID.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir() or not folder.resolve().is_relative_to(repository_jobs):
            continue
        try:
            record = _read(folder, "manifest.json", max_bytes=100_000)
        except (OSError, ValueError, TypeError):
            continue  # no safe channel attribution
        if record.get("channel_id") != channel_id:
            continue
        if (record.get("job_id") != folder.name or record.get("status") not in STATUSES
                or record.get("stage") not in STAGES or not _snapshot(folder, record, channel_id)):
            inconsistent += 1
            continue
        # Presence only, not current decode, freshness, editorial acceptance or
        # permission to release. Never follow a manifest-provided output path.
        video = folder / "video.mp4"
        has_video = (record.get("video") == "video.mp4" and video.is_file() and not video.is_symlink()
                     and video.resolve().is_relative_to(folder.resolve()) and video.stat().st_size > 0)
        technical = None
        try:
            gate = _read(folder, "artifact-review.json", max_bytes=100_000)
            if gate.get("decision") in {"pass", "reject"}:
                technical = gate["decision"]
        except (OSError, ValueError, TypeError):
            pass
        rows.append({"job_id": folder.name, "status": record["status"], "stage": record["stage"],
                     "workflow": record.get("workflow") if record.get("workflow") in {"baseline", "agentic"} else None,
                     "video_present_unverified": has_video, "recorded_technical_gate": technical,
                     "recorded_release_ready": record.get("publication_ready") is True,
                     "guide_matches_current": record["channel_guide_sha256"] == channel.guide_sha256,
                     **_usage(folder)})
    costs = [row["llm_estimated_usd"] for row in rows if row["llm_estimated_usd"] is not None]
    counts = Counter(row["status"] for row in rows)
    return {"scope": "local_channel_job_metadata_only", "channel_id": channel_id,
            "jobs_total": len(rows), "jobs_returned": min(limit, len(rows)), "inconsistent_channel_jobs_excluded": inconsistent,
            "status_counts": {key: counts.get(key, 0) for key in sorted(STATUSES)},
            "jobs_with_video_present_unverified": sum(row["video_present_unverified"] for row in rows),
            "jobs_with_complete_llm_cost_estimate": len(costs),
            "known_subset_llm_estimated_usd": round(sum(costs), 8) if costs else None,
            "all_jobs_llm_estimated_usd": round(sum(costs), 8) if costs and len(costs) == len(rows) else None,
            "jobs": rows[:limit], "current_publication_authorized": False,
            "limitations": ["out/jobs only; excludes benchmark and independently assembled artifacts", "local channel filter, not user authentication",
                            "LLM cost estimates only; missing data is unknown", "recorded gate and presence are not current artifact or release validation"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", required=True)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    try:
        print(json.dumps(overview(ROOT, args.channel, limit=args.limit), indent=2))
        return 0
    except (OSError, ValueError, TypeError):
        print("Could not read the selected channel's local job metadata.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
