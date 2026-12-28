# ContentFlow

A local, reproducible short-form video generation pipeline, evolving from a Codex-driven prototype into an independent agentic AI application. Phase 1 separates creative inputs, prompts, validation, voice providers and the existing Remotion renderer.

## Setup

Requirements: Python 3.11+, Bun (or npm), Node.js, FFmpeg/ffprobe and Remotion browser dependencies.

```bash
python -m venv .venv
# Activate .venv using the command for your shell
python -m pip install -r requirements.txt
bun install
```

Set secrets in your shell or a secrets manager (see `.env.example`; it is a template, not automatically loaded).
For a brief, set `OPENAI_API_KEY` and `CONTENTFLOW_MODEL` to an available model that supports JSON mode.
For ElevenLabs, set `ELEVENLABS_API_KEY` and the selected channel's voice environment variable (for AInsider: `ELEVENLABS_AINSIDER_VOICE_ID`). Legacy runs without a channel use `ELEVENLABS_VOICE_ID`. Optionally set `ELEVENLABS_MODEL_ID`. Never commit actual credentials.

## Production by stage

1. **Script.** Approve the exact spoken text and save it as UTF-8 plain text.
2. **Audio.** Generate the approved take from that text with the channel voice.

   ```bash
   python -m contentflow.narration --channel wait-why --approved-script path/to/script.txt --env-file .env
   ```

   Add `--dry-run` to validate the input without synthesis. The command writes
   `out/narration/<id>/narration.json` with the script and audio hashes, measured
   duration, and relative `voiceover` path. Listen to the take and record actual
   phrase and word timings for shots and captions.
3. **Animation.** Build the visual plan from the approved take and timings. Set the
   plan's `voiceover` to the recorded path and use the exact spoken narration in
   `narration`. Put measured word timings in story scenes when available. Render
   with `python -m contentflow --channel wait-why --plan path/to/plan.json --voice-provider existing --technical-review`.
   Review the resulting audiovisual cut before approving export.

