# Phase 5 — MCP local foundations (2026-12-24)

## Scope and implementation status

ContentFlow now has an **optional local tool registry and stdio transport** in
`contentflow/tooling/`. This first increment deliberately exposes metadata,
not generation, writing or publishing. It does not modify the existing
production CLI, LangGraph orchestration, API adapters, or release approval.
No additional dependency, provider call, account charge, service activation,
or cloud resource was used in this implementation.

| Component | Status / verification |
|---|---|
| Typed registration and discovery | Implemented; same Pydantic contracts generate advertised JSON Schemas and validate execution inputs/outputs |
| Channel-aware tool authorization | Implemented; deny by default, operator-selected tool allowlist and channel scope checked on every call |
| Limits and metadata-only auditing | Implemented; per-session invocation limits and rolling minute limits, fail-closed redacted JSONL |
| MCP stdio tool subset | Implemented for pinned revision `2025-11-25`; exercised via a separate real subprocess over stdin/stdout |
| First-party local MCP client | Implemented; interactive discovery and invocation against the fixed local server, schema/ID matching, bounded pipe reads/writes, process reaping and credential-stripped child environment |
| Official MCP SDK/host interoperability | **Not verified**; the SDK was not installed in the current environment; no conformance test suite was run |
| ElevenLabs metadata probe | Reuses existing read-only provider metadata adapter behind double opt-in; verified using a mock only, not a live request through MCP |
| vidIQ | Not integrated; no credentials, API endpoint or tool capabilities assumed |
| LangGraph tool selection / external MCP servers | Next increment; no autonomous tool selection or remote connector use yet |

