# Evaluation and observability — phase 3

## Research question
Does the LangGraph workflow improve creative plan quality relative to a direct
single-call baseline using the same model, channel, brief and source notes, and
at what time/request/token cost? Do not confuse internal critic scores with an
independent evaluation, or plan quality with actual audience retention.

## Fixed paired benchmark
`evals/datasets/briefs.v1.jsonl` is a synthetic dataset of 36 briefs, divided
into 12 development and 24 test cases over six categories. Each case is executed
by both arms, with a reproducible randomized order. Web search is disabled in
both arms to avoid unequal evidence access. Both use the same generator model
and per-request token limit. The evaluator is blinded to arm labels and presented
with the same brief, evidence notes and anonymized plans in a seeded order.
Compare agentic vs baseline on the fixed test set after selecting settings on
dev. The dataset is not a collection of real published videos and is not
statistically representative of a customer population.

```bash
# Validate dataset and maximum request count without executing
python -m contentflow.evals run --split all --dry-run

# Run the entire offline synthetic integration comparison (zero external calls)
python -m contentflow.evals run --split all

# Explicit paid pilot; configure OPENAI_API_KEY and select supported model IDs
python -m contentflow.evals run --live --split dev --limit 3 --model MODEL_ID --judge-model JUDGE_MODEL_ID

# Held-out test run only after tuning on dev
python -m contentflow.evals run --live --split test --limit 24 --model MODEL_ID --judge-model JUDGE_MODEL_ID --dry-run
```

Live runs require explicit --limit (1–40). Default per-case ceilings are two
baseline attempts, 13 agentic attempts and two independent judge attempts if a
judge is enabled. These are request bounds, not dollar ceilings. Judge calls
are separate from production costs. The simulated mode uses a scripted provider:
its internal pass scores are routing fixtures, not quality scores, and token
usage/cost/independent judge scores are intentionally unavailable. Its latency is
local integration overhead, not model latency.

## Measures and reporting
Deterministic metrics: validated plan contract, exact caption/narration
correspondence, brand consistency, no invented asset paths, planned duration
error, estimated narration WPM and caption density warnings. These estimates
are not measured speech or caption accuracy. Creative review uses a separate
weighted rubric (config/eval-rubric.v1.json): hook 20, clarity 20, payoff 15,
grounding 20, brand fit 10, visual storytelling 15. Blockers override the
80-point pass threshold. The judge estimates consistency with supplied evidence,
not independent fact verification. Optionally select a different model for the
judge; the system does not guarantee independent training or freedom from bias.

Report contract success and failures on all attempts; report paired judgment
differences only when both plans were available and judged. A failed generation
does not disappear from the success-rate denominator or receive an invented
quality score. Missing provider token usage remains unknown; estimated cost
requires a user-supplied rate card for the exact model and complete usage.
No live pricing is hardcoded. Judge, TTS and render costs are excluded from
the generation-arm cost summary.

`out/evals/<run>/` contains experiment config, dataset digest, per-arm prompt
snapshots, usage ledger, plan metrics, anonymized judge inputs/mapping if
requested, results.json, results.csv, summary.json and report.md. The optional
`--rate-card` JSON fields are model, currency (USD), input_per_million,
output_per_million, web_tool_per_call and price_as_of. Estimates are not invoices.

## Blind human review
Give reviewers only the `human-review/` folder and `human-ratings.template.csv`,
not the mapping or generation reports. Reviewers score each candidate on the six
0–100 criteria and note semicolon-separated blockers. Keep reviewer identifiers
pseudonymous. Complete pairs are aggregated independently from model judgments:

```bash
python -m contentflow.evals human-summary --ratings ratings.csv --mapping out/evals/RUN/human-review-mapping.json
```

## Actual MP4 evaluation
Run this on the voice-fitted props rather than the pre-voice plan:

```bash
python -m contentflow.evals inspect-media --video out/jobs/JOB/video.mp4 --plan out/jobs/JOB/props.json
```

The FFmpeg diagnostics detect black segments (0.25s+), freezes (1.5s+),
silence below -45 dB for 0.5s+, and near-full-scale audio peaks. Volumedetect
provides mean/peak dBFS, not LUFS. A black or frozen section may be intentional;
these are review warnings, not automatic claims of unacceptable creative quality.
The original technical gate still checks resolution/FPS/duration/streams and decode.

For **optional paid sampled-frame evaluation**, add
`--vision-model MODEL_ID --frame-count 5` (1–8 frames). The selected API model
must support image input and JSON mode. This sends actual JPEG frames and plan
text to the model. It scores visible relevance, readability and variation only;
it cannot verify audio, unseen frames, motion, exact subtitles, rights or facts.
It does not publish or automatically repair the video.

## Observability
Every CLI job has trace.jsonl (local stage start/end, elapsed time/status) and
usage.json with known per-call token and request metadata for both planners.
Inspect a job:

```bash
python -m contentflow.evals trace --job out/jobs/JOB
```

Optional Langfuse export is **explicit**: install requirements-observability.txt,
set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY and configure the desired endpoint.

```bash
python -m pip install -r requirements-observability.txt
python -m contentflow.evals export-langfuse --job out/jobs/JOB
```

The exporter submits only allowlisted stage/role/usage metadata; no prompt,
script, customer brief, media, API key or filesystem path is exported. Its
observations represent historical metadata transfer: the actual elapsed_ms
values are recorded fields, not live Langfuse span durations. SDK flush does
not prove server acceptance; verify in your own Langfuse workspace. Local traces
remain the authoritative evidence.

CI runs unit and integration tests and an offline two-case benchmark without
secrets, then TypeScript checks. Live credentials, calibrated results, deployed
Langfuse ingestion and actual Remotion-generated artifact evaluation remain
acceptance tasks outside these tests.

Reference: https://langfuse.com/docs/observability/sdk/instrumentation
