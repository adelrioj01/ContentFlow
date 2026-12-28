# Phase 8 — ContentFlow Studio

```bash
python -m contentflow.studio --channel wait-why
```

Open [ContentFlow Studio](http://127.0.0.1:8765/) from the local machine. Use
the picker to switch between Wait Why and AInsider. The dashboard reads real
metadata via the same `overview()` function as the JSON CLI. It shows recent
jobs, workflow, last recorded stage, recorded gate and release flags, model
requests, cache hits, and estimated costs where records are complete.
An empty channel gets an explicit empty state. Use `--mcp-audit PATH` at
startup to show counts and latency from a local audit chosen by the operator.
The selected channel also filters the audit.

The MVP uses Python's standard HTTP server and server-rendered HTML so it
shares local dependencies and data validation with the pipeline. It binds to
IPv4 loopback, checks the Host header and serves a single read-only view with
no external assets. It assumes a trusted operator on the local machine.
Episode editing, recovery and approval actions, deeper checkpoints,
benchmarks and RAG management remain future increments.

`python -m contentflow.operations --channel wait-why` reads a bounded set of
metadata from `out/jobs/`. It requires an existing explicit channel and checks
the saved channel profile/version and guide digest, job ID, status and stage.
It does not read other channels' usage records, generated content, provider
credentials, private media or model prompts. It includes local video presence,
recorded technical status, current-guide match, historical release-ready flag,
known LLM request counts and list-price estimates only when complete.

Actual local check on the current checkout: Wait Why had four attributed
normal jobs, three failed at rendering and one completed with a video present
and a recorded technical pass. All four used older saved guide snapshots and
had no complete LLM cost record. The selected AInsider view had zero normal
jobs in this particular `out/jobs/` directory. This does not mean AInsider has
never produced a video: benchmark runs and separately assembled production
artifacts are deliberately excluded. No release authorization is granted.

The operator can correlate this with the separately scoped historical cost
inventory and benchmark reports. Do not combine missing estimates with zero
or conflate recorded technical gates with current artifact validity.

## Minimal channel onboarding

1. Copy the versioned profile/guide templates in `channels/` to one new slug,
   validate brand identity, audience/language, voice environment variable and
   editorial requirements. See `channels/README.md`.
2. Verify asset availability, provenance, scope and owner authorization; stage
   only byte-verified designated preview resources. Keep source media local.
3. Validate a channel-specific brief without credentials or network. Run the
   simulated fixtures for its contracts before spending credits.
4. Configure the approved channel's provider credentials independently. Use
   operator-only permissions for new tools, explicitly scoped knowledge and
   estimated per-job budgets. Record real results separately.
5. Review a private silent preview and obtain approval before narration where
   required by the channel, then review the exact final artifact/destination.

Shared access requires an authentication, authorization and filesystem
partitioning design before exposing operator metadata beyond loopback.
