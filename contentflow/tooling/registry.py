"""Trusted tool registration, policy enforcement, typed I/O and metadata-only audit.

The dispatcher is the same security boundary whether called directly or over MCP.
Only local reads and explicitly enabled metadata network reads may run in v1.
No model-supplied shell commands, paths, credentials, permissions or code execute.
"""
from __future__ import annotations

import json
import os
import re
import stat
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Callable, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError


MAX_INPUT_BYTES = 16_384
MAX_OUTPUT_BYTES = 32_768
ChannelSlug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]
ToolState = Literal["succeeded", "unavailable", "invalid_input", "forbidden_channel", "limit_reached", "handler_error", "invalid_output"]


def encode_json(value: object) -> bytes:
    """Strict UTF-8 JSON, shared by validation, audit and the transport."""
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


class ToolArguments(BaseModel):
    """Every v1 tool has a channel scope; callers cannot set the policy."""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    channel_id: ChannelSlug


class ToolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Effect(str, Enum):
    LOCAL_READ = "local_read"
    NETWORK_READ = "network_read"
    GENERATION = "generation"
    WRITE = "write"
    PUBLISH = "publish"


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    effect: Effect
    arguments: type[ToolArguments]
    output: type[ToolOutput]
    handler: Callable[[ToolArguments], dict | ToolOutput]

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", self.name):
            raise ValueError("Invalid tool name.")
        if not self.description.strip() or len(self.description) > 1024:
            raise ValueError("Invalid tool description.")
        if not isinstance(self.effect, Effect) or not issubclass(self.arguments, ToolArguments) or not issubclass(self.output, ToolOutput):
            raise ValueError("Expected a declared effect and typed tool contracts.")
        for model in (self.arguments, self.output):
            if model.model_config.get("extra") != "forbid" or not model.model_config.get("strict"):
                raise ValueError("Tool contracts must be strict and reject additional fields.")
            if model.model_json_schema().get("type") != "object":
                raise ValueError("Tool contracts must have an object JSON Schema.")
        if "channel_id" not in self.arguments.model_fields or not self.arguments.model_fields["channel_id"].is_required():
            raise ValueError("Tool input must have a required channel scope.")

    def describe(self) -> dict:
        return {"name": self.name, "description": self.description,
                "inputSchema": self.arguments.model_json_schema(), "outputSchema": self.output.model_json_schema(),
                "annotations": {"readOnlyHint": self.effect in {Effect.LOCAL_READ, Effect.NETWORK_READ},
                                "openWorldHint": self.effect != Effect.LOCAL_READ}}


class ToolRegistry:
    """Immutable registry mapping populated from trusted application code."""

    def __init__(self, definitions: list[ToolDefinition] | tuple[ToolDefinition, ...]):
        registered: dict[str, ToolDefinition] = {}
        for definition in definitions:
            if definition.name in registered:
                raise ValueError("Duplicate tool registration.")
            registered[definition.name] = definition
        self._definitions = MappingProxyType(registered)

    @property
    def names(self) -> frozenset[str]:
        return frozenset(self._definitions)

    def get(self, name: str) -> ToolDefinition | None:
        return self._definitions.get(name)


