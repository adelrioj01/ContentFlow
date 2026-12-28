"""Resume only visual planning from a critic-accepted script, as a separate experiment."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..channels import load_channel
from ..drafts import narration_beats
from ..evals.contracts import RateCard
from ..evals.metrics import estimate_cost
from ..models import Brief, VideoPlan
from ..preflight import ROOT, load_env_files
from .contracts import Script, WorkflowConfig
from .workflow import build_bundle, execute, write_json


def recovery_bundle(root: Path, source: Path) -> dict:
    source = source.resolve()
    if not source.is_relative_to((root / "out/evals").resolve()) or source.name != "agentic":
        raise ValueError("Select an agentic benchmark arm under out/evals.")
    report_path = source / "planning-report.json"
    original = json.loads((source / "workflow.json").read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    config = WorkflowConfig.model_validate(original["config"])
    if config.audio_first:
        raise ValueError("This recovery command accepts legacy benchmark arms only.")
    reviews = report.get("script_reviews", [])
    if report.get("reason") != "visual_review_limit" or not reviews:
        raise ValueError("Source must be a visual-stage rejection.")
    last = reviews[-1]
    if not last.get("passed") or last["score"] < config.pass_threshold or last["blocking_issues"]:
        raise ValueError("Source script did not pass the critic.")
    script = Script.model_validate(report["script"])
    evidence = report.get("evidence", [])
    source_ids = {item["id"] for item in evidence}
    if any(not set(claim.source_ids).issubset(source_ids) or
           (claim.kind == "fact" and not claim.source_ids) for claim in script.claims):
        raise ValueError("Source evidence contract failed.")
    brief = Brief.model_validate(original["brief"])
    channel = load_channel(root, original["channel_id"]) if original.get("channel_id") else None
    bundle = build_bundle(root, brief, channel, config)
    initial = {"status": "running", "script": script.model_dump(),
               "script_attempts": report["script_attempts"], "script_reviews": reviews,
               "selected": report["selected"], "evidence": evidence,
               "visual_attempts": 0, "visual_reviews": [], "visual_history": []}
    valid = [item for item in report.get("visual_history", []) if "plan" in item]
    if valid:
        prior = valid[-1]
        initial["visual"] = VideoPlan.model_validate(prior["plan"]).model_dump(exclude_none=True)
        for review in report.get("visual_reviews", []):
            if review["attempt"] == prior["attempt"]:
                initial["prior_visual_review"] = review
    bundle.update(recovery_initial_state=initial, request_limit=4,
                  source_run=str(source.relative_to(root.resolve())),
                  source_report_sha256=hashlib.sha256(report_path.read_bytes()).hexdigest(),
                  scope="visual_only_recovery_not_paired_benchmark")
    return bundle


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--env-file", type=Path, action="append", default=[])
    p.add_argument("--rate-card", type=Path)
    p.add_argument("--live", action="store_true", help="Explicitly allow up to four paid requests")
    args = p.parse_args()
    try:
        load_env_files(args.env_file)
        bundle = recovery_bundle(ROOT, args.source)
        rate = RateCard.model_validate_json(args.rate_card.read_text(encoding="utf-8")) if args.rate_card else None
        print(json.dumps({"scope": bundle["scope"], "source": bundle["source_run"],
                          "beats": len(narration_beats(bundle["recovery_initial_state"]["script"]["narration"], 16 if bundle["plan_contract"] in {"visual-beats-v2","visual-beats-v3"} else 26)),
                          "max_requests": bundle["request_limit"], "live": args.live}, indent=2))
        if not args.live:
            return 0
        if not os.getenv("OPENAI_API_KEY"):
            raise ValueError("OpenAI key required.")
        job = ROOT / "out/recovery" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8])
        job.mkdir(parents=True)
        write_json(job / "workflow.json", bundle)
        status, error_type = "success", None
        try:
            plan = execute(job, bundle)
            write_json(job / "plan.json", plan.model_dump(exclude_none=True))
        except Exception as exc:
            status, error_type = "blocked_or_failed", type(exc).__name__
        usage_path = job / "usage.json"
        usage = json.loads(usage_path.read_text(encoding="utf-8")) if usage_path.exists() else None
        result = {"scope": bundle["scope"], "status": status, "error_type": error_type,
                  "publication_ready": False, "source_run": bundle["source_run"],
                  "usage": usage, "estimated_cost_usd": estimate_cost(usage, rate, bundle["config"]["model"], "live")}
        write_json(job / "result.json", result)
        print(json.dumps(result, indent=2))
        print(f"Output: {job}")
        return 0 if status == "success" else 1
    except Exception as exc:
        print(f"Visual recovery failed ({type(exc).__name__}).")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
