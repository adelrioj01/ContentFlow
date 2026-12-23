# Wait, Why? — reuse and migration inventory

Status: technical inventory from the foundations/agents/evals development branch;
original Don Eustaquio local assets and complete Spanish channel guide unavailable.
No asset files are copied, no names have been applied to local media, and no
publishing account is configured by this record.

## Verified reusable components

| Component | Existing path | Migration |
| --- | --- | --- |
| Channel profile / brief resolution | contentflow/channels.py; schemas/channel-profile.v1.json | New configuration only; retain legacy flows and guide snapshots. |
| General production rules | docs/production-guide.md; skills/create.md; skills/review.md | Reuse cross-channel requirements. |
| Research, idea ranking, script / visual-plan revision | contentflow/agentic/workflow.py; prompts/v2/ | Feed English channel guide into existing graph; no duplicate agent system. |
| Narration / TTS | contentflow/voice.py | Keep ElevenLabs adapter and channel-specific credentials; test original voice in English. |
| Video plan and renderer | src/Root.tsx; src/SocialVideo.tsx; src/types.ts; contentflow/media.py | Reuse 1080x1920/30 FPS composition, scene sequence, spring entrances, background drift, image layers, branding, caption rendering and audio fit. The verified renderer is not a character rig. |
| Media files | contentflow/media.py check_assets; scene.image; music and voiceover fields | Validate local paths; bring approved original art/audio into controlled asset directories after inventory. |
| Paired evals | contentflow/evals/; config/eval-rubric.v1.json; evals/datasets/briefs.v1.jsonl | Keep fixed general benchmark; add a separate versioned English channel dataset and calibrate human/model review before claiming improvements. |
| Technical / sampled-frame checks | contentflow/agentic/artifact.py; contentflow/evals/media.py; contentflow/evals/vision.py | Reuse ffprobe, FFmpeg and sampled-frame diagnostics; they cannot verify all audio, motion, rights or factuality. |
| Observability | contentflow/telemetry.py; contentflow/evals/observability.py | Reuse local traces and opt-in metadata-only Langfuse export. |
| Publication contract | skills/publish.md | Remains deferred; authorized destinations and exact human approval required. |

## Legacy creative inventory — awaiting local source

| Item | Planned action | Status |
| --- | --- | --- |
| Don Eustaquio host design | Keep exact owned character artwork; audience-facing name Professor Eustace | Name proposed; canonical reference sheets not received |
| Jonatan recurring character | Keep original artwork and role if confirmed; name Johnny | Name mentioned in prior script titles; character files/role not verified |
| Other characters and poses | Preserve original IDs; localize names after reviewing complete cast | Unknown |
| Scripts and previous videos | Recover full local text and assets; adapt examples, English humor and facts, not direct reposts | File bytes not accessible |
| Original guide | Translate section by section and reconcile with draft; retain every rule unless explicitly revised | Missing |
| Visual styles, props, sprites, expressions, templates and animation sources | Inventory paths, hashes, formats, character IDs, licenses, and dependencies; reuse exact assets | Missing |
| Sound effects and music | Reuse cleared effects; inventory source/license/attribution, cue names and audio stems | Missing |
| Original voices and any pronunciation settings | Verify authorized IDs privately; test English output; retain if suitable | Missing |

## Migration constraints and gap analysis

- Current verified VideoPlan schema has scene image/background, music and voiceover
  references, but no character-rig, layered sprites or per-scene sound-effect cue
  fields. Do not claim old pop-art or microgame-style renders are portable without
  inspecting their source renderer and asset dependencies.
- For each recovered asset record: stable legacy ID, source path, English display
  name where relevant, SHA-256, license/provenance, format, dimensions/duration,
  dependencies, reuse decision, and required adapter. Keep media out of Git unless
  licensing and storage choices are agreed. Keep API keys and private voice IDs
  out of source control.
- Preserve original binaries under stable internal IDs. Update only audience-facing
  labels/story text; compare a reference render for character fidelity.
- Required acceptance: original guide delivered; translation checked; all cast and
  asset references resolved; authorized voice and handle confirmed; actual rendered
  pilot passes existing checks and manual rights/disclosure/policy review.
- Missing guide and art cannot be reconstructed faithfully from a screenshot or brief
  project memories. The provisional guide must not substitute for the canonical
  source. No live eval, render, publication or automated policy check was executed.

## Suggested local handoff
Supply the original guide Markdown/text and a zip containing only relevant
character art/reference sheets, editable animation/template source, sound cue
manifest and example scripts. Exclude credentials, API keys, unrelated files
and generated media unless specifically needed for comparison. If a folder is
large, start with a file tree plus the guide and character reference sheets.
