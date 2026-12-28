"""Local metadata-only observability. No external tracing unless explicitly exported."""
from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


class TraceRecorder:
    def __init__(self, path: Path):
        self.path = path

    def append(self, event: dict) -> None:
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(event, ensure_ascii=False) + "\n")

    @contextmanager
    def span(self, stage: str):
        span_id = uuid.uuid4().hex
        start = time.monotonic_ns()
        self.append({"span_id": span_id, "stage": stage, "event": "start", "time_ns": time.time_ns()})
        status, error_type = "success", None
        try:
            yield
        except BaseException as exc:
            status, error_type = "failed", type(exc).__name__
            raise
        finally:
            self.append({"span_id": span_id, "stage": stage, "event": "end", "time_ns": time.time_ns(),
                         "elapsed_ms": round((time.monotonic_ns() - start) / 1e6), "status": status,
                         "error_type": error_type})


def usage_summary(rows: list[dict], maximum: int) -> dict:
    def aggregate(group):
        paid = [row for row in group if row["status"] != "cached"]
        complete = bool(group) and all(row["status"] in {"success", "cached"} and row["input_tokens"] is not None
                                       and row["output_tokens"] is not None for row in group)
        known_costs = [row.get("estimated_usd") for row in paid]
        estimates_complete = bool(group) and all(cost is not None for cost in known_costs)
        commitments = [row.get("estimated_usd") if row.get("estimated_usd") is not None else row.get("reserved_usd") for row in paid]
        return {"attempted_requests": len(paid), "cache_hits": len(group)-len(paid),
                "input_tokens": sum(row["input_tokens"] or 0 for row in group),
                "output_tokens": sum(row["output_tokens"] or 0 for row in group),
                "web_tool_calls": sum(row["tool_calls"] or 0 for row in group),
                "complete_usage": complete,
                "estimated_cost_usd": round(sum(known_costs), 8) if estimates_complete else None,
                "reserved_or_estimated_usd": round(sum(commitments), 8) if group and all(x is not None for x in commitments) else None}
    grouped = {}
    for row in rows:
        key = (row["role"], row.get("model"))
        grouped.setdefault(key, []).append(row)
    by_role = [{"role": role, "model": model, **aggregate(group)} for (role, model), group in grouped.items()]
    return {**aggregate(rows), "max_requests": maximum, "by_role_model": by_role, "calls": rows}

def read_trace(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    starts, ends = {}, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
            if event["event"] == "start":
                starts[event["span_id"]] = event
            elif event["event"] == "end":
                ends[event["span_id"]] = event
        except (ValueError, KeyError, TypeError):
            continue  # interrupted write may leave a partial line
    return [ends.get(sid, event | {"status": "incomplete"}) for sid, event in starts.items()]
