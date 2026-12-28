"""MCP observability tests backed by the dispatcher and offline fixtures."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.tooling.audit_summary import MAX_AUDIT_BYTES, summarize_audit
from contentflow.tooling.registry import (
    AuditLog, Dispatcher, Effect, ToolArguments, ToolDefinition, ToolOutput,
    ToolPolicy, ToolRegistry,
)


class FixtureResult(ToolOutput):
    channel_id: str


class AuditSummaryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "audit.jsonl"
        self.audit = AuditLog(self.path)

    def event(self, state, *, attempt=1, session="a" * 32, elapsed_ms=None):
        self.audit.record(session=session, attempt=attempt, tool="test.read",
                          channel="ainsider", effect=Effect.LOCAL_READ,
                          state=state, elapsed_ms=elapsed_ms)

    def test_summary_from_dispatcher_filters_channel_and_counts_invalid_output(self):
        def response(args):
            return {"channel_id": args.channel_id}

        def wrong_channel(_args):
            return {"channel_id": "wait-why"}

        definitions = [
            ToolDefinition("test.read", "Fixture read", Effect.LOCAL_READ,
                           ToolArguments, FixtureResult, response),
            ToolDefinition("test.invalid", "Fixture invalid output", Effect.LOCAL_READ,
                           ToolArguments, FixtureResult, wrong_channel),
        ]
        registry = ToolRegistry(definitions)
        dispatcher = Dispatcher(registry, ToolPolicy(registry.names, {"ainsider", "wait-why"}), self.audit)
        ticks = [1.0, 1.01, 2.0, 2.02, 3.0, 3.03, 4.0, 4.04]
        with patch("contentflow.tooling.registry.time.monotonic", side_effect=ticks):
            dispatcher.call("test.read", {"channel_id": "ainsider"})
            dispatcher.call("test.read", {"channel_id": "wait-why"})
            dispatcher.call("test.invalid", {"channel_id": "ainsider"})
            dispatcher.call("secret-unregistered-name", {"channel_id": "ainsider"})
        summary = summarize_audit(self.path, "ainsider")
        self.assertEqual(summary["recorded_started"], 2)
        self.assertEqual(summary["recorded_terminal"], 2)
        self.assertEqual(summary["recorded_without_terminal"], 0)
        self.assertEqual(summary["terminal_state_counts"],
                         {"handler_error": 0, "invalid_output": 1, "succeeded": 1})
        self.assertEqual(summary["median_elapsed_ms"], 20)
        self.assertEqual(summary["max_elapsed_ms"], 30)
        self.assertIsNone(summary["provider_cost_usd"])
        self.assertNotIn("wait-why", json.dumps(summary))
        self.assertNotIn("secret", json.dumps(summary))
        self.assertEqual(summarize_audit(self.path, "wait-why")["recorded_terminal"], 1)

    def test_started_only_is_indeterminate(self):
        self.event("started")
        summary = summarize_audit(self.path, "ainsider")
        self.assertEqual(summary["recorded_without_terminal"], 1)
        self.assertEqual(summary["recorded_terminal"], 0)
        self.assertIsNone(summary["median_elapsed_ms"])
        self.assertEqual(summarize_audit(self.path, "wait-why")["recorded_started"], 0)

    def test_missing_start_fails(self):
        self.event("succeeded", elapsed_ms=20)
        with self.assertRaisesRegex(ValueError, "completion"):
            summarize_audit(self.path, "ainsider")

    def test_mixed_session_fails(self):
        self.event("started")
        self.event("succeeded", elapsed_ms=20, session="b" * 32)
        with self.assertRaisesRegex(ValueError, "multiple sessions"):
            summarize_audit(self.path, "ainsider")

    def test_partial_and_oversized_audits_fail(self):
        for data in (b'{', b' ' * (MAX_AUDIT_BYTES + 1)):
            self.path.write_bytes(data)
            with self.assertRaises(ValueError):
                summarize_audit(self.path, "ainsider")
