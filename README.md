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

## One-command workflow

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
bun run voice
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

## Organización del proyecto

Consulta [las seis líneas de trabajo](docs/workstreams/README.md) y el
[estado compartido](docs/workstreams/STATUS.md) antes de iniciar trabajo en
una conversación de ContentFlow. Todas las líneas usan este repositorio y
las mismas guías, sin duplicar la arquitectura.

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

## Protocolos de producción e ingeniería

- [Producción común](docs/workflows/production-common.md): reglas compartidas, elección de modo y handoffs híbridos creativos.
- [Modo asistido](docs/workflows/production-assisted.md): ChatGPT/Codex y componentes locales.
- [Modo autónomo](docs/workflows/production-agentic.md): Python/LangGraph y APIs independientes, todavía en validación.
- [Desarrollo de ingeniería](docs/workflows/engineering-development.md): roadmap, evidencia, costes, seguridad y coordinación.

El modo de producción es independiente del despliegue. Los tres modos pueden usar la producción local; el modo híbrido creativo no implica desplegar infraestructura cloud.
