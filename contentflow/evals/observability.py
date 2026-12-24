"""Explicit, metadata-only Langfuse export; local timings remain authoritative."""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..telemetry import read_trace

ALLOWED_STAGES = {"planning", "planning_resume", "visual_binding", "voice", "render", "technical_review", "independent_judge", "compliance_review"}
ALLOWED_ROLES = {"baseline", "ideas", "rank", "script", "script_review", "visual", "visual_review", "web_research", "judge", "frame_judge"}


def job_metadata(job: Path) -> dict:
    usage_path = job / "usage.json"
    usage = json.loads(usage_path.read_text(encoding="utf-8")) if usage_path.is_file() else {}
    stages = []
    for row in read_trace(job / "trace.jsonl"):
        if row.get("stage") in ALLOWED_STAGES:
            stages.append({key: row.get(key) for key in ("stage", "status", "elapsed_ms")})
    calls = [{key: row.get(key) for key in ("role", "status", "elapsed_ms", "input_tokens", "output_tokens", "tool_calls", "model", "estimated_usd", "reserved_usd")}
             for row in usage.get("calls", []) if row.get("role") in ALLOWED_ROLES]
    return {"stages": stages, "calls": calls, "attempted_requests": usage.get("attempted_requests"),
            "complete_usage": usage.get("complete_usage", False), "cache_hits": usage.get("cache_hits", 0),
            "estimated_cost_usd": usage.get("estimated_cost_usd")}


def export_langfuse(job: Path, client=None) -> dict:
    if client is None:
        if not os.getenv("LANGFUSE_PUBLIC_KEY") or not os.getenv("LANGFUSE_SECRET_KEY"):
            raise RuntimeError("Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY for explicit export.")
        from langfuse import get_client
        client = get_client()
    data = job_metadata(job)
    if not data["stages"] and not data["calls"]:
        raise ValueError("No supported trace or usage metadata found.")
    with client.start_as_current_observation(as_type="span", name="contentflow-metadata-export",
                                             metadata={"source": "historical_local_trace",
                                                       "attempted_requests": data["attempted_requests"],
                                                       "complete_usage": data["complete_usage"]}) as root:
        # Export duration is not execution duration. Recorded elapsed_ms is metadata.
        for stage in data["stages"]:
            with client.start_as_current_observation(as_type="span", name=stage["stage"], metadata=stage):
                pass
        for call in data["calls"]:
            usage = {key: call[key] for key in ("input_tokens", "output_tokens") if call[key] is not None}
            with client.start_as_current_observation(as_type="generation", name=call["role"], metadata=call) as observation:
                if usage:
                    observation.update(usage_details=usage)
        trace_id = getattr(root, "trace_id", None)
    client.flush()
    return {"status": "submitted_to_sdk_not_server_verified", "trace_id": trace_id,
            "stage_count": len(data["stages"]), "call_count": len(data["calls"]),
            "contains_content": False}