@dataclass(frozen=True)
class ToolPolicy:
    """Operator-supplied per-session authority, never inferred from an argument."""
    allowed_tools: frozenset[str] = frozenset()
    allowed_channels: frozenset[str] = frozenset()
    allow_network_read: bool = False
    max_calls: int = 64
    max_calls_per_minute: int = 30

    def __post_init__(self) -> None:
        object.__setattr__(self, "allowed_tools", frozenset(self.allowed_tools))
        object.__setattr__(self, "allowed_channels", frozenset(self.allowed_channels))
        if not all(isinstance(s, str) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", s) and len(s) <= 64 for s in self.allowed_channels):
            raise ValueError("Invalid channel scope.")
        if type(self.allow_network_read) is not bool:
            raise ValueError("Network read permission must be a boolean.")
        for value in (self.max_calls, self.max_calls_per_minute):
            if type(value) is not int or not 1 <= value <= 256:
                raise ValueError("Tool limits must be integers between 1 and 256.")

    def permits(self, definition: ToolDefinition) -> bool:
        return definition.name in self.allowed_tools and bool(self.allowed_channels) and (
            definition.effect == Effect.LOCAL_READ or
            (definition.effect == Effect.NETWORK_READ and self.allow_network_read)
        )


class AuditUnavailable(RuntimeError):
    """The dispatcher must not execute a tool without a writable audit trail."""


class AuditLog:
    """An append-only, exclusively created per-session JSONL file.

    Only fixed metadata fields are accepted. Arguments, results, errors, client
    request IDs and environment values never enter this log.
    """
    def __init__(self, path: Path):
        self.path = Path(path)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive create avoids overwriting or appending to another session.
            with self.path.open("xb") as stream:
                created = os.fstat(stream.fileno())
                self._identity = (created.st_dev, created.st_ino)
        except OSError:
            raise AuditUnavailable("Tool audit unavailable.") from None

    def record(self, *, session: str, attempt: int, tool: str | None, channel: str | None,
               effect: Effect | None, state: str, elapsed_ms: int | None = None) -> None:
        event = {"schema_version": "1.0", "timestamp": datetime.now(timezone.utc).isoformat(),
                 "session": session, "attempt": attempt, "tool": tool, "channel_id": channel,
                 "effect": effect.value if effect else None, "state": state, "elapsed_ms": elapsed_ms}
        try:
            with self.path.open("r+b") as stream:
                # Check the opened descriptor before writing, so replacing
                # the audit path with a symlink or another file cannot redirect
                # an audit write. A hostile local filesystem remains outside
                # this operator-level policy boundary.
                current = os.fstat(stream.fileno())
                if (self.path.is_symlink() or not stat.S_ISREG(current.st_mode)
                        or (current.st_dev, current.st_ino) != self._identity):
                    raise AuditUnavailable("Tool audit identity changed.")
                stream.seek(0, os.SEEK_END)
                stream.write(encode_json(event) + b"\n")
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            raise AuditUnavailable("Tool audit unavailable.") from None


@dataclass(frozen=True)
class Invocation:
    state: ToolState
    output: dict | None = None


class Dispatcher:
    """Serializes execution and enforces the same policy for discovery and calls."""

    def __init__(self, registry: ToolRegistry, policy: ToolPolicy, audit: AuditLog):
        if not policy.allowed_tools <= registry.names:
            raise ValueError("Allowlist contains an unregistered tool.")
        self.registry, self.policy, self.audit = registry, policy, audit
        self.session = uuid.uuid4().hex
        self._attempts = 0
        self._recent: deque[float] = deque()
        self._lock = threading.Lock()
        self._audit_failed = False

    def discover(self) -> list[dict]:
        return [self.registry.get(name).describe() for name in sorted(self.registry.names)
                if self.policy.permits(self.registry.get(name))]

    def _record(self, **kwargs) -> None:
        try:
            self.audit.record(session=self.session, **kwargs)
        except AuditUnavailable:
            self._audit_failed = True
            raise

    def call(self, name: str, raw: dict) -> Invocation:
        with self._lock:
            if self._audit_failed:
                raise AuditUnavailable("Tool audit unavailable.")
            # A finite call budget also bounds audit volume and failed invocations.
            if self._attempts >= self.policy.max_calls:
                return Invocation("limit_reached")
            self._attempts += 1
            attempt = self._attempts
            start = time.monotonic()
            while self._recent and start - self._recent[0] >= 60:
                self._recent.popleft()
            definition = self.registry.get(name) if isinstance(name, str) else None
            # Only a registered name, never an attacker-supplied unknown name.
            known = definition.name if definition else None
            effect = definition.effect if definition else None
            channel = None

            def finish(state: ToolState, output: dict | None = None) -> Invocation:
                self._record(attempt=attempt, tool=known, channel=channel, effect=effect, state=state,
                             elapsed_ms=round((time.monotonic() - start) * 1000))
                return Invocation(state, output)

            if len(self._recent) >= self.policy.max_calls_per_minute:
                return finish("limit_reached")
            self._recent.append(start)
            if not definition or not self.policy.permits(definition):
                return finish("unavailable")
            try:
                if not isinstance(raw, dict) or any(type(key) is not str for key in raw) or len(encode_json(raw)) > MAX_INPUT_BYTES:
                    return finish("invalid_input")
                args = definition.arguments.model_validate(raw, strict=True)
            except (ValidationError, TypeError, ValueError, UnicodeError, RecursionError):
                return finish("invalid_input")
            if args.channel_id not in self.policy.allowed_channels:
                return finish("forbidden_channel")
            channel = args.channel_id
            self._record(attempt=attempt, tool=known, channel=channel, effect=effect, state="started")
            try:
                result = definition.handler(args)
            except Exception:
                # Provider exception text or class names can contain credentials.
                return finish("handler_error")
            try:
                if isinstance(result, BaseModel):
                    result = result.model_dump(mode="python")
                output = definition.output.model_validate(result, strict=True).model_dump(mode="json")
                invalid = (len(encode_json(output)) > MAX_OUTPUT_BYTES
                           or ("channel_id" in output and output["channel_id"] != args.channel_id))
            except Exception:
                return finish("invalid_output")
            if invalid:
                return finish("invalid_output")
            return finish("succeeded", output)
