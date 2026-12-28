"""Opt-in stdio MCP server for the pinned 2025-11-25 tool subset.

Supports UTF-8 JSON-RPC lines, initialize/initialized, ping, tools/list and
tools/call. No HTTP, remote server discovery, resources/prompts/tasks/sampling,
dynamic registration, arbitrary requests or model-controlled side effects.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import uuid
from pathlib import Path
from typing import BinaryIO

from ..preflight import ROOT
from .adapters import ELEVENLABS_METADATA, LOCAL_TOOLS, _configured_channel, build_registry
from .registry import AuditLog, AuditUnavailable, Dispatcher, ToolPolicy, encode_json


PROTOCOL_VERSION = "2025-11-25"
MAX_FRAME_BYTES = 131_072
MAX_MESSAGES = 512
ERROR_TEXT = {
    "invalid_input": "Arguments do not match the advertised tool input schema.",
    "forbidden_channel": "Channel is outside the configured tool permission scope.",
    "limit_reached": "Session tool invocation or rate limit reached.",
    "handler_error": "Tool execution failed; inspect trusted application state locally.",
    "invalid_output": "Tool output failed its contract or exceeds the size limit.",
}


def _pairs(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def _reject_constant(_value: str):
    raise ValueError("Nonstandard JSON constant.")


def _decode(raw: bytes) -> object:
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_reject_constant)


def _valid_id(value: object) -> bool:
    return ((type(value) is int and -(2**53 - 1) <= value <= 2**53 - 1)
            or (type(value) is str and len(value) <= 128 and _valid_utf8(value)))


def _valid_utf8(value: str) -> bool:
    try:
        value.encode("utf-8")
        return True
    except UnicodeError:
        return False


def _error(code: int, message: str, request_id: str | int | None = None) -> dict:
    response = {"jsonrpc": "2.0", "error": {"code": code, "message": message}}
    if request_id is not None:
        response["id"] = request_id
    return response


def _success(request_id: str | int, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


class McpSession:
    """One connection; initialization and request IDs cannot be replayed."""

    def __init__(self, dispatcher: Dispatcher):
        self.dispatcher = dispatcher
        self._state = "new"
        self._ids: set[str | int] = set()

    def handle(self, message: object) -> dict | None:
        if (not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or type(message.get("method")) is not str
                or set(message) - {"jsonrpc", "method", "params", "id"}):
            request_id = message.get("id") if isinstance(message, dict) else None
            return _error(-32600, "Invalid request.", request_id if _valid_id(request_id) else None)
        method = message["method"]
        params = message.get("params", {})
        if "id" not in message:
            # Never execute tool calls delivered as notifications; only the
            # expected lifecycle notification changes state. All others ignored.
            if (method == "notifications/initialized" and self._state == "initializing" and isinstance(params, dict)
                    and not set(params) - {"_meta"} and isinstance(params.get("_meta", {}), dict)):
                self._state = "ready"
            return None
        request_id = message["id"]
        if not _valid_id(request_id):
            return _error(-32600, "Invalid request ID.")
        if request_id in self._ids:
            return _error(-32600, "Request ID was already used.", request_id)
        if len(self._ids) >= MAX_MESSAGES:
            return _error(-32600, "Session message limit reached.", request_id)
        self._ids.add(request_id)
        if not isinstance(params, dict) or "_meta" in params and not isinstance(params["_meta"], dict):
            return _error(-32602, "Invalid request parameters.", request_id)
        if method == "ping":
            return _success(request_id, {})
        if method == "initialize":
            if self._state != "new":
                return _error(-32600, "Session already initialized.", request_id)
            client = params.get("clientInfo")
            if (not isinstance(params.get("protocolVersion"), str) or not params["protocolVersion"]
                    or not isinstance(params.get("capabilities"), dict) or not isinstance(client, dict)
                    or not all(isinstance(client.get(key), str) and client[key] for key in ("name", "version"))):
                return _error(-32602, "Invalid initialization parameters.", request_id)
            # The pinned MCP spec permits proposing the server-supported
            # revision when the requested version is different. A client that
            # cannot support this revision should disconnect, not negotiate more.
            self._state = "initializing"
            return _success(request_id, {"protocolVersion": PROTOCOL_VERSION,
                                         "capabilities": {"tools": {"listChanged": False}},
                                         "serverInfo": {"name": "contentflow-local", "version": "0.1.0"}})
        if self._state != "ready":
            return _error(-32600, "Complete initialization first.", request_id)
        if method == "tools/list":
            if set(params) - {"_meta"}:
                return _error(-32602, "This static tool list does not use pagination.", request_id)
            return _success(request_id, {"tools": self.dispatcher.discover()})
        if method == "tools/call":
            if (set(params) - {"name", "arguments", "_meta"} or not isinstance(params.get("name"), str)
                    or not isinstance(params.get("arguments", {}), dict)):
                return _error(-32602, "Invalid tool call parameters.", request_id)
            try:
                # The local tools do not print. Suppress accidental Python
                # stdout/stderr from adapters so protocol and secret safety
                # do not depend on third-party logging behavior.
                with open(os.devnull, "w", encoding="utf-8") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                    invocation = self.dispatcher.call(params["name"], params.get("arguments", {}))
            except AuditUnavailable:
                return _error(-32603, "Tool audit unavailable; invocation blocked.", request_id)
            except Exception:
                return _error(-32603, "Internal server error.", request_id)
            if invocation.state == "unavailable":
                # Unknown and unauthorized tools are indistinguishable and do
                # not reveal names outside the scoped tools/list result.
                return _error(-32602, "Unknown or unavailable tool.", request_id)
            if invocation.state != "succeeded":
                return _success(request_id, {"content": [{"type": "text", "text": ERROR_TEXT[invocation.state]}],
                                             "isError": True})
            return _success(request_id, {"content": [{"type": "text", "text": encode_json(invocation.output).decode("utf-8")}],
                                         "structuredContent": invocation.output, "isError": False})
        return _error(-32601, "Method not supported.", request_id)


def serve(session: McpSession, incoming: BinaryIO, outgoing: BinaryIO) -> None:
    """Bound input memory, output volume and session lifetime to finite frames."""
    for _ in range(MAX_MESSAGES):
        raw = incoming.readline(MAX_FRAME_BYTES + 1)
        if not raw:
            break
        oversized = len(raw) > MAX_FRAME_BYTES
        incomplete = not raw.endswith(b"\n")
        if oversized:
            response = _error(-32600, "Frame size limit exceeded; closing session.")
        elif incomplete:
            response = _error(-32600, "Incomplete frame; closing session.")
        else:
            try:
                response = session.handle(_decode(raw))
            except (ValueError, UnicodeError, RecursionError):
                response = _error(-32700, "Malformed JSON.")
        if response is not None:
            payload = encode_json(response)
            if len(payload) > MAX_FRAME_BYTES:
                response = _error(-32603, "Response size limit exceeded.", response.get("id"))
                payload = encode_json(response)
            try:
                outgoing.write(payload + b"\n")
                outgoing.flush()
            except BrokenPipeError:
                break
        if oversized or incomplete:
            break


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", required=True, action="append", help="Explicit channel scope (repeat for authorized channels).")
    parser.add_argument("--allow-tool", action="append", help="Tool-name allowlist (default: local metadata tools only).")
    parser.add_argument("--allow-network-read", action="store_true", help="Also requires explicitly allowlisting a network metadata tool.")
    parser.add_argument("--max-calls", type=int, default=64)
    parser.add_argument("--max-calls-per-minute", type=int, default=30)
    args = parser.parse_args(argv)
    allowed = frozenset(args.allow_tool) if args.allow_tool is not None else LOCAL_TOOLS
    enable_voice = args.allow_network_read and ELEVENLABS_METADATA in allowed
    try:
        policy = ToolPolicy(allowed, frozenset(args.channel), args.allow_network_read, args.max_calls, args.max_calls_per_minute)
        for channel in policy.allowed_channels:
            _configured_channel(ROOT, channel)
        # No .env reads, SDK initialization or network calls at server startup.
        if enable_voice:
            from ..live_check import probe_voice
            registry = build_registry(ROOT, voice_probe=probe_voice)
        else:
            registry = build_registry(ROOT)
        audit_dir = (ROOT / "out" / "tooling").resolve()
        if not audit_dir.is_relative_to(ROOT.resolve()):
            raise ValueError("Invalid audit directory.")
        audit = AuditLog(audit_dir / f"mcp-{uuid.uuid4().hex}.jsonl")
        session = McpSession(Dispatcher(registry, policy, audit))
        serve(session, sys.stdin.buffer, sys.stdout.buffer)
        return 0
    except (ValueError, OSError, AuditUnavailable):
        # Do not echo a CLI path, environment, tool, or raw exception body.
        print("ContentFlow MCP startup or transport failed.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
