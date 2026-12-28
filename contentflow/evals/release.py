"""Combine the actual media review with the declared evidence publication gate."""
from __future__ import annotations

import json
from pathlib import Path

from ..assets import sha256_file
from ..models import VideoPlan
from ..telemetry import TraceRecorder
from .compliance import evaluate_compliance
from .media import inspect_media


def review_release(job: Path, evidence: dict, destinations: list[dict], *, expect_audio: bool = True) -> dict:
    """Reassess exact rendered job bytes. The result never publishes anything."""
    video = job / "video.mp4"
    plan = VideoPlan.model_validate_json((job / "props.json").read_text(encoding="utf-8"))
    digest = sha256_file(video)
    trace = TraceRecorder(job / "trace.jsonl")
    with trace.span("compliance_review"):
        compliance = evaluate_compliance(evidence, digest, destinations)
        technical = inspect_media(video, plan, expect_audio)
        issues = []
        # A reviewer must identify the actual asset paths used in the render plan.
        assets = evidence.get("assets")
        declared = {entry["path"] for entry in assets if isinstance(entry, dict) and isinstance(entry.get("path"), str)} if isinstance(assets, list) else set()
        missing_assets = sorted(set(plan.asset_references()) - declared)
        if missing_assets:
            issues.append({"code": "render_assets_not_reviewed", "paths": missing_assets})
        if technical["status"] in {"technical_rejection", "diagnostics_failed"}:
            issues.append({"code": "technical_review_failed"})
        elif technical["warnings"]:
            acknowledged = evidence.get("diagnostics_review", {})
            warnings = acknowledged.get("warnings") if isinstance(acknowledged, dict) else None
            if not isinstance(warnings, list) or not all(isinstance(item, str) for item in warnings) or set(technical["warnings"]) != set(warnings) or not isinstance(acknowledged.get("rationale"), str) or not acknowledged["rationale"].strip():
                issues.append({"code": "unreviewed_signal_warnings", "warnings": technical["warnings"]})
        if sha256_file(video) != digest:
            issues.append({"code": "artifact_changed_during_review"})
        ready = bool(compliance["publication_ready"] and not issues)
        status = "pass" if ready else ("block" if compliance["status"] == "block" or any(i["code"] in {"technical_review_failed", "artifact_changed_during_review"} for i in issues) else "review_required")
        result = {"scope": "release_evidence_and_technical_review", "artifact_sha256": digest,
                  "status": status, "publication_ready": ready, "publication_authorized": False,
                  "technical": technical, "compliance": compliance, "issues": issues}
    (job / "release-review.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result
