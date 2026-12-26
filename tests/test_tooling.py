"""Offline safety and executable stdio tests; no provider credentials required."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from contentflow.tooling.adapters import (
    ASSET_INVENTORY, CHANNEL_PROFILE, ELEVENLABS_METADATA, LOCAL_TOOLS,
    PROVIDER_READINESS, build_registry,
)
from contentflow.tooling.mcp_server import MAX_FRAME_BYTES, PROTOCOL_VERSION, McpSession, serve
from contentflow.tooling.mcp_client import (
    ClientConfig, LocalMcpClient, LocalMcpError, LocalMcpProtocolError, LocalMcpTimeout,
    _child_environment,
)
from contentflow.tooling.registry import (
    AuditLog, AuditUnavailable, Dispatcher, Effect, ToolArguments, ToolDefinition,
    ToolOutput, ToolPolicy, ToolRegistry, encode_json,
)


ROOT = Path(__file__).resolve().parents[1]
CHANNEL = "wait-why"
SENTINEL = "DEMO_SECRET_NEVER_AUDIT"


class ExampleOutput(ToolOutput):
    text: str


class ExampleChannelOutput(ToolOutput):
    channel_id: str


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.audit = AuditLog(Path(self.temp.name) / "audit.jsonl")

    def dispatcher(self, definitions=None, *, tools=None, channels=(CHANNEL,), network=False, max_calls=64, rate=30):
        registry = build_registry(ROOT) if definitions is None else ToolRegistry(definitions)
        allowed = LOCAL_TOOLS if tools is None else frozenset(tools)
        return Dispatcher(registry, ToolPolicy(allowed, frozenset(channels), network, max_calls, rate), self.audit)

    def audit_rows(self):
        return [json.loads(line) for line in self.audit.path.read_text(encoding="utf-8").splitlines()]

    def definition(self, name="test.read", effect=Effect.LOCAL_READ, handler=None):
        return ToolDefinition(name, "Test-only local tool.", effect, ToolArguments, ExampleOutput,
                              handler if handler is not None else lambda args: {"text": "ok"})

    def test_registry_rejects_duplicate_and_invalid_names(self):
        with self.assertRaises(ValueError):
            ToolRegistry([self.definition(), self.definition()])
        with self.assertRaises(ValueError):
            self.definition(name="not a safe name")

    def test_unknown_allowlist_rejected_on_setup(self):
        with self.assertRaises(ValueError):
            self.dispatcher(tools={"unknown"})

    def test_default_policy_denies_discovery_and_calls(self):
        dispatcher = Dispatcher(build_registry(ROOT), ToolPolicy(), self.audit)
        self.assertEqual(dispatcher.discover(), [])
        self.assertEqual(dispatcher.call(CHANNEL_PROFILE, {"channel_id": CHANNEL}).state, "unavailable")

    def test_allowlist_and_effects_are_enforced_at_discovery_and_invocation(self):
        handler = Mock(side_effect=AssertionError("must not execute"))
        definitions = [self.definition(), self.definition("test.publish", Effect.PUBLISH, handler),
                       self.definition("test.generate", Effect.GENERATION, handler),
                       self.definition("test.write", Effect.WRITE, handler),
                       self.definition("test.remote", Effect.NETWORK_READ, handler)]
        dispatcher = self.dispatcher(definitions, tools=[d.name for d in definitions])
        self.assertEqual([x["name"] for x in dispatcher.discover()], ["test.read"])
        for definition in definitions[1:]:
            self.assertEqual(dispatcher.call(definition.name, {"channel_id": CHANNEL}).state, "unavailable")
        handler.assert_not_called()

    def test_network_switch_cannot_enable_generation_or_publishing(self):
        handler = Mock(side_effect=AssertionError("must not execute"))
        definitions = [self.definition("test.publish", Effect.PUBLISH, handler),
                       self.definition("test.generate", Effect.GENERATION, handler)]
        dispatcher = self.dispatcher(definitions, tools=[d.name for d in definitions], network=True)
        self.assertEqual(dispatcher.discover(), [])
        handler.assert_not_called()

    def test_typed_input_validation_and_channel_scope_precede_execution(self):
        handler = Mock(return_value={"text": "ok"})
        dispatcher = self.dispatcher([self.definition(handler=handler)], tools={"test.read"})
        for payload in ({}, {"channel_id": "../secret"}, {"channel_id": 1},
                        {"channel_id": CHANNEL, "permission": True}, {"channel_id": CHANNEL, "secret": SENTINEL}):
            self.assertEqual(dispatcher.call("test.read", payload).state, "invalid_input")
        self.assertEqual(dispatcher.call("test.read", {"channel_id": "ainsider"}).state, "forbidden_channel")
        handler.assert_not_called()
        self.assertEqual(dispatcher.call("test.read", {"channel_id": CHANNEL}).output, {"text": "ok"})
        self.assertEqual(len(handler.mock_calls), 1)
        self.assertNotIn(SENTINEL, self.audit.path.read_text(encoding="utf-8"))
        self.assertNotIn("ainsider", self.audit.path.read_text(encoding="utf-8"))

    def test_input_bounds_and_nonstandard_json_rejected(self):
        dispatcher = self.dispatcher(tools={ASSET_INVENTORY})
        for bad in (True, "2", 0, 101, float("nan"), float("inf")):
            self.assertEqual(dispatcher.call(ASSET_INVENTORY, {"channel_id": CHANNEL, "max_assets": bad}).state, "invalid_input")
        self.assertEqual(dispatcher.call(ASSET_INVENTORY, {"channel_id": CHANNEL, "kind": "x" * 20_000}).state, "invalid_input")

    def test_unknown_tool_names_and_handler_errors_not_exposed(self):
        definition = self.definition(handler=Mock(side_effect=RuntimeError(SENTINEL)))
        dispatcher = self.dispatcher([definition], tools={definition.name})
        self.assertEqual(dispatcher.call(SENTINEL, {}).state, "unavailable")
        result = dispatcher.call(definition.name, {"channel_id": CHANNEL})
        self.assertEqual(result.state, "handler_error")
        self.assertIsNone(result.output)
        self.assertNotIn(SENTINEL, self.audit.path.read_text(encoding="utf-8"))
        self.assertIsNone(self.audit_rows()[0]["tool"])
        self.assertEqual([row["state"] for row in self.audit_rows()], ["unavailable", "started", "handler_error"])

    def test_output_contract_and_size_limit(self):
        wrong = self.definition("test.wrong", handler=lambda args: {"text": "ok", "secret": SENTINEL})
        huge = self.definition("test.huge", handler=lambda args: {"text": "a" * 40_000})
        dispatcher = self.dispatcher([wrong, huge], tools={wrong.name, huge.name})
        for definition in (wrong, huge):
            outcome = dispatcher.call(definition.name, {"channel_id": CHANNEL})
            self.assertEqual(outcome.state, "invalid_output")
            self.assertIsNone(outcome.output)
        self.assertNotIn(SENTINEL, self.audit.path.read_text(encoding="utf-8"))

    def test_handler_cannot_return_a_different_channel(self):
        definition = ToolDefinition("test.cross_scope", "Fixture.", Effect.LOCAL_READ, ToolArguments,
                                    ExampleChannelOutput, lambda args: {"channel_id": "ainsider"})
        dispatcher = self.dispatcher([definition], tools={definition.name})
        result = dispatcher.call(definition.name, {"channel_id": CHANNEL})
        self.assertEqual(result.state, "invalid_output")
        self.assertIsNone(result.output)

    def test_rate_limit_and_total_budget_include_failed_attempts(self):
        dispatcher = self.dispatcher(max_calls=2, rate=1)
        self.assertEqual(dispatcher.call(SENTINEL, {}).state, "unavailable")
        self.assertEqual(dispatcher.call(CHANNEL_PROFILE, {"channel_id": CHANNEL}).state, "limit_reached")
        self.assertEqual(dispatcher.call(CHANNEL_PROFILE, {"channel_id": CHANNEL}).state, "limit_reached")
        self.assertEqual(len(self.audit_rows()), 2)  # No unbounded logging after session exhaustion.

    def test_audit_file_is_exclusive_and_failure_blocks_invocation(self):
        with self.assertRaises(AuditUnavailable):
            AuditLog(self.audit.path)
        handler = Mock(return_value={"text": "ok"})
        dispatcher = self.dispatcher([self.definition(handler=handler)], tools={"test.read"})
        self.audit.path.unlink()
        for _ in range(2):
            with self.assertRaises(AuditUnavailable):
                dispatcher.call("test.read", {"channel_id": CHANNEL})
        handler.assert_not_called()

    def test_audit_replacement_never_receives_write(self):
        backup = self.audit.path.with_suffix(".original")
        self.audit.path.rename(backup)
        self.audit.path.write_text("unrelated", encoding="utf-8")
        dispatcher = self.dispatcher()
        with self.assertRaises(AuditUnavailable):
            dispatcher.call(CHANNEL_PROFILE, {"channel_id": CHANNEL})
        self.assertEqual(self.audit.path.read_text(encoding="utf-8"), "unrelated")
        self.assertEqual(backup.stat().st_size, 0)

    def test_profile_and_inventory_against_real_local_catalog(self):
        dispatcher = self.dispatcher(channels=(CHANNEL, "ainsider"))
        profile = dispatcher.call(CHANNEL_PROFILE, {"channel_id": CHANNEL}).output
        self.assertEqual(profile["channel_id"], CHANNEL)
        self.assertEqual(profile["brand_name"], "Wait, Why?")
        self.assertRegex(profile["guide_sha256"], r"^[a-f0-9]{64}$")
        self.assertNotIn("elevenlabs_voice_id_env", profile)
        catalog = dispatcher.call(ASSET_INVENTORY, {"channel_id": CHANNEL}).output
        self.assertGreater(catalog["preview_total"], 0)
        self.assertEqual(catalog["catalog_total"], catalog["preview_total"] + catalog["reference_only_total"])
        self.assertFalse(catalog["bytes_verified"])
        self.assertFalse(catalog["publication_authorized"])
        self.assertTrue(all(x["purpose"] == "local_preview" for x in catalog["assets"]))
        self.assertTrue(all(set(x) == {"asset_id", "kind", "purpose", "rights_status", "width", "height"} for x in catalog["assets"]))
        subset = dispatcher.call(ASSET_INVENTORY, {"channel_id": CHANNEL, "kind": "character", "max_assets": 1}).output
        self.assertTrue(subset["truncated"])
        self.assertEqual(subset["assets"][0]["kind"], "character")
        missing = dispatcher.call(ASSET_INVENTORY, {"channel_id": "ainsider"}).output
        self.assertIn(missing["status"], {"not_available", "manifest_only"})
        if missing["status"] == "not_available":
            self.assertEqual(missing["catalog_total"], 0)

    def test_provider_readiness_is_boolean_and_never_uses_sdks(self):
        dispatcher = self.dispatcher()
        names = {"OPENAI_API_KEY": SENTINEL, "CONTENTFLOW_MODEL": SENTINEL, "ELEVENLABS_API_KEY": SENTINEL,
                 "ELEVENLABS_WAIT_WHY_VOICE_ID": SENTINEL}
        with patch.dict(os.environ, names, clear=True), patch("openai.OpenAI") as openai, patch("elevenlabs.ElevenLabs") as elevenlabs:
            output = dispatcher.call(PROVIDER_READINESS, {"channel_id": CHANNEL}).output
        self.assertTrue(output["openai_key_configured"])
        self.assertTrue(output["openai_model_configured"])
        self.assertTrue(output["elevenlabs_key_configured"])
        self.assertTrue(output["elevenlabs_voice_configured"])
        self.assertFalse(output["provider_access_verified"])
        self.assertEqual(output["generation_requests"], 0)
        self.assertEqual(output["vidiq_adapter"], "not_integrated")
        self.assertNotIn(SENTINEL, json.dumps(output))
        openai.assert_not_called()
        elevenlabs.assert_not_called()

    def test_elevenlabs_adapter_requires_both_flags_and_redacts_fake_provider(self):
        probe = Mock(return_value={"status": "not_verified", "http_status": 401,
                                   "error_type": SENTINEL, "body": SENTINEL, "voice_id": SENTINEL})
        registry = build_registry(ROOT, voice_probe=probe)
        for allowed, network in (({ELEVENLABS_METADATA}, False), (LOCAL_TOOLS, True)):
            dispatcher = Dispatcher(registry, ToolPolicy(frozenset(allowed), frozenset({CHANNEL}), network), self.audit)
            self.assertNotIn(ELEVENLABS_METADATA, [x["name"] for x in dispatcher.discover()])
            self.assertEqual(dispatcher.call(ELEVENLABS_METADATA, {"channel_id": CHANNEL}).state, "unavailable")
        probe.assert_not_called()
        permitted = Dispatcher(registry, ToolPolicy(frozenset({ELEVENLABS_METADATA}), frozenset({CHANNEL}), True), self.audit)
        output = permitted.call(ELEVENLABS_METADATA, {"channel_id": CHANNEL}).output
        self.assertEqual(output, {"channel_id": CHANNEL, "status": "not_verified", "http_status": 401,
                                  "generation_requests": 0, "billing_or_generation_verified": False})
        probe.assert_called_once_with(CHANNEL)
        self.assertNotIn(SENTINEL, self.audit.path.read_text(encoding="utf-8"))


def request(request_id, method, params=None):
    msg = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        msg["params"] = params
    return msg


def initialize(request_id=1, version=PROTOCOL_VERSION):
    return request(request_id, "initialize", {"protocolVersion": version, "capabilities": {},
                                             "clientInfo": {"name": "fixture", "version": "1.0"}})


INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


class McpProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.audit = AuditLog(Path(self.temp.name) / "wire.jsonl")
        self.dispatcher = Dispatcher(build_registry(ROOT), ToolPolicy(LOCAL_TOOLS, frozenset({CHANNEL})), self.audit)
        self.session = McpSession(self.dispatcher)

    def ready(self):
        self.session.handle(initialize())
        self.assertIsNone(self.session.handle(INITIALIZED))

    def test_lifecycle_and_advertised_contracts(self):
        self.assertEqual(self.session.handle(request(0, "ping"))["result"], {})
        self.assertEqual(self.session.handle(request(2, "tools/list"))["error"]["code"], -32600)
        init = self.session.handle(initialize())
        self.assertEqual(init["result"]["protocolVersion"], PROTOCOL_VERSION)
        self.assertEqual(init["result"]["capabilities"], {"tools": {"listChanged": False}})
        self.assertIn("error", self.session.handle(request(3, "tools/list")))
        self.assertIsNone(self.session.handle(INITIALIZED))
        tools = self.session.handle(request(4, "tools/list"))["result"]["tools"]
        self.assertEqual({x["name"] for x in tools}, set(LOCAL_TOOLS))
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertFalse(tool["inputSchema"]["additionalProperties"])
            self.assertIn("channel_id", tool["inputSchema"]["required"])
            self.assertEqual(tool["outputSchema"]["type"], "object")
            self.assertTrue(tool["annotations"]["readOnlyHint"])
        self.assertEqual(self.session.handle(request(5, "resources/list"))["error"]["code"], -32601)

    def test_version_fallback_is_explicit_and_requires_initialized(self):
        init = self.session.handle(initialize(version="2026-07-28"))
        self.assertEqual(init["result"]["protocolVersion"], PROTOCOL_VERSION)
        self.assertIn("error", self.session.handle(request(2, "tools/list")))

    def test_call_contract_and_structured_result(self):
        self.ready()
        response = self.session.handle(request("call-1", "tools/call", {"name": CHANNEL_PROFILE, "arguments": {"channel_id": CHANNEL}}))
        result = response["result"]
        self.assertFalse(result["isError"])
        self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])
        self.assertEqual(response["id"], "call-1")
        bad = self.session.handle(request(2, "tools/call", {"name": ASSET_INVENTORY, "arguments": {"channel_id": CHANNEL, "max_assets": "1"}}))
        self.assertTrue(bad["result"]["isError"])
        self.assertNotIn("structuredContent", bad["result"])

    def test_unknown_tool_and_malformed_calls_use_protocol_errors_without_echo(self):
        self.ready()
        for i, params in enumerate(({"name": SENTINEL, "arguments": {}}, {"name": CHANNEL_PROFILE, "arguments": []},
                                    {"name": ELEVENLABS_METADATA, "arguments": {"channel_id": CHANNEL}},
                                    {"name": CHANNEL_PROFILE, "arguments": {}, "authorization": SENTINEL}), start=2):
            response = self.session.handle(request(i, "tools/call", params))
            self.assertEqual(response["error"]["code"], -32602)
            self.assertNotIn(SENTINEL, json.dumps(response))

    def test_replayed_request_and_notification_do_not_execute(self):
        self.ready()
        message = request(10, "tools/call", {"name": CHANNEL_PROFILE, "arguments": {"channel_id": CHANNEL}})
        self.assertFalse(self.session.handle(message)["result"]["isError"])
        self.assertEqual(self.session.handle(message)["error"]["code"], -32600)
        message.pop("id")
        self.assertIsNone(self.session.handle(message))
        self.assertEqual(len(self.audit.path.read_text(encoding="utf-8").splitlines()), 2)

    def test_invalid_frame_content_and_size(self):
        frames = b'{"jsonrpc":"2.0","id":1,"method":"ping","id":2}\n' + b'{"foo":NaN}\n' + b'\xff\n' + b'[]\n'
        frames += b"{" * (MAX_FRAME_BYTES + 1) + b"\n" + encode_json(request(20, "ping")) + b"\n"
        output = io.BytesIO()
        serve(self.session, io.BytesIO(frames), output)
        results = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([r["error"]["code"] for r in results], [-32700, -32700, -32700, -32600, -32600])

    def test_no_execution_on_incomplete_last_frame(self):
        output = io.BytesIO()
        serve(self.session, io.BytesIO(encode_json(request(10, "ping"))), output)
        self.assertEqual(json.loads(output.getvalue())["error"]["code"], -32600)

    def test_real_stdio_process(self):
        requests = [initialize(), INITIALIZED, request(2, "tools/list"),
                    request(3, "tools/call", {"name": ASSET_INVENTORY, "arguments": {"channel_id": CHANNEL, "max_assets": 2}}),
                    request(4, "tools/call", {"name": PROVIDER_READINESS, "arguments": {"channel_id": CHANNEL}}),
                    request(5, "tools/call", {"name": ELEVENLABS_METADATA, "arguments": {"channel_id": CHANNEL}})]
        env = _child_environment()
        env["ELEVENLABS_API_KEY"] = SENTINEL
        env["OPENAI_API_KEY"] = SENTINEL
        run = subprocess.run([sys.executable, "-m", "contentflow.tooling.mcp_server", "--channel", CHANNEL],
                             cwd=ROOT, input=b"".join(encode_json(x) + b"\n" for x in requests), env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stderr, b"")
        self.assertNotIn(SENTINEL.encode(), run.stdout)
        messages = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual([x["id"] for x in messages], [1, 2, 3, 4, 5])
        self.assertEqual(messages[0]["result"]["protocolVersion"], PROTOCOL_VERSION)
        self.assertEqual(len(messages[2]["result"]["structuredContent"]["assets"]), 2)
        self.assertTrue(messages[3]["result"]["structuredContent"]["elevenlabs_key_configured"])
        self.assertEqual(messages[4]["error"]["code"], -32602)


class _BlockingOutput:
    def __init__(self, released):
        self.released = released
        self.closed = False

    def readline(self, size):
        self.released.wait(timeout=10)
        return b""

    def close(self):
        self.closed = True


class _FakeProcess:
    """Subprocess test double for timeout/reaping, never a launched executable."""
    def __init__(self, response=None, block_write=False):
        self.released = threading.Event()
        self.stdin = io.BytesIO()
        if block_write:
            self.stdin.write = self._blocked_write
        self.stdout = _BlockingOutput(self.released) if response is None else io.BytesIO(response)
        self.returncode = None
        self.terminated = False
        self.killed = False

    def _blocked_write(self, payload):
        self.released.wait(timeout=10)
        raise BrokenPipeError()

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired("fake-only", timeout)
        return self.returncode

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -15
        self.released.set()

    def kill(self):
        self.killed = True
        self.returncode = -9
        self.released.set()


class McpClientTests(unittest.TestCase):
    def config(self, **overrides):
        return ClientConfig(**({"channel_id": CHANNEL, "allowed_tools": frozenset({ASSET_INVENTORY, PROVIDER_READINESS})} | overrides))

    def test_configuration_rejects_network_and_unbounded_values(self):
        for overrides in ({"channel_id": "../other"}, {"allowed_tools": {ELEVENLABS_METADATA}},
                          {"allowed_tools": {"random-tool"}}, {"max_calls": 65}, {"timeout_seconds": float("inf")},
                          {"timeout_seconds": 0}, {"max_calls": True}):
            with self.assertRaises(ValueError):
                self.config(**overrides)

    def test_child_environment_does_not_inherit_secrets_or_python_injection(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": SENTINEL, "ELEVENLABS_API_KEY": SENTINEL,
                                     "LANGFUSE_SECRET_KEY": SENTINEL, "UNRELATED_ACCESS_TOKEN": SENTINEL,
                                     "PYTHONPATH": SENTINEL, "PYTHONHOME": SENTINEL, "PATH": "example-path"}, clear=True):
            child = _child_environment()
        self.assertEqual(child["PATH"], "example-path")
        self.assertEqual(child["PYTHONNOUSERSITE"], "1")
        self.assertNotIn(SENTINEL, repr(child))

    def test_actual_client_server_exchange_and_reap(self):
        config = self.config(max_calls=2)
        with patch.dict(os.environ, {"OPENAI_API_KEY": SENTINEL, "ELEVENLABS_API_KEY": SENTINEL}):
            with LocalMcpClient(config) as client:
                process = client._process
                tools = client.discover()
                self.assertEqual({tool["name"] for tool in tools}, set(config.allowed_tools))
                tools[0]["name"] = "tampered"  # Returned copies cannot alter stored discovery.
                self.assertEqual({tool["name"] for tool in client.discover()}, set(config.allowed_tools))
                readiness = client.call(PROVIDER_READINESS, {"channel_id": CHANNEL})
                self.assertFalse(readiness["provider_access_verified"])
                self.assertFalse(readiness["openai_key_configured"])
                self.assertFalse(readiness["elevenlabs_key_configured"])
                catalog = client.call(ASSET_INVENTORY, {"channel_id": CHANNEL, "max_assets": 2})
                self.assertEqual(len(catalog["assets"]), 2)
                self.assertEqual(catalog["status"], "manifest_only")
                self.assertFalse(catalog["publication_authorized"])
                with self.assertRaises(LocalMcpError):
                    client.call(ASSET_INVENTORY, {"channel_id": CHANNEL})
        self.assertIsNotNone(process.poll())
        self.assertIsNone(client._process)
        with self.assertRaises(LocalMcpError):
            client.discover()

    def test_discovery_and_local_policy_precede_request(self):
        with LocalMcpClient(self.config()) as client:
            with self.assertRaises(LocalMcpError):
                client.call(ASSET_INVENTORY, {"channel_id": CHANNEL})
            client.discover()
            with patch.object(client, "_request") as wire:
                for name, args in ((ELEVENLABS_METADATA, {"channel_id": CHANNEL}),
                                   (ASSET_INVENTORY, {"channel_id": "ainsider"}),
                                   (ASSET_INVENTORY, {"channel_id": CHANNEL, "max_assets": "1"}),
                                   (ASSET_INVENTORY, {"channel_id": CHANNEL, "path": SENTINEL})):
                    with self.assertRaises(LocalMcpError):
                        client.call(name, args)
                wire.assert_not_called()

    def test_schema_tampering_closes_session(self):
        with LocalMcpClient(self.config()) as client:
            process = client._process
            advertised = client._registry.get(ASSET_INVENTORY).describe()
            advertised["inputSchema"]["additionalProperties"] = True
            with patch.object(client, "_request", return_value={"tools": [advertised, client._registry.get(PROVIDER_READINESS).describe()]}):
                with self.assertRaises(LocalMcpProtocolError):
                    client.discover()
            self.assertIsNotNone(process.poll())

    def test_malformed_tool_error_tears_down_session(self):
        with LocalMcpClient(self.config()) as client:
            process = client._process
            client.discover()
            malicious = {"isError": True, "content": [{"type": "text", "text": SENTINEL}], "structuredContent": {"unexpected": SENTINEL}}
            with patch.object(client, "_request", return_value=malicious):
                with self.assertRaises(LocalMcpProtocolError) as err:
                    client.call(ASSET_INVENTORY, {"channel_id": CHANNEL})
            self.assertNotIn(SENTINEL, str(err.exception))
            self.assertIsNotNone(process.poll())

    def test_client_rejects_mismatched_response_id_and_redacts_error(self):
        for raw in (b'{"jsonrpc":"2.0","id":2,"result":{}}\n',
                    b'{"jsonrpc":"2.0","id":true,"result":{}}\n',
                    b'{"jsonrpc":"2.0","id":1,"result":{},"error":{}}\n',
                    encode_json({"jsonrpc": "2.0", "id": 1, "error": {"code": -32603, "message": SENTINEL}}) + b"\n"):
            with self.assertRaises(LocalMcpProtocolError) as err:
                LocalMcpClient._validated_reply(raw, 1)
            self.assertNotIn(SENTINEL, str(err.exception))

    def test_stalled_read_reaps_process_and_joins_worker(self):
        process = _FakeProcess()
        client = LocalMcpClient(self.config(timeout_seconds=0.05))
        with patch("contentflow.tooling.mcp_client.subprocess.Popen", return_value=process) as launch:
            with self.assertRaises(LocalMcpTimeout):
                with client:
                    pass
        self.assertTrue(process.terminated)
        self.assertIsNone(client._process)
        self.assertFalse(client._worker.is_alive())
        argv = launch.call_args.args[0]
        self.assertEqual(argv[:3], [sys.executable, "-m", "contentflow.tooling.mcp_server"])
        self.assertNotIn("--allow-network-read", argv)
        self.assertFalse(launch.call_args.kwargs["shell"])

    def test_stalled_write_reaps_process_and_joins_worker(self):
        process = _FakeProcess(block_write=True)
        client = LocalMcpClient(self.config(timeout_seconds=0.05))
        with patch("contentflow.tooling.mcp_client.subprocess.Popen", return_value=process):
            with self.assertRaises(LocalMcpTimeout):
                with client:
                    pass
        self.assertTrue(process.terminated)
        self.assertIsNone(client._process)
        self.assertFalse(client._worker.is_alive())

    def test_mismatched_id_aborts_session_without_retry(self):
        process = _FakeProcess(b'{"jsonrpc":"2.0","id":99,"result":{}}\n')
        client = LocalMcpClient(self.config())
        with patch("contentflow.tooling.mcp_client.subprocess.Popen", return_value=process) as launch:
            with self.assertRaises(LocalMcpProtocolError):
                with client:
                    pass
        self.assertTrue(process.terminated)
        launch.assert_called_once()

    def test_cli_smoke_uses_local_server_and_sanitized_readiness(self):
        env = _child_environment()
        env.update(OPENAI_API_KEY=SENTINEL, CONTENTFLOW_MODEL=SENTINEL, ELEVENLABS_API_KEY=SENTINEL,
                   ELEVENLABS_WAIT_WHY_VOICE_ID=SENTINEL)
        run = subprocess.run([sys.executable, "-m", "contentflow.tooling.mcp_client", "--channel", CHANNEL, "--max-assets", "2"],
                             cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stderr, b"")
        self.assertNotIn(SENTINEL.encode(), run.stdout)
        result = json.loads(run.stdout)
        self.assertEqual(result["protocol_version"], PROTOCOL_VERSION)
        self.assertEqual(result["tool_calls"], 2)
        self.assertEqual(result["generation_requests"], 0)
        self.assertFalse(result["network_enabled"])
        self.assertEqual(result["readiness_context"], "sanitized_child_environment_not_parent_configuration")
        self.assertFalse(result["readiness"]["openai_key_configured"])
        self.assertEqual(len(result["catalog"]["assets"]), 2)


if __name__ == "__main__":
    unittest.main()
