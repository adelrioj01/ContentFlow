# Phase 4 visual composition regression — pilot 007

**2026-12-24 · local silent technical preview, not editorial approval.** The
visual binder is still deterministic, uses the verified Wait Why catalog and
never calls a generation API. This iteration addresses concrete visual
defects in the previous actual clips: a torso looked like a floating body,
the shoes/headphones/hoodie floated above the table, both characters faced the
camera throughout, numbers appeared before their narrated context, and the
agentic final metaphor was illustrated with generic receipts.

## Stage v2 composition

- The existing template names remain compatible with the structured planner;
  only bound render contracts and the realization of those templates change.
  Half-body phone and reaction assets are now intentionally cropped inside
  illustrated portrait insets, not placed as full bodies in the living room.
  A verified right-facing Johnny profile supplies an eyeline in conversations
  and payoffs; totals use paired reaction/explanation portrait insets.
- The room's coordinates are calibrated for 9:16. Stage layers match the
  source aspect ratio: full-body character feet at approximately 0.949 of
  PNG height, table contact at 0.911, product bottoms at 0.960. These anchors
  were measured from the real catalog assets (significant-alpha bounds;
  inspection only). Full bodies and their contact shadows are drawn before
  the foreground table; the product sheet rests at the table's visible top
  surface, rather than at an arbitrary screen height. A sheet of exactly
  three illustrative products is not used for a different/unestablished
  number of purchases. Original source PNGs are unchanged.
- The catalog resolver still checks approved preview purpose, channel path,
  kind, byte size and SHA-256 on both the original and staged files. It now
  also reads the PNG signature/IHDR to verify actual dimensions and checks
  the expected dimensions of calibrated assets. A dimension change requires
  new calibration; replacing same-size artwork still requires a visual
  review. The true pixel alpha/contact planes are not inferred for arbitrary
  unknown assets.
- Calendar and receipt graphics occupy intentional panels. Three visibly
  distinct payment blocks can fall into the stack, while the narrated
  brick metaphor uses a brick-stack graphic in a month panel. The ledger
  uses a prominent single total and clearer large values. A blank numeric
  board stays hidden until its first supported row is revealed.

## Caption-grounded numeric cues

`GraphicLabel.revealAtWord`, `StoryGraphic.countRevealAtWord` and
`StoryLayer.revealAtWord` are optional, backward-compatible one-based indices
validated against the exact scene caption. The renderer uses the same
proportional caption timing as the silent preview; if a future aligned plan
supplies valid `wordTimings`, it uses those starts instead. Once revealed, a
row persists through pauses and subsequent caption words. The plan's
narration and scene captions are preserved verbatim by binding. Existing
plans lacking cues retain their immediate-first-card behavior.

The parser finds numeric values only in spoken text, not the model's creative
title/body. It preserves directly spoken dollar signs or the word dollars,
and does not introduce a currency for unqualified numbers. Directly stated
arithmetic can join the immediately preceding caption when the planner broke
a sentence across scenes: the known examples establish
`20 + 20 + 20 = 60` and `3 × 60 = 180`, rather than merely showing 60 and
180 as disconnected numbers. The equation is only emitted after checking
consistent units and exact decimal arithmetic. A repeated amount in a visual
stack needs explicit spoken repetition evidence. Conflicting amounts do not
produce a derived equation; their spoken content is not silently repaired.
No future scene's multiplicity leaks into an earlier phone/receipt graphic.

This is a deliberately bounded English cue extractor for the pilot's
wordings, not a general financial language interpreter or an audio
alignment/evaluation system. It does not prove that the underlying factual
statement is correct, and visual concepts and quantities still need editorial
approval. Unsupported/general arithmetic is not inferred.

## Real bounded render evidence

Used the already saved creative plans from pilot 006 (`out/render-evals/
20261224T115111Z-abe5cb76`, originating in the same live A/B). Bound each full
plan to keep adjoining-caption context and then selected baseline scenes
1–3 and agentic scenes 4, 5, 6 and 8. This is a deliberately compressed test
montage (3.5 s per scene), **not** a new A/B or a coherent final narration.
The agentic source was creatively blocked; nothing in this montage changes
that result. No new OpenAI/ElevenLabs requests and no voice, music or
publication.