This is not a full implementation of MCP or its most recent revision. The
target is a deliberately bounded compatibility subset of the official
2025-11-25 specification. A client requesting another revision receives
the pinned version proposal and must support it to continue. Verified against
the specification pages for [base protocol](https://modelcontextprotocol.io/specification/2025-11-25/basic),
[lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle),
[stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)
and [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).
Review date: 2026-12-24.

## Architecture and tool contract

```text
Trusted host process / direct application code
    |  UTF-8 JSON-RPC lines (optional stdio)
    v
McpSession: lifecycle, unique request IDs, bounded messages
    |
    v
Dispatcher: discovery + allowlist + channel scope + call budget
    |  strict input validation / started audit record
    v
Trusted ToolDefinition.handler (never model-supplied code)
    |  strict output validation / terminal audit record
    v
Structured result (text JSON fallback for MCP)
```

The direct application API (`ToolRegistry`, `ToolPolicy`, `Dispatcher`) and
the stdio server share the same authorization boundary. Every tool has a
static name, description, declared effect, typed object argument schema and
typed object output schema. New tools require explicit code registration;
discovery never executes handlers or trusts tool names from model output.
Runtime validation uses Pydantic strict models (including rejection of
additional fields), rather than separately trusting the advertised schema.

### Available tools

| Name | Effect | Output |
|---|---|---|
| `contentflow.channel.profile` | Local read | Selected editorial profile values and the guide SHA-256, not raw guide or voice configuration |
| `contentflow.channel.asset_inventory` | Local read | Local-preview catalog asset IDs, kind, declared width/height and current pending-review rights status, plus manifest digest/counts/filter/truncation status |
| `contentflow.providers.readiness` | Local read | Boolean presence of OpenAI model/key and ElevenLabs key/voice config in the process environment; explicit `not_integrated` for vidIQ |
| `contentflow.elevenlabs.voice_metadata` | Network read, disabled by default | `verified`, `not_verified` or `missing_configuration`; optional integer HTTP status; zero generation calls; billing/generation not verified |

All tools require `channel_id` and are scoped by the operator's policy.
The catalog tool never accepts paths or exposes raw paths, asset bytes or
reference-only asset records. Its current inventory verification is manifest
metadata only (`bytes_verified: false`, `publication_authorized: false`),
not a replacement for `contentflow.assets`/`visual_binding` byte verification
or the editorial/licensing gate. An absent manifest is explicitly
`not_available` rather than a fabricated asset list. The readiness tool
never reads `.env` files or initializes an API SDK; configuration presence
does not imply valid authentication. Credentials are inherited from an
operator-configured environment, not supplied in a model prompt or tool
argument.

## Running the local server

From the project directory, an MCP host that supports `2025-11-25` can
launch the subprocess below. The host supplies messages over stdin; invoking
it alone simply waits for the protocol handshake. It does not open a port.

```powershell
.\.venv\Scripts\python.exe -m contentflow.tooling.mcp_server --channel wait-why
```

`--channel` can be repeated to authorize multiple local channel slugs. If
`--allow-tool` is omitted, the entrypoint selects just the three known local
metadata tools; specifying it replaces that default with an explicit list.
To scope the server more tightly:

```powershell
.\.venv\Scripts\python.exe -m contentflow.tooling.mcp_server --channel wait-why --allow-tool contentflow.channel.asset_inventory
```

Example UTF-8 JSON-RPC lines (one JSON object per line, host writes them in
order; the server does not respond to the initialized notification):

```jsonl
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"local-test","version":"1.0"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"contentflow.channel.asset_inventory","arguments":{"channel_id":"wait-why","kind":"character","max_assets":4}}}
```

The transport supports `initialize`, `notifications/initialized`, `ping`,
`tools/list` (single static page), and `tools/call`. Successful calls return
both `structuredContent` and serialized JSON text. Unknown or unavailable
tools and malformed protocol calls produce fixed JSON-RPC errors; schema,
execution and policy errors use `isError: true` and fixed text. No raw
exception content is returned.

**Optional network metadata, not tested live in this increment:** the
ElevenLabs tool is registered only when the operator sets both
`--allow-network-read` and `--allow-tool contentflow.elevenlabs.voice_metadata`.
It uses the configured channel-specific voice and existing `probe_voice`
adapter (read-only metadata request, no generation, no SDK retries). Passing
either one alone does not grant network access. No key should be passed as
CLI argument. This affordance does not grant the model permission to invoke
TTS, alter provider accounts, upload files, or publish. Validate it later
under an explicitly authorized integration test; do not assume API access
or charge estimates from the offline mock.

## First-party client smoke (no credentials or network)

To exercise the client-server path without any external MCP host:

```powershell
.\.venv\Scripts\python.exe -m contentflow.tooling.mcp_client --channel wait-why --max-assets 3
```

The client uses only `sys.executable -m contentflow.tooling.mcp_server` in the
project root. There is no arbitrary command, model-controlled endpoint,
remote server URI, shell invocation or network-enabling client option. The
operator supplies an explicit channel and a subset of the three known local
metadata tools. Initialization is followed by actual `tools/list` discovery:
the client compares received names, schemas, descriptions and annotations to
its locally trusted registry before it allows a call. It rejects changed,
missing, duplicate or unexpected definitions; validates inputs and exact
channel scope again before transmission and structured outputs after receipt;
checks that the text fallback agrees with the structured result; verifies
the integer response ID and does not retry failed operations automatically.

The parent environment is **not inherited wholesale**. The first-party
client creates a small OS/runtime allowlist (PATH, system and temporary
directories, locale) and explicit Python runtime flags. Provider API keys,
model/voice configuration, unrelated tokens, `PYTHONPATH`, `PYTHONHOME`
and other arbitrary environment variables are not passed. Consequently the
smoke CLI labels readiness `sanitized_child_environment_not_parent_configuration`:
false readiness values reflect deliberately absent child credentials, **not**
the status of the operator's configured parent `.env` or account API access.
The standalone operator-launched server remains available for explicitly
authorized metadata checks; this first-party client cannot enable networking.

`ClientConfig` defaults to at most eight calls and a ten-second per-operation
timeout (configurable from 0.05 to 60 s). The smoke uses just two calls,
readiness and inventory. Deadlines include both pipe write and read, with a
bounded I/O worker so Windows blocking pipes cannot freeze the main caller.
On normal exit, the client closes stdin and waits for EOF shutdown; on I/O
timeout, malformed reply, mismatched request ID or contract deviation it
terminates/reaps the child if necessary and joins its worker. Cleanup uses
finite waits and escalation to kill. It is a sequential first-party API,
not a concurrent or general-purpose MCP client; a trusted local process
launch itself remains subject to OS behavior.

## Safety controls and bounds

- Explicit tool allowlist, channel scope and effect class. The only possible
  executable effects in this increment are `local_read` and explicitly
  authorized `network_read`. Generation, writing and publication remain
  blocked even if a future operator accidentally includes those tool names
  in an allowlist. Tool annotations are informational, not the policy gate.
- Strict input/output schemas, no arbitrary path arguments, channel directory
  containment checks, bounded size/collection limits, no dynamic imports or
  model-supplied handler code. Asset manifest paths derive from the scoped
  channel, not from caller filenames.
- Session tool budget (64 calls, configurable 1–256) plus rolling minute cap
  (30 attempts/minute by default, configurable 1–256). Failed and denied
  attempts consume the budget. The wire bounds are 128 KiB/frame and 512
  messages/session; tool input/output limits are 16 KiB and 32 KiB.
- Request ID uniqueness, strict UTF-8 JSON, duplicate-key and nonstandard
  constant rejection, no batch or incomplete-frame execution. Notifications
  cannot call tools. Stdio exits on EOF or message limit; an oversized frame
  closes the session without trying to buffer the whole input.
- An exclusive session audit under ignored `out/tooling/mcp-*.jsonl` records
  UUID, attempt number, timestamp, registered tool name/effect, authorized
  channel (otherwise null), state and latency. It does **not** store prompts,
  arguments, results, unknown tool names, client IDs, provider exception
  messages, voice IDs, header values or secrets. Before execution, a
  `started` record is flushed and fsynced; if audit fails, further calls
  are blocked. The opened audit descriptor's file identity is checked before
  every write, so accidental path replacement does not redirect an append.
  A completion audit failure suppresses the result, though a
  previously completed read cannot be retroactively undone. The audit is
  bounded but not externally tamper-proof or a cross-session billing ledger.

Current trust boundary: the operator launching the local subprocess is
trusted; this is not multi-user authorization or OS process sandboxing.
Only trusted Python handlers are registered. Raw channel files are trusted
editorial inputs; their contents are data, not authority to change policy.
Automatic tool discovery from remote servers, network transports, OAuth,
cross-process rate limits, server-side tool cancellation, resources, prompts,
sampling and tasks are intentionally outside this subset. The existing
ElevenLabs metadata adapter provides its own finite SDK timeout if enabled.

## Actual local verification

Executed:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_tooling.py -v
```

**35 passed** (including a real stdio child-process smoke test with sentinel
credentials and no network-enabled tool, and the actual interactive first-party
client). Direct local catalog call against
the actual Wait Why manifest reported **38 declared entries**, **32 local
preview entries**, and **6 reference-only entries**, all without exposing
paths or bytes. The local profile and provider-readiness tools also returned
valid typed results. The test suite checks duplicate definitions, denied
effects and channels, invalid/oversized arguments/results, unknown name and
provider error redaction, audit failure, rate/budget limits, handshake,
version proposal, invalid frames, replay prevention, notification safety,
response schemas, a mocked gated ElevenLabs metadata error, client discovery
tampering and contract/ID mismatch, blocked read/write cleanup, sanitized
child environment, normal child reaping, audit path replacement rejection
and malformed tool-error response rejection. This validates
the local implementation and stdio exchange, not external MCP host conformance,
live ElevenLabs via MCP, vidIQ access, publication, or production quality.

## Channel-scoped audit summary

`contentflow.tooling.audit_summary.summarize_audit(path, channel_id)` reads
one local MCP audit and returns recorded starts, terminal outcomes, starts
without a terminal record and median/maximum recorded elapsed times. A
start without a terminal record has an indeterminate outcome, for example
when the reader observes a live session between writes. The reader rejects
oversized and partial files, mixed session IDs and inconsistent transitions
for the selected channel. It returns counts and timing, with no tool payloads,
raw error messages or events attributed to another channel.

```powershell
.\.venv\Scripts\python.exe -m contentflow.tooling.audit_summary --channel wait-why --audit <local-audit.jsonl>
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_tooling_audit.py -v
```

Denied and exhausted requests may lack channel attribution or an audit record,
so these counts cover recorded channel activity only. Elapsed time is the
dispatcher measurement recorded in the audit. Provider cost is unknown because
the audit does not carry billing or usage data. This is a local operations
reader for an explicitly selected file.

Verification on Windows: 40 targeted tooling tests passed, including five
audit-reader regressions and existing real local stdio exchanges. The reader
CLI reported two successful Wait Why calls and zero starts awaiting a
terminal event from a smoke-test audit (24 ms median, 32 ms maximum, two
samples). No provider calls were made. These elapsed times describe one
offline session.

The first-party client CLI was also executed against the actual Wait Why
catalog: `2025-11-25` handshake, two discovered/queried metadata tools,
`catalog_total: 38`, `preview_total: 32`, `reference_only_total: 6`, bounded
preview selection and `generation_requests: 0`. Its readiness values are
intentionally false due to the sanitized child environment. No external
metadata request, voice generation or other provider API was invoked.

## Next steps / acceptance gates

1. Run interoperability tests with a pinned official MCP SDK and a known local
   host before labeling the transport production-ready. Consider replacing
   the narrow transport with that SDK rather than growing a custom full stack.
2. Verify actual vidIQ/ElevenLabs connector capabilities and permissions;
   register only documented read-only operations first. No connector endpoint
   is guessed and no credentials are requested in this increment.
3. Integrate trusted tool definitions into a LangGraph tool-use node using
   the existing execution policy/request ledger. Keep per-agent tool budgets,
   user approval before consequential or paid operations, and offline fixtures
   as the default tests. Do not expand the v1 effect allowlist until that policy
   and operator approval flow are tested.
4. Add tool-output and untrusted-content evals; measure tool choice accuracy,
   unauthorized call prevention, schema pass rate, latency, audit completeness,
   provider cost and error recovery. Only then add remote transport or deploy.

**Portfolio / Individual Study evidence:** type-driven tool contracts,
capability discovery, protocol negotiation, least privilege, channel
isolation, denial/redaction tests, bounded local execution, reproducible
subprocess integration. This is a practical FDE service adapter foundation,
not evidence of an autonomous production system or a live MCP provider.