For LangGraph production, use the [audio-first workflow](docs/agentic-workflow.md#audio-first-production)
to pause after the script and resume visual planning with an approved take and measured word marks.

## Legacy one-command workflow

Validate inputs without spending API credits or rendering:

```bash
python -m contentflow --plan content/example.json --dry-run
python -m contentflow --brief content/brief.example.json --dry-run
```

Generate a complete video from a brief (one LLM request plus TTS and render):

```bash
python -m contentflow --brief content/brief.example.json
```

Or render an existing plan with ElevenLabs:

```bash
python -m contentflow --plan content/example.json
```

Optional modes:

- `--voice-provider edge`: explicitly use Edge TTS (legacy).
- `--voice-provider existing`: reuse the plan's existing voiceover in `public/`.
- `--voice-provider none`: skip narration for silent technical previews (existing music may still play).
- `--prepare-only`: generate validated props and selected audio without MP4 rendering.
- `--voice-id`, `--model`: override configured provider values.

Each job saves its own plan, props, manifest and (when rendered) video under `out/jobs/<id>/`. Generated audio lives in `public/jobs/<id>/`. Keep that audio directory with the props if re-rendering. Credentials aren't recorded. External API requests may incur charges. The command never publishes anything.

### Optional local-only story preview

For editorial review of a frozen **silent image-layer story** (not a release or
Remotion benchmark), `contentflow.local_preview` composes images with Pillow and
writes a seekable 720x1280 VP8 WebM at 30 fps directly by default, respecting the
user's lightweight preview preference. No AVI intermediate is written. It does
not launch a browser, FFmpeg or other subprocess or contact providers; it checks
the approved script, asset hashes, frame count, timeline, cues and VP8 samples
in-process. Unsupported
layouts, graphics, portrait presentations and audio fail closed. Use the same
existing storyboard/asset pipeline; the output is intentionally distinct from
Remotion. Episode review material stays in the local workspace.

The optional `requirements-preview.txt` describes the Pillow dependency. For
example, from the repository root on Windows, with Pillow already installed:

```powershell
python -m contentflow.local_preview --props path/to/silent-render-props.json --preflight path/to/silent-preflight.json --approved-script path/to/script-v2.json --output-dir out/human-review/new-local-preview --font C:/Windows/Fonts/arialbd.ttf
```

Output directories must be new and under `out/`. Full-resolution MJPEG AVI is
available only with explicit `--format avi` for legacy diagnostics; do not use
it for ordinary preview delivery. Exact typography, shadows and CTA geometry
are approximate. Keep preview review, Remotion technical benchmarks and
production approval separate; final publication uses compatible compressed
output only after the relevant route and editorial gates are authorized.

## Agentic workflow (phase 2)

```bash
python -m contentflow --brief content/brief.ainsider.example.json --workflow agentic --dry-run
python -m contentflow --brief content/brief.ainsider.example.json --workflow agentic --plan-only
```

The optional LangGraph workflow runs research/idea generation, deterministic
ranking, script/review and visual-plan/review loops. It persists checkpoints,
request counts and prompt snapshots per job. Opt in to live web search with
`--web-research`; omit `--plan-only` for voice and render. The original direct
planner remains the default baseline. See [docs/agentic-workflow.md](docs/agentic-workflow.md)
for budget flags, recovery and artifact validation.

## Evaluation and observability (phase 3)

```bash
python -m contentflow.evals run --split all --dry-run
python -m contentflow.evals run --split dev
```

The benchmark uses 36 synthetic briefs, matched baseline/agentic inputs,
deterministic plan metrics, optional paid blind model judgments and a human
review template. Per-run CSV/JSON/Markdown reports distinguish synthetic and
live results, separately track failures, request count, reported tokens and
estimated costs with a supplied rate card. Actual MP4 diagnostics and optional
sampled-frame review are available. Local stage traces and explicit metadata-only
Langfuse export are supported. See [evaluation and observability](docs/evaluation-and-observability.md).

## Channel profiles

Create a short brief using the selected channel's defaults:

```bash
python -m contentflow --brief content/brief.ainsider.example.json --dry-run
python -m contentflow --brief content/brief.ainsider.example.json
```

The example declares `channel_id: ainsider`. Alternatively select a channel with
`--channel ainsider` when using a compatible brief. The profile supplies identity,
audience, language, tone and duration defaults. A brief may override editorial defaults
but not the profile's brand name, tagline or handle. Conflicting channel IDs and
mismatched existing-plan branding fail validation. Legacy briefs and plans with no
channel selection still work unchanged.

The planner reads the general production guide, creation skill and the selected
channel editorial guide. JSON profiles contain settings; Markdown guides contain
editorial rules. Each job stores the selected profile, exact guide and guide hash.
See [channels/README.md](channels/README.md) to add another channel without changing
pipeline code. Per-channel voice selection avoids accidentally reusing another
channel's voice; provide the dedicated environment variable or an explicit override.
This is configuration-based multi-channel support, not tenant isolation or RBAC.

The [Wait, Why? migration](docs/wait-why-migration.md) documents a second channel, local legacy-asset staging and the opt-in story composition. Before any release, run the [shared compliance review](docs/evaluation-and-observability.md#release-review-compliance) on the exact artifact and destination settings.

## Architecture

```text
Brief JSON -> planner (optional LLM) -> Pydantic VideoPlan
                                       |
                          TTS adapter / existing audio
                                       |
                   ffprobe + duration fitting + props JSON
                                       |
                       Remotion (Zod + React/TypeScript)
                                       |
                            MP4 + job manifest
```

- `contentflow/`: Python pipeline, validation and provider adapters.
- `prompts/v1/`: versioned baseline planner prompt.
- `prompts/v2/`: specialized agent prompts; `contentflow/agentic/`: LangGraph workflow, request ledger and artifact checks.
- `config/`: versioned review rubric.
- `docs/production-guide.md`: cross-channel production workflow and review/approval rules.
- `channels/`: versioned channel configurations and editorial guides.
- `skills/`: adapted strategy, creation, review, publishing and repurposing contracts.
- `schemas/`: exported Pydantic JSON schemas for briefs, video plans and channel profiles.
- `src/`: existing Remotion renderer, now accepts configurable branding and per-scene captions.
- `tests/`: offline contract, adapter and pipeline tests.

## Legacy commands

```bash
bun run studio
bun run render
bun run check
```

The original AInsider template (`content/example.json`) remains compatible. New plans must use exact per-scene narration captions if they provide captions; old plans use the existing title/body fallback. Place licensed images and music in `public/images` and `public/music`, reference them in the plan by relative path.

## Tests

For a real render smoke test without any LLM or speech provider charges, use:

```bash
python -m contentflow --plan content/example.json --voice-provider none
```

The host must allow Remotion to run its local rendering server and browser. If necessary, configure `REMOTION_BROWSER_EXECUTABLE` and `REMOTION_CONCURRENCY`.

```bash
python -m unittest discover -s tests -v
bun run check
```

Phase 1 supports continuous narration and scales scene durations to measured audio length. Caption timing is estimated, not word-aligned. The LLM baseline uses provided source notes; it does not independently verify sources or search the web. The optional phase-2 agentic workflow implements bounded creative review loops and heuristic scores. Phase 3 adds the paired evaluation harness, real signal diagnostics and optional sampled-frame review. Phase 4 has preliminary live paired planning and private audiovisual evidence; independent quality judgments, validated retention and full stage-v2 A/B remain outstanding. Phases 5–9 have bounded local foundations; cloud scheduling and automatic publication remain out of scope. See the production guide and skills for target contracts.

The previous branch based on MoneyPrinterTurbo is historical third-party-derived work; the current pipeline uses the existing ContentFlow Remotion implementation.

For the local, no-network configuration check and the phase 4 pilot protocol,
see [Phase 4 real validation](docs/phase4-real-validation.md).

## Project organization

ContentFlow is the shared repository for AInsider and Wait Why. Both channels use the same planning, narration, rendering, and evaluation code. Each channel has its own profile, guide, and episodes.

Read the [workstream index](docs/workstreams/README.md) and [shared status](docs/workstreams/STATUS.md) before starting. Start AInsider work from the [AInsider workstream](docs/workstreams/ainsider.md) and [channel guide](channels/ainsider.md).

## Local engineering increments (phases 4–9)
- [Phase 4: visual staging v2](docs/phase4-visual-composition-007.md) and [evaluation hardening](docs/phase4-evaluation-hardening-007.md): cue-based composition, masked render review, routing replay and cost reconciliation.
- [Phase 5: MCP foundations](docs/phase5-mcp-foundations.md): local allowlisted stdio tool server; no automatic agent tool selection.
- [Phase 6: knowledge foundations](docs/phase6-knowledge-foundations.md): channel-scoped lexical retrieval, optional planning context and retrieval evals.
- [Phase 7: planning container](docs/phase7-local-portability.md): Docker specification only, build not verified.
- [Phase 8: ContentFlow Studio](docs/phase8-local-operations.md): loopback dashboard and channel-scoped operator report.
- [Architecture decisions](docs/architecture-and-decisions.md), [portfolio case study](docs/portfolio-case-study.md), [academic methodology](docs/individual-study-methodology.md).

Local usage without provider generation:
```bash
python -m contentflow.tooling.mcp_client --channel wait-why --max-assets 3
python -m contentflow.knowledge eval --public-only
python -m contentflow.operations --channel wait-why
python -m contentflow.studio --channel wait-why
```
All existing release approvals remain required. These commands do not publish or purchase infrastructure.

## Production and engineering protocols

- [Common production](docs/workflows/production-common.md) covers shared rules, mode selection, and handoffs.
- [Assisted production](docs/workflows/production-assisted.md) uses ChatGPT/Codex and local components.
- [Agentic production](docs/workflows/production-agentic.md) uses Python/LangGraph and independent APIs and remains under validation.
- [Engineering development](docs/workflows/engineering-development.md) covers validation, costs, security, and coordination.

All three editorial modes can run with local production and storage. Deployment is a separate engineering decision.
