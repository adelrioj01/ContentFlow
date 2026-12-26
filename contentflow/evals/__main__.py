"""Evaluate creative workflows and inspect local artifacts."""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .contracts import RateCard
from .media import inspect_media
from .observability import export_langfuse, job_metadata
from .runner import load_cases, run_benchmark
from ..models import VideoPlan

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, action="append", default=[], help="Explicit literal local configuration file (repeatable; before subcommand)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run a paired plan benchmark")
    run.add_argument("--dataset", type=Path, default=ROOT / "evals/datasets/briefs.v1.jsonl")
    run.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    run.add_argument("--limit", type=int)
    run.add_argument("--live", action="store_true", help="Explicitly allow paid LLM requests")
    run.add_argument("--dry-run", action="store_true", help="Validate dataset and print request ceiling, no API calls")
    run.add_argument("--compare-routing", action="store_true", help="Three-arm fixture-only comparison; cannot be combined with --live")
    run.add_argument("--model")
    run.add_argument("--judge-model", help="Optional paid blind paired judge; live only")
    run.add_argument("--rate-card", type=Path, help="Optional user-supplied USD rates")
    run.add_argument("--max-arm-usd", type=float, help="Estimated USD guard per arm; live matching rate card, no judge")
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--output", type=Path)
    media = sub.add_parser("inspect-media", help="Inspect actual MP4 and flag signal anomalies")
    media.add_argument("--video", type=Path, required=True)
    media.add_argument("--plan", type=Path, required=True)
    media.add_argument("--no-audio-expected", action="store_true")
    media.add_argument("--output", type=Path)
    media.add_argument("--vision-model", help="Explicitly opt in to paid sampled-frame evaluation")
    media.add_argument("--frame-count", type=int, default=5)
    release = sub.add_parser("review-release", help="Review exact rendered job and declared platform compliance evidence; never publishes")
    release.add_argument("--job", type=Path, required=True)
    release.add_argument("--evidence", type=Path, required=True)
    release.add_argument("--destinations", type=Path, required=True, help="Exact approved destination settings as a JSON list")
    release.add_argument("--no-audio-expected", action="store_true")
    human = sub.add_parser("human-summary", help="Aggregate completed blind human ratings")
    human.add_argument("--ratings", type=Path, required=True)
    human.add_argument("--mapping", type=Path, required=True)
    human.add_argument("--rubric", type=Path, default=ROOT / "config/eval-rubric.v1.json")
    traces = sub.add_parser("trace", help="Show local stage and model-call metadata")
    traces.add_argument("--job", type=Path, required=True)
    export = sub.add_parser("export-langfuse", help="Explicitly send metadata only via optional Langfuse SDK")
    export.add_argument("--job", type=Path, required=True)
    args = parser.parse_args()
    try:
        from ..preflight import load_env_files
        load_env_files(args.env_file)
        if args.command == "run":
            if args.limit is not None and not 1 <= args.limit <= 100:
                parser.error("--limit must be 1–100")
            if args.live and (args.limit is None or args.limit > 40):
                parser.error("--live requires explicit --limit (1–40)")
            if args.max_arm_usd is not None and (not args.live or not args.rate_card or args.judge_model or not 0 < args.max_arm_usd < float("inf")):
                parser.error("--max-arm-usd requires a positive finite amount, --live, --rate-card and no judge")
            if args.judge_model and not args.live:
                parser.error("--judge-model requires --live")
            if args.compare_routing and args.live:
                parser.error("--compare-routing is fixture-only; real routing validation is not enabled")
            cases = load_cases(args.dataset, args.split, args.limit)
            if args.dry_run:
                print(json.dumps({"cases": len(cases), "paired_runs": 2*len(cases) if not args.compare_routing else None,
                                  "runs": (3 if args.compare_routing else 2)*len(cases),
                                  "maximum_model_requests": len(cases)*(2+13+(13 if args.compare_routing else 0)+(2 if args.judge_model else 0)),
                                  "mode": "live" if args.live else "simulated", "max_arm_usd": args.max_arm_usd, "executed": False}, indent=2))
                return 0
            model = args.model or os.getenv("CONTENTFLOW_MODEL")
            if args.live and (not model or not os.getenv("OPENAI_API_KEY")):
                parser.error("--live requires OPENAI_API_KEY and --model or CONTENTFLOW_MODEL")
            output = args.output or ROOT / "out/evals" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8])
            rate = RateCard.model_validate_json(args.rate_card.read_text(encoding="utf-8")) if args.rate_card else None
            summary = run_benchmark(ROOT, args.dataset, output, mode="live" if args.live else "simulated",
                                    split=args.split, limit=args.limit, model=model if args.live else "fixture",
                                    judge_model=args.judge_model, rate=rate, seed=args.seed, max_arm_usd=args.max_arm_usd,
                                    compare_routing=args.compare_routing)
            print(json.dumps(summary, indent=2))
            print(f"Report: {output / 'report.md'}")
        elif args.command == "inspect-media":
            plan = VideoPlan.model_validate_json(args.plan.read_text(encoding="utf-8"))
            report = inspect_media(args.video, plan, not args.no_audio_expected)
            if args.vision_model and report["technical"]["decision"] == "pass":
                from .vision import review_frames
                job = ROOT / "out" / "evals" / ("frames-" + uuid.uuid4().hex)
                report["frame_review"] = review_frames(args.video, plan,
                    report["technical"]["measurements"]["duration_seconds"], args.vision_model, job,
                    count=args.frame_count)
            result = json.dumps(report, indent=2)
            if args.output:
                args.output.write_text(result + "\n", encoding="utf-8")
            print(result)
            return 1 if report["status"] in {"technical_rejection", "diagnostics_failed"} else 0
        elif args.command == "review-release":
            from .release import review_release
            evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
            destinations = json.loads(args.destinations.read_text(encoding="utf-8"))
            if not isinstance(evidence, dict) or not isinstance(destinations, list):
                raise ValueError("Evidence must be an object and destinations must be a list")
            result = review_release(args.job, evidence, destinations, expect_audio=not args.no_audio_expected)
            print(json.dumps(result, indent=2))
            return 0 if result["publication_ready"] else 1
        elif args.command == "human-summary":
            from .human import summarize_human
            print(json.dumps(summarize_human(args.ratings, args.mapping, json.loads(args.rubric.read_text(encoding="utf-8"))), indent=2))
        elif args.command == "trace":
            print(json.dumps(job_metadata(args.job), indent=2))
        else:
            print(json.dumps(export_langfuse(args.job), indent=2))
        return 0
    except Exception as exc:
        print(f"Evaluation failed ({type(exc).__name__}). Check configuration and job reports.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