| Actual result | First stage v2 sample | Final stage v2 sample |
| --- | ---: | ---: |
| Duration | 24.5 s | 24.5 s |
| Frames | 735 | 735 |
| Resolution / fps | 1080×1920 / 30 | 1080×1920 / 30 |
| Rendering + encoding wall time | 48.609 s | 47.125 s |
| File bytes | 2,980,873 | 4,093,749 |
| Full technical artifact gate | Pass | Pass |
| Audio stream | Absent | Absent |

Final artifact directory (ignored local outputs):
`out/human-review/pilot-007-stage-v2-final-sample-20261224T164019Z/`.
`sample.mp4` SHA-256:
`82a78408f20cf55edd1ab1cb27d9adff345ae499265bce515276cfc350672339`.
Includes exact `plan.json`, `props.json`, full binding manifests from both
source arms, `sample-manifest.json` mapping source clips and frame ranges,
and `artifact-review.json` with the actual FFmpeg decode gate. The first
sample is retained separately at `out/human-review/
pilot-007-stage-v2-sample-20261224T163351Z/`; it was iterated after visible
inspection for clearer typography, numeric-board entry, eyeline and total
framing. No private media binaries or image reference assets enter Git.

### Inspection of final encoded MP4 (not just layout bounds)

Sampled immediately before and at the deterministic cue frames at 30 fps:

| Zero-based frames | Observed transition |
| --- | --- |
| 117 → 118 | Three-product sheet appears on the actual tabletop at “purchases” |
| 135 → 136 | Per-purchase 60 appears when “each” highlights |
| 166 → 167 | Per-installment 20 appears when “installment” highlights |
| 308 → 309 | Baseline monthly arithmetic appears on “sixty” |
| 328 → 329 | Agentic per-installment 20 appears on “installment” |
| 400 → 401 | First repeated payment block appears at “purchases”; later blocks accumulate |
| 452 → 453 | Agentic monthly arithmetic appears at “month” |
| 570 → 571 | `3 × 60 = 180` appears at “altogether” |
| 689 → 690 | First physical-style brick appears at “bricks”; final frame shows all three |

`inspection-cues-a.jpg`, `inspection-cues-b.jpg`, and `inspection-shots.jpg`
in the final directory contain these extracted frames from the actual MP4.
At 300-pixel preview width, the sampled numbers and caption groups were
readable. The product sheet's bottom now visually contacts the table, whose
front edge occludes the full-body sprites; the torso art is framed to show an
intentional crop. The stack and total are visible in their final states.
This is a non-blind, targeted engineering inspection; no viewer retention,
audio synchronization, independent quality score, or production-ready
editorial acceptance is claimed. Some source pose PNGs retain soft alpha
halos (especially the Professor portrait), the hoodie is an illustrated
display prop rather than a physically simulated garment, and timing and
acting remain limited to cutaway diagrams, sprite placement, small panel
motion and deterministic block entrances. The room still repeats, and there
is no mouth animation, dialogue performance or generalized action/occlusion
engine. Compressed excerpt timing is not a measure of actual narrative pace.

## Verification and further use

- 18 focused offline tests passed (`test_visual_binding.py`), covering
  provenance/tampering, real PNG headers and calibration, geometry/paint
  order, safe cue bounds, legacy compatibility, exact captions, explicit
  currencies, cross-beat formulas and contradictions, grounded counts,
  portrait/profile distinction, and silent-render safeguards.
- TypeScript `tsc --noEmit` passed; `schemas/video-plan.v1.json` matches the
  Pydantic schema exactly.
- To reproduce a full-duration technical comparison using the updated binder
  and existing source plans (no provider calls), use the existing render-pair
  mode with `--include-rejected --render --silent-sequence`; retain the
  original creative statuses. A successful technical run is not an A/B win.
- The current source archive and staged manifest must be available locally.
  Do not substitute unknown artwork, generate a new voice, publish, or
  migrate infrastructure on the strength of this limited sample.

### Full-duration pair status

The subsequent full pair attempt at
`out/render-evals/20261224T164209Z-303d3c59` was stopped by the environment's
auto-review after unexpected Visual Studio telemetry HTTPS egress. The last
observed baseline progress was approximately 746/1950 frames; the MP4 pair
was not completed or technically validated. Do not retry or bypass the
network decision. The completed bounded sample above is the real validation
evidence for stage v2 in this iteration; the earlier stage-v1 pilot 006
remains the only complete paired-render evidence.
