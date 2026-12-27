# ContentFlow — AI Engineering and Forward Deployed Engineering case study

## Problem and product context

The original content production workflow depended on manual orchestration and
an existing animation/asset library. It served two distinct editorial patterns:
technology explanations (AInsider) and English storytelling using original
recurring characters (Wait Why). The engineering challenge is to reduce
repetitive work **without** changing the character identity, approving weak
content automatically, or increasing infrastructure cost before it is justified.

## Solution

- Versioned channel profiles, guides, creative briefs and video-plan contracts.
- A direct LLM baseline and optional LangGraph research/idea, ranking,
  writer-critic and visual-critic workflow; persisted state and budgets.
- Verified local multimodal asset binding and deterministic rendering with
  Remotion and FFmpeg. Existing creative assets remain local and reusable.
- A structured evaluation harness, real media checks, trace metadata and a
  separate private editorial comparison package. Source failures are preserved.
- Bounded tool and knowledge foundations for future tool-augmented planning,
  channel-specific retrieval and operational control.

## Evidence from real experiments (not fixture results)

One recorded fixed-model live paired case (pilot 005, same brief and guide):

| Metric | Direct baseline | Multiagent |
|---|---:|---:|
| Model requests | 1 | 8 |
| Planning wall-clock (s) | 3.938 | 48.093 |
| Estimated OpenAI list-price USD | 0.00776550 | 0.07451775 |
| Planning result | Contract pass, pacing warning | Rejected by visual gate (78/100 on revision) |
| Silent rendered artifact from saved candidate (pilot 006) | 65.0 s, technical pass | 63.4 s, technical pass as rejected-candidate preview |
| Render/encode wall-clock (s, pilot 006) | 236.906 | 232.968 |

The pair demonstrates a real quality/cost/latency trade-off, not an agentic
quality win. The development iterations use the same brief; they do not form
a statistically independent set. The durations differ, and render times are
not normalized. No independent paired editorial ratings or observed retention
are available. The [full pilot report](phase4-cost-routing-005.md) and
[render report](phase4-visual-binding-006.md) document negative outcomes.

The separate human-assisted pilot 004 validated one real ElevenLabs narration
and 59.1-second private final video with technical verification. It did not
validate autonomous end-to-end success. The voice charge remains unknown.

## AI Engineering skills demonstrated

| Skill | Evidence |
|---|---|
| LLM application engineering | Structured Pydantic/TypeScript outputs and versioned prompts |
| Agent orchestration | Bounded LangGraph transitions, checkpoints, request ledger, critic loops |
| Evaluation engineering | Matched A/B setup, dev/test fixtures, technical MP4 gate, blind review packet and separate metrics |
| Cost/reliability engineering | Per-role model policy, estimated budget reservation, cache, failure trace and reproducible replay |
| Multimodal systems | Asset provenance, scene templates, actual FFmpeg decode and renderer failure recovery |
| Tool/knowledge augmentation | Optional scoped tool contracts and local citation-bearing retrieval |

## Forward Deployed Engineering skills demonstrated

- Translate existing editorial production practices into executable channel
  profile, asset and approval requirements without replacing the active workflow.
- Preserve original assets and adapt the English channel rather than starting
  with an expensive new generative-video stack.
- Identify real local operational constraints (Windows temporary-directory
  handling, FFmpeg failures, API keys, voice authorization) and document fixes.
- Design an operator-facing handoff: reproducible commands, private artifacts,
  explicit human decisions and metadata-only status/cost overview.
- Choose phased adoption and measurable success criteria instead of promising
  automatic publication, cloud scalability or improved business outcomes.

## Reproducible, no-cost demo

1. Validate an example brief with `python -m contentflow --brief content/brief.wait-why.example.json --dry-run`.
2. Run the synthetic wiring benchmark with `python -m contentflow.evals run --dataset evals/datasets/wait-why.v1.jsonl --split dev --limit 1`.
3. Inspect the resulting JSON, CSV and trace metadata. No `--live` flag, API
   keys or paid model calls are needed for steps 1–3.
4. If the private original archive and prior real render exist locally, review
   the silent technical render and inspect its verified artifact digest. Do not
   claim the synthetic run produced the private video or share private media.
5. Demonstrate local tool/knowledge interfaces separately with their documented
   smoke commands. Distinguish transport and retrieval tests from real provider
   integration or autonomous model tool selection.

6. Open [ContentFlow Studio](phase8-local-operations.md), switch channels and
   walk through a recorded failure or empty channel. Explain how missing
   usage affects the cost total. This demonstrates operator onboarding and
   triage. Time to locate the failed stage and operator actions per recovery
   are candidate usability metrics. Neither has been measured.

## Next milestone

Demonstrate end-to-end autonomous quality on diverse briefs with budgeted real
API calls, blinded human video ratings, actual usage and intervention tracking.
Only then consider deployment, independent users and business outcome metrics.

Architecture/ADRs: [architecture-and-decisions.md](architecture-and-decisions.md).
Current internal evidence: [status](workstreams/STATUS.md).
