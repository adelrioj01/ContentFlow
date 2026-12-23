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
    return {"attempted_requests": len(rows), "max_requests": maximum,
            "input_tokens": sum(row["input_tokens"] or 0 for row in rows),
            "output_tokens": sum(row["output_tokens"] or 0 for row in rows),
            "web_tool_calls": sum(row["tool_calls"] or 0 for row in rows),
            "complete_usage": bool(rows) and all(row["status"] == "success" and row["input_tokens"] is not None
                                                 and row["output_tokens"] is not None for row in rows),
            "calls": rows}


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
