"""Summarize one channel's recorded MCP activity from a local audit file."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median

from pydantic import TypeAdapter

from .registry import ChannelSlug, Effect

MAX_AUDIT_BYTES = 512 * 1024
EXECUTED_STATES = frozenset({"succeeded", "handler_error", "invalid_output"})


def summarize_audit(path: Path, channel_id: str) -> dict:
    """Report only channel-attributed events and their recorded timing."""
    TypeAdapter(ChannelSlug).validate_python(channel_id, strict=True)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular MCP audit file.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_AUDIT_BYTES + 1)
    if len(raw) > MAX_AUDIT_BYTES:
        raise ValueError("MCP audit exceeds the reader limit.")
    if raw and not raw.endswith(b"\n"):
        raise ValueError("MCP audit ends with an incomplete record.")

    pending = {}
    seen = set()
    session = None
    counts = Counter()
    elapsed = []
    for line in raw.split(b"\n")[:-1]:
        row = json.loads(line.decode("utf-8"))
        if not isinstance(row, dict) or row.get("schema_version") != "1.0":
            raise ValueError("Invalid MCP audit record.")
        row_session = row.get("session")
        if not isinstance(row_session, str) or not re.fullmatch(r"[a-f0-9]{32}", row_session):
            raise ValueError("Invalid MCP audit session.")
        if session is not None and row_session != session:
            raise ValueError("MCP audit contains multiple sessions.")
        session = row_session

        if row.get("channel_id") != channel_id:
            continue
        attempt, state, tool, latency = (row.get(key) for key in ("attempt", "state", "tool", "elapsed_ms"))
        if (type(attempt) is not int or not 1 <= attempt <= 256
                or not isinstance(tool, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", tool)
                or row.get("effect") not in (Effect.LOCAL_READ, Effect.NETWORK_READ)
                or attempt in seen):
            raise ValueError("Invalid channel-attributed MCP event.")
        identity = (tool, row["effect"])
        if state == "started":
            if attempt in pending or latency is not None:
                raise ValueError("Invalid MCP start record.")
            pending[attempt] = identity
            continue
        if (not isinstance(state, str) or state not in EXECUTED_STATES
                or type(latency) is not int or latency < 0
                or pending.pop(attempt, None) != identity):
            raise ValueError("Invalid MCP completion record.")
        seen.add(attempt)
        counts[state] += 1
        elapsed.append(latency)

    return {
        "channel_id": channel_id,
        "scope": "channel_attributed_audit_events_only",
        "recorded_started": len(seen) + len(pending),
        "recorded_terminal": len(seen),
        "recorded_without_terminal": len(pending),
        "terminal_state_counts": {state: counts[state] for state in sorted(EXECUTED_STATES)},
        "duration_sample_count": len(elapsed),
        "median_elapsed_ms": median(elapsed) if elapsed else None,
        "max_elapsed_ms": max(elapsed) if elapsed else None,
        "provider_cost_usd": None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", required=True)
    parser.add_argument("--audit", required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(summarize_audit(args.audit, args.channel), indent=2))
    except (OSError, ValueError, RecursionError):
        parser.exit(1, "Could not read the selected MCP audit.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
