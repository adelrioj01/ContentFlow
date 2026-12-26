# Phase 4 - deterministic visual asset binding (pilot 006)

Date: 2026-12-24. Scope: Wait Why private silent technical previews. This work
does not replace the human-approved pilot 004 or authorize publication.

## Implementation

- Local catalog resolution uses allowlisted asset IDs and kinds, the channel
  namespace, preview permission, manifest dimensions, and SHA-256/size of both archived
  originals and staged copies. No model-supplied path or reference-only media.
- Eight bounded templates: phone, products, receipts, conversation, calendar,
  ledger, reaction and payoff. Reuse original characters, poses, backgrounds
  and props; preserve narration and captions. The graphic labels derive from
  spoken example values, not from invented prices in visual prose. No audio.
- `visual-beats-v3` is opt-in for Wait Why via `--bind-visuals`: the structured
  visual planner chooses an enum, with contract validation and deterministic
  fallback for older saved plans. The v3 path was exercised with a fake provider,
  not a new live model request. The older workflows are unchanged.
- `creative-plan.json`, `visual-binding.json`, bound `plan.json`, `props.json`
  and per-arm manifests retain provenance. Original planning rejection cannot
  be promoted into an approved candidate via technical preview.
- Python and TypeScript contracts and generated schema are synchronized.
  Remotion renders the typed graphics and source layers. The standard renderer
  can use a job-local TEMP on Windows with Webpack-reserved `!` characters.

## Real local experiment

Source: `out/evals/20261224T113201Z-8f5199c3/wait-why-01` (same brief,
channel and existing fixed-model plans from pilot 005). Baseline succeeded
in planning; agentic was blocked at the creative visual gate. Its last
contract-valid visual was explicitly opted into a private technical preview,
not marked successful or approved. Both arms use the same local catalog hash
`d3bbc063b0add7a75cf4c71a35f61cc43ae4780d3df3eee558da753f02ba4e01`.

Binding results: baseline 5 scenes/5 distinct templates/7 verified assets;
agentic 8 scenes/6 distinct templates/6 verified assets. Both bindings ran in
under one second. Zero additional OpenAI or ElevenLabs generation requests;
no new music or audio. These are actual local executions, not a simulated A/B.

First attempts: `out/render-evals/20261224T114404Z-2d5757fd` failed at
Webpack's handling of TEMP. After the job-local TEMP fix, both arms in
`out/render-evals/20261224T114516Z-bebd756e` reached their last frame but
Remotion's bundled FFmpeg crashed with process code 3221225477. Neither was
counted as a successful MP4. An explicit silent-sequence route retains frame
sequences, checks exact count and contiguous filenames, then encodes using
the installed FFmpeg. No change to the standard voiced rendering path.

Offline verification: 102 tests passed with the local FFmpeg and ffprobe on
PATH; TypeScript typecheck passed. A prior test run without the media tools on
PATH skipped three tests and failed the mocked voice-job test at preflight;
the corrected environment ran all 102 tests successfully.

## Successful paired exports

Run `out/render-evals/20261224T115111Z-abe5cb76` with `--silent-sequence`;
both actual MP4s passed the FFmpeg technical artifact gate, with no audio
stream. Full video decode succeeded for both. Additional FFmpeg blackdetect
(`d=0.15:pix_th=0.10`) and freezedetect (`n=-50dB:d=2`) found no reported
intervals; this is threshold-based, not evidence of good acting or pacing.

| Actual local metric | Baseline | Agentic |
|---|---:|---:|
| Original creative planning | Success | Blocked (78/100 visual critique) |
| Bound scenes | 5 | 8 |
| Unique templates | 5 | 6 |
| Verified source assets | 7 | 6 |
| Binding time (s) | 0.187 | 0.157 |
| Frames | 1,950 | 1,902 |
| Duration (s) | 65.0 | 63.4 |
| Resolution and frame rate | 1080x1920, 30 fps | 1080x1920, 30 fps |
| Render/encode time (s) | 236.906 | 232.968 |
| Whole technical run (s) | 241.062 | 236.719 |
| Bytes | 6,068,866 | 7,879,565 |
| Technical gate | Pass | Pass |

SHA-256 baseline `0003aab10f233d6f9a1924217815013c267a3b5a9098907bb513fe2458b389bc`,
agentic `c66e30c0b72b7333cb7ee934d59f0134affb432f4ff9cde58b7150cdb4a03ccf`.
The legacy source plans have different actual duration; do not treat these
render wall times as normalized quality or speed comparisons. The experiment
adds no provider spend (the historic pair remains USD 0.08228325 estimated).
Artifacts and frame intermediates are local, ignored by Git. No secrets,
private visuals or media binaries included in the repository commit.

Reproduction (from the checkout, with FFmpeg on PATH and staged catalog):

```powershell
.\.venv\Scripts\python.exe -m contentflow.evals.render_pair --case out/evals/20261224T113201Z-8f5199c3/wait-why-01 --asset-source-root ../mi-canal --include-rejected --render --silent-sequence
```

## Limitations and evaluation

These are template-based animatics, not a general scene-action engine. Still
poses can float above furniture; exact props, body contact and acting need
improvement. Numeric graphics may reveal a value before its specific spoken
word within a beat; no word-aligned audio synchronization. No blind quality
ratings, retention measurements, publication, voice evaluation or new live
v3 benchmark is implied by a successful technical export.

Professional evidence: typed structured outputs, verified asset provenance,
multimedia failure isolation, reproducible paired experiments, offline test
coverage and explicit separation of technical and editorial acceptance.

## Non-blind sampled-frame observations

Baseline final MP4 sampled at 0, 6.67, 13.33, 20, 26.67, 33.33, 40,
46.67, 53.33 and 60 s. Visible captions and numeric cards are legible at
360px width. Phone buildup and calendar accumulation show a simple visual
consequence; the product sheet (13–20 s) appears suspended rather than in
the physical room. Johnny's half-body pose appears cut off against the sofa
at 0–6.67 s and 26–33 s; the final two-shot looks static; the 180 total is
shown before it is read in the timed captions. No independently rated hook,
retention, pacing or final narrative quality. These observations identify
specific next fixes rather than a scored A/B win.

Agentic Remotion midpoint frames show greater beat granularity but reuse the
same room and half-body reaction. The script's three purchases and concluding
brick metaphor are represented by generic receipt cards rather than specific
products or bricks; the calendar lists 60 per month and 60 per purchase, but
does not explicitly show the arithmetic `20 + 20 + 20 = 60` as the baseline
does. The visual binding should learn better compositional semantics before
claiming a quality improvement. The preview does not overturn its source
visual critic rejection.
