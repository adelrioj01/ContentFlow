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
For ElevenLabs, set `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` to an authorized voice. Optionally set `ELEVENLABS_MODEL_ID`. Never commit actual credentials.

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
- `prompts/v1/`: versioned planner prompt.
- `config/`: versioned review rubric.
- `docs/production-guide.md`: editorial workflow and review/approval rules.
- `skills/`: adapted strategy, creation, review, publishing and repurposing contracts.
- `schemas/`: exported Pydantic JSON schemas for briefs and video plans.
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

Phase 1 supports continuous narration and scales scene durations to measured audio length. Caption timing is estimated, not word-aligned. The LLM baseline uses provided source notes; it does not independently verify sources or search the web. Review scores, autonomous agent loops, RAG, cloud scheduling and automatic publication are intentionally not implemented yet. See the production guide and skills for target contracts.

The previous branch based on MoneyPrinterTurbo is historical third-party-derived work; the current pipeline uses the existing ContentFlow Remotion implementation.
