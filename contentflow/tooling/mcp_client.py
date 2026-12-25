"""First-party local MCP client and smoke CLI; never launches an arbitrary host.

This client is intentionally limited to ContentFlow's own trusted local
metadata server. It validates discovery against known contracts, matches
request IDs, bounds pipe I/O and calls, and reaps the child on exit/failure.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable

from pydantic import ValidationError

from ..preflight import ROOT
from .adapters import ASSET_INVENTORY, LOCAL_TOOLS, PROVIDER_READINESS, build_registry
from .mcp_server import MAX_FRAME_BYTES, PROTOCOL_VERSION, _decode
from .registry import MAX_INPUT_BYTES, MAX_OUTPUT_BYTES, ToolArguments, encode_json


# Start from an OS/runtime allowlist rather than trying to enumerate every
# possible provider API key, token or unrelated application secret.
_RUNTIME_ENV = frozenset({"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP", "TMPDIR",
                          "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "HOMEDRIVE", "HOMEPATH",
                          "LANG", "LC_ALL", "LC_CTYPE"})


def _child_environment() -> dict[str, str]:
    result = {key: value for key, value in os.environ.items() if key.upper() in _RUNTIME_ENV}
    result.update(PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    return result


class LocalMcpError(RuntimeError):
    """Fixed, redacted client error; never contains child-supplied messages."""


class LocalMcpTimeout(LocalMcpError):
    pass


class LocalMcpProtocolError(LocalMcpError):
    pass


class LocalMcpToolError(LocalMcpError):
    pass


@dataclass(frozen=True)
class ClientConfig:
    channel_id: str
    allowed_tools: frozenset[str] = LOCAL_TOOLS
    timeout_seconds: float = 10.0
    max_calls: int = 8

    def __post_init__(self):
        try:
            ToolArguments.model_validate({"channel_id": self.channel_id})
            allowed = frozenset(self.allowed_tools)
        except (ValidationError, TypeError):
            raise ValueError("Invalid local MCP client configuration.") from None
        object.__setattr__(self, "allowed_tools", allowed)
        if not allowed or not allowed <= LOCAL_TOOLS:
            raise ValueError("Local client only supports known metadata tools.")
        if (type(self.timeout_seconds) not in {int, float} or not math.isfinite(self.timeout_seconds)
                or not 0.05 <= self.timeout_seconds <= 60):
            raise ValueError("Local client timeout must be between 0.05 and 60 seconds.")
        if type(self.max_calls) is not int or not 1 <= self.max_calls <= 64:
            raise ValueError("Local client call limit must be between 1 and 64.")


class LocalMcpClient:
    """Sequential context-managed session to the fixed, local-only server.

    A request timeout includes writing the request and receiving its reply.
    Dedicated short-lived daemon I/O workers also bound blocked pipe writes
    on Windows; the child is then terminated/reaped and the worker joined.
    Public methods are intentionally not a concurrent or general RPC API.
    """

    def __init__(self, config: ClientConfig):
        self.config = config
        self._registry = build_registry(ROOT)
        self._process: subprocess.Popen | None = None
        self._worker: threading.Thread | None = None
        self._closed = False
        self._next_id = 1
        self._calls = 0
        self._discovered: list[dict] | None = None

    def __enter__(self) -> LocalMcpClient:
        if self._closed or self._process is not None:
            raise LocalMcpError("Local MCP session cannot be reused.")
        # No shell, caller-controlled executable, working directory, endpoint,
        # provider flags or arbitrary environment overrides. A small runtime
        # env allowlist drops provider credentials, tokens and injection-prone
        # Python variables. Readiness in this child is not parent readiness.
        command = [sys.executable, "-m", "contentflow.tooling.mcp_server", "--channel", self.config.channel_id,
                   "--max-calls", str(self.config.max_calls), "--max-calls-per-minute", str(self.config.max_calls)]
        for tool in sorted(self.config.allowed_tools):
            command.extend(["--allow-tool", tool])
        try:
            self._process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                             stderr=subprocess.DEVNULL, shell=False, env=_child_environment(),
                                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except (OSError, ValueError):
            self._closed = True
            raise LocalMcpError("Could not launch local MCP server.") from None
        try:
            init = self._request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                                 "clientInfo": {"name": "contentflow-local-client", "version": "0.1.0"}})
            if (init.get("protocolVersion") != PROTOCOL_VERSION or init.get("capabilities") != {"tools": {"listChanged": False}}
                    or not isinstance(init.get("serverInfo"), dict) or init["serverInfo"].get("name") != "contentflow-local"):
                raise LocalMcpProtocolError("Unexpected local MCP initialization result.")
            self._send({"jsonrpc": "2.0", "method": "notifications/initialized"}, time.monotonic() + self.config.timeout_seconds)
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    def _active(self) -> subprocess.Popen:
        if self._closed or self._process is None:
            raise LocalMcpError("Local MCP session is not open.")
        return self._process

    def _io(self, operation: Callable[[], object], deadline: float) -> object:
        # Windows anonymous pipes can block on reads OR writes. A separate
        # bounded worker means main can time out and reap the child in either
        # case without relying on platform-specific select/poll semantics.
        outcomes = queue.Queue(maxsize=1)

        def perform():
            try:
                outcomes.put((True, operation()))
            except BaseException:
                outcomes.put((False, None))

        if self._worker is not None and self._worker.is_alive():
            raise LocalMcpError("Concurrent local MCP I/O is not supported.")
        self._worker = threading.Thread(target=perform, name="contentflow-mcp-io", daemon=True)
        self._worker.start()
        try:
            ok, value = outcomes.get(timeout=max(0.0, deadline - time.monotonic()))
        except queue.Empty:
            raise LocalMcpTimeout("Local MCP request timed out.") from None
        self._worker.join(timeout=0.1)
        if not ok:
            raise LocalMcpError("Local MCP pipe I/O failed.")
        return value

    def _send(self, message: dict, deadline: float) -> None:
        process = self._active()
        payload = encode_json(message) + b"\n"
        if len(payload) > MAX_FRAME_BYTES:
            raise LocalMcpProtocolError("Local MCP request exceeds frame limit.")

        def write():
            if process.stdin.write(payload) != len(payload):
                raise OSError("Short pipe write.")
            process.stdin.flush()

        self._io(write, deadline)

    @staticmethod
    def _validated_reply(raw: bytes, request_id: int) -> dict:
        if not isinstance(raw, bytes) or not raw or len(raw) > MAX_FRAME_BYTES or not raw.endswith(b"\n"):
            raise LocalMcpProtocolError("Unexpected local MCP response frame.")
        try:
            reply = _decode(raw)
        except (ValueError, UnicodeError, RecursionError):
            raise LocalMcpProtocolError("Invalid local MCP response JSON.") from None
        if (not isinstance(reply, dict) or reply.get("jsonrpc") != "2.0"
                or type(reply.get("id")) is not int or reply["id"] != request_id):
            raise LocalMcpProtocolError("Local MCP response ID or envelope mismatch.")
        if set(reply) == {"jsonrpc", "id", "error"}:
            # Child error data is untrusted; do not propagate raw error text.
            raise LocalMcpProtocolError("Local MCP server returned a protocol error.")
        if set(reply) != {"jsonrpc", "id", "result"} or not isinstance(reply["result"], dict):
            raise LocalMcpProtocolError("Unexpected local MCP response envelope.")
        return reply["result"]

    def _request(self, method: str, params: dict) -> dict:
        process = self._active()
        request_id = self._next_id
        self._next_id += 1
        deadline = time.monotonic() + self.config.timeout_seconds
        try:
            self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}, deadline)
            raw = self._io(lambda: process.stdout.readline(MAX_FRAME_BYTES + 1), deadline)
            return self._validated_reply(raw, request_id)
        except BaseException:
            self.close()
            raise

    def discover(self) -> list[dict]:
        self._active()
        if self._discovered is None:
            result = self._request("tools/list", {})
            discovered = result.get("tools")
            expected = {name: self._registry.get(name).describe() for name in self.config.allowed_tools}
            if (set(result) != {"tools"} or not isinstance(discovered, list) or len(discovered) != len(expected)
                    or any(not isinstance(tool, dict) or type(tool.get("name")) is not str for tool in discovered)
                    or {tool["name"] for tool in discovered} != set(expected)
                    or any(tool != expected[tool["name"]] for tool in discovered)):
                self.close()
                raise LocalMcpProtocolError("Discovered local MCP tools differ from trusted contracts.")
            self._discovered = discovered
        # Return fresh copies so downstream code cannot mutate trusted state.
        return json.loads(encode_json(self._discovered))

    def call(self, name: str, arguments: dict) -> dict:
        self._active()
        if self._discovered is None:
            raise LocalMcpError("Discover local MCP tool contracts before calling tools.")
        if type(name) is not str or name not in self.config.allowed_tools or self._calls >= self.config.max_calls:
            raise LocalMcpError("Local MCP call is outside the configured tool allowlist or budget.")
        definition = self._registry.get(name)
        try:
            if not isinstance(arguments, dict) or len(encode_json(arguments)) > MAX_INPUT_BYTES:
                raise ValueError("Invalid arguments.")
            validated = definition.arguments.model_validate(arguments, strict=True)
            if validated.channel_id != self.config.channel_id:
                raise ValueError("Wrong channel.")
        except (ValidationError, ValueError, UnicodeError, TypeError, RecursionError):
            raise LocalMcpError("Local MCP arguments violate the trusted contract or channel scope.") from None
        self._calls += 1
        result = self._request("tools/call", {"name": name, "arguments": validated.model_dump(mode="json")})
        if result.get("isError") is True:
            # A normal tool error need not tear down the initialized session.
            contents = result.get("content")
            if (set(result) != {"content", "isError"} or not isinstance(contents, list) or len(contents) != 1
                    or not isinstance(contents[0], dict) or set(contents[0]) != {"type", "text"}
                    or contents[0].get("type") != "text" or not isinstance(contents[0].get("text"), str)):
                self.close()
                raise LocalMcpProtocolError("Invalid local MCP tool error envelope.")
            raise LocalMcpToolError("Local MCP tool failed; consult the redacted server audit.")
        try:
            if (set(result) != {"content", "structuredContent", "isError"} or result.get("isError") is not False
                    or not isinstance(result.get("structuredContent"), dict) or not isinstance(result.get("content"), list)
                    or len(result["content"]) != 1 or not isinstance(result["content"][0], dict)
                    or set(result["content"][0]) != {"type", "text"}
                    or result["content"][0].get("type") != "text" or not isinstance(result["content"][0].get("text"), str)):
                raise ValueError("Invalid tool result.")
            output = result["structuredContent"]
            encoded = encode_json(output)
            if (len(encoded) > MAX_OUTPUT_BYTES or encode_json(_decode(result["content"][0]["text"].encode("utf-8"))) != encoded
                    or output.get("channel_id") != self.config.channel_id):
                raise ValueError("Invalid structured-result fallback.")
            return definition.output.model_validate(output, strict=True).model_dump(mode="json")
        except (ValidationError, ValueError, UnicodeError, TypeError, RecursionError):
            self.close()
            raise LocalMcpProtocolError("Local MCP tool output violates the trusted contract.") from None

    def close(self) -> None:
        """Close stdin, wait, then terminate/kill if required; always reap."""
        process = self._process
        self._closed = True
        if process is None:
            return
        try:
            # Avoid closing a buffered stream while a stuck pipe worker owns
            # its lock. Killing the child first releases a pending read/write.
            if self._worker is None or not self._worker.is_alive():
                try:
                    process.stdin.close()
                except OSError:
                    pass
            try:
                process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                    process.wait(timeout=1.0)
            if self._worker is not None:
                self._worker.join(timeout=0.5)
                if self._worker.is_alive():
                    raise LocalMcpError("Local MCP pipe cleanup did not complete.")
            for stream in (process.stdin, process.stdout):
                if stream is not None and not stream.closed:
                    try:
                        stream.close()
                    except OSError:
                        pass
            self._process = None
        except (OSError, subprocess.TimeoutExpired):
            raise LocalMcpError("Local MCP subprocess cleanup failed.") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", required=True, help="Explicit local channel scope.")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--max-assets", type=int, default=4)
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.max_assets <= 100:
            raise ValueError("Invalid assets limit.")
        cfg = ClientConfig(channel_id=args.channel, allowed_tools=frozenset({ASSET_INVENTORY, PROVIDER_READINESS}),
                           timeout_seconds=args.timeout, max_calls=2)
        with LocalMcpClient(cfg) as client:
            discovered = client.discover()
            readiness = client.call(PROVIDER_READINESS, {"channel_id": cfg.channel_id})
            catalog = client.call(ASSET_INVENTORY, {"channel_id": cfg.channel_id, "max_assets": args.max_assets})
        report = {"mode": "local_stdio_metadata_smoke", "protocol_version": PROTOCOL_VERSION,
                  "channel_id": cfg.channel_id, "discovered_tools": [tool["name"] for tool in discovered],
                  "readiness_context": "sanitized_child_environment_not_parent_configuration",
                  "readiness": readiness, "catalog": catalog, "tool_calls": 2,
                  "network_enabled": False, "generation_requests": 0, "publication_authorized": False}
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return 0
    except (ValueError, LocalMcpError):
        print("ContentFlow local MCP smoke failed.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
