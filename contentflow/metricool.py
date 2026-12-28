"""Prepare and check a local Wait Why release for the Metricool planner."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .assets import resolve_inside, sha256_file
from .evals.release import review_release


FORMATS = {"youtube": "short", "instagram": "reel", "tiktok": "video"}
VISIBILITIES = {
    "youtube": ("public", "unlisted", "private"),
    "instagram": ("public",),
    "tiktok": ("public", "friends", "private"),
}
OPTIONS = {
    "youtube": {"title", "made_for_kids"},
    "instagram": {"show_in_feed"},
    "tiktok": {"allow_comments", "allow_duet", "allow_stitch"},
}


def _read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path.name}.")
    return data


def _canonical(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _schedule_time(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Set a scheduled time with its timezone for every destination.")
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if time.utcoffset() is None or time.second or time.microsecond:
        raise ValueError("Scheduled times must specify a timezone and use minute precision.")
    return time


def _intent(intent: dict) -> dict:
    brand = intent.get("brand")
    destinations = intent.get("destinations")
    if set(intent) != {"brand", "destinations"} or not isinstance(brand, str) or not brand.strip():
        raise ValueError("Specify the exact Metricool brand and destinations.")
    if not isinstance(destinations, list) or len(destinations) != len(FORMATS):
        raise ValueError("Specify one YouTube Short, one Instagram Reel and one TikTok video.")

    prepared = {}
    for destination in destinations:
        if not isinstance(destination, dict) or set(destination) != {"platform", "account", "visibility", "publish_at", "metadata"}:
            raise ValueError("Each destination needs platform, account, visibility, publish_at and metadata.")
        platform, account = destination["platform"], destination["account"]
        if not isinstance(platform, str) or platform not in FORMATS or platform in prepared:
            raise ValueError("Specify exactly one destination per supported platform.")
        if not isinstance(account, str) or not account.strip() or destination["visibility"] not in VISIBILITIES[platform]:
            raise ValueError(f"Specify the exact {platform} account and a supported visibility.")
        metadata = destination["metadata"]
        required = {"format", "caption", "ai_label"}
        if platform == "youtube":
            required |= OPTIONS[platform]
        if not isinstance(metadata, dict) or not required <= metadata.keys() <= required | OPTIONS[platform]:
            raise ValueError(f"Invalid {platform} metadata fields for automatic scheduling.")
        if metadata["format"] != FORMATS[platform] or not isinstance(metadata["caption"], str) or type(metadata["ai_label"]) is not bool:
            raise ValueError(f"Specify the {platform} format, caption and explicit AI disclosure setting.")
        if platform == "youtube" and (not isinstance(metadata["title"], str) or not metadata["title"].strip() or len(metadata["title"]) > 100):
            raise ValueError("A YouTube Short needs a title of 1–100 characters.")
        if platform == "tiktok" and ("\n" in metadata["caption"] or "\r" in metadata["caption"]):
            raise ValueError("Approve the TikTok caption as one line before scheduling.")
        boolean_options = (OPTIONS[platform] - {"title"}) & metadata.keys()
        if any(type(metadata[key]) is not bool for key in boolean_options):
            raise ValueError(f"Specify boolean values for the {platform} options.")
        if destination["publish_at"] is not None:
            _schedule_time(destination["publish_at"])
        prepared[platform] = destination
    return {"brand": brand, "destinations": [prepared[platform] for platform in FORMATS]}


def prepare(job: Path, intent: dict) -> dict:
    """Freeze local bytes and an exact scheduling proposal without contacting Metricool."""
    intent = _intent(intent)
    if _read_json(resolve_inside(job, "manifest.json")).get("channel_id") != "wait-why":
        raise ValueError("This Metricool workflow is for Wait Why jobs only.")
    video = resolve_inside(job, "video.mp4")
    size = video.stat().st_size
    if not 0 < size <= 500_000_000:
        raise ValueError("Supply the rendered MP4 within Metricool's shared 500 MB limit.")
    props = resolve_inside(job, "props.json")
    package = {"version": 1, "channel": "wait-why", "intent": intent, "video": video.name,
               "video_sha256": sha256_file(video), "video_bytes": size, "props_sha256": sha256_file(props)}
    return {**package, "packet_sha256": hashlib.sha256(_canonical(package)).hexdigest()}


def check_handoff(job: Path, packet: dict, evidence: dict) -> dict:
    """Recheck human evidence and actual media just before a planner handoff."""
    intent = packet.get("intent")
    if not isinstance(intent, dict) or _canonical(prepare(job, intent)) != _canonical(packet):
        raise ValueError("Video, render props or schedule changed. Prepare a new packet and obtain a fresh approval.")
    approval = evidence.get("metricool_approval")
    if not isinstance(approval, dict) or approval.get("packet_sha256") != packet["packet_sha256"]:
        raise ValueError("A user approval covering this exact Metricool packet is required.")
    reference = approval.get("chat_reference")
    if not isinstance(reference, str) or not reference.strip():
        raise ValueError("Record the user's explicit scheduling approval and its chat reference.")
    destinations = intent["destinations"]
    if any(_schedule_time(destination["publish_at"]) <= datetime.now(timezone.utc) for destination in destinations):
        raise ValueError("Every approved publication time must still be in the future.")

    review = review_release(job, evidence, destinations, expect_audio=True)
    if not review["publication_ready"] or review["artifact_sha256"] != packet["video_sha256"]:
        raise ValueError("The final audiovisual and platform release review must pass. See release-review.json.")
    seconds = review["technical"]["technical"]["measurements"]["duration_seconds"]
    if not 3 <= seconds < 179:
        raise ValueError("The same video must meet the short-form duration limits for all three platforms.")
    if _canonical(prepare(job, intent)) != _canonical(packet):
        raise ValueError("The approved package changed during review.")
    return {"status": "ready_for_metricool_planner", "video": str(resolve_inside(job, "video.mp4")),
            "packet_sha256": packet["packet_sha256"], "video_sha256": packet["video_sha256"],
            "intent": intent, "scheduled": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    draft = commands.add_parser("prepare", help="Freeze a local proposal for human approval")
    draft.add_argument("--job", type=Path, required=True)
    draft.add_argument("--intent", type=Path, required=True)
    draft.add_argument("--output", type=Path, required=True)
    handoff = commands.add_parser("check-handoff", help="Check the approved package before opening the planner")
    handoff.add_argument("--job", type=Path, required=True)
    handoff.add_argument("--packet", type=Path, required=True)
    handoff.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            result = prepare(args.job, _read_json(args.intent))
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
            result = {"status": "pending_human_approval", "packet": str(args.output),
                      "packet_sha256": result["packet_sha256"], "scheduled": False}
        else:
            result = check_handoff(args.job, _read_json(args.packet), _read_json(args.evidence))
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError) as exc:
        print(f"Metricool: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
