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

Use `case_weighted_mean_paired_delta` to compare planning arms across reviewed
briefs. The summary first averages agentic-minus-baseline scores across complete
reviewer pairs for each case and then gives each reviewed case equal weight.
`mean_paired_delta` retains equal weight per complete reviewer pair. Inspect
`case_coverage` and `case_results` alongside either estimate. Coverage uses
all cases in the blind mapping, which contains only pairs that passed the
planning contracts. It can therefore exceed coverage across the original
experiment. A wholly blank rating is unsubmitted. Fill all criteria, reviewer
ID and rationale before summarizing a submitted rating. A complete rating for
only one candidate is tracked as an incomplete reviewer pair. Editorial
blockers continue to override the score for gate decisions. These descriptive
results need independently collected ratings on comparable briefs.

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

## Release review compliance

Creative plan scores and technical media checks cannot establish whether a video may be published. `review-release` evaluates the exact rendered job (`video.mp4` and `props.json`) alongside named human review evidence and explicit destination settings. It writes `release-review.json`, records a `compliance_review` trace stage, and returns exit code 1 unless both the technical and declared-evidence gates pass. It never submits content to a platform.

```bash
python -m contentflow.evals review-release --job out/jobs/JOB --evidence /path/to/evidence.json --destinations /path/to/destinations.json
```

Keep evidence and destination details in controlled local records. Each destination is an object containing `platform` (youtube, instagram or tiktok), `account`, `visibility`, `metadata` (actual title/caption/settings and explicit boolean `ai_label`), and `publish_at` (ISO timestamp with offset, or null). The same exact objects must occur in the approval. Encode all destination-specific settings inside `metadata`.

The evidence object is described by `contentflow/evals/compliance.py` and the synthetic fixture in `tests/test_compliance.py`. Provide the following fields:

| Field | Required evidence |
| --- | --- |
| `artifact_sha256`, `reviewer`, `reviewed_at` | Exact video hash, named reviewer, dated review with timezone. |
| `inventory_complete`, `asset_usage`, `assets` | Attest full inventory; declare visual, voice, music and sound_effect usage explicitly. List assets with ID, kind, rights status (`cleared`, `denied` or `unknown`) and licence/provenance evidence. `path` must equal the render-plan reference for every referenced file. Include embedded/third-party elements, fonts and other material too. |
| `claims_review` | Complete inventory of factual claims; independently verified sources, date and jurisdiction where relevant; explicitly identify fictional assumptions and calculations. If no claim exists, give a reason. |
| `originality` | Original or meaningfully transformed treatment with supporting evidence. Copying is a blocker. |
| `ai_content` | Classify visual, voice and other audio (`none`, `stylized_or_minor`, `realistic_synthetic`, `unknown`); supply review evidence and voice identity when realistic speech is synthetic. |
| `destinations` | Repeat exact destinations plus `platform_review` (status, official sources, review date, evidence and violations with severity) and `ai_disclosure` (required/not_required/unknown, applied and rationale). Review actual metadata and platform settings. |
| `approval` | Explicit creator approval, exact artifact hash, approver, time at/after review and all actual destination objects. |
| `diagnostics_review` | If signal diagnostics flag freeze, silence, black or peaks, record the exact warning names and rationale from review of the rendered file. Failed technical inspection still blocks. |

`block` means a known serious violation, false claim, denied rights, non-original copying, required disclosure not applied, mismatched artifact or failed technical inspection. `review_required` means evidence is unknown/incomplete, settings differ, or approvals/warnings have not been resolved. Both are release stops. A high creative score cannot override them. `pass` indicates the declared evidence and technical checks are complete; the tool always records `publication_authorized: false`. Platform/rights decisions remain the human reviewer's responsibility. Re-run the gate after changing the artifact, metadata, destination or relevant policy.

Policy sources (accessed for this migration; verify again at release):

- YouTube [community/spam policies](https://support.google.com/youtube/answer/2801973), [copyright](https://support.google.com/youtube/answer/2797466), [originality and monetization](https://support.google.com/youtube/answer/1311392), [AI disclosure](https://support.google.com/youtube/answer/14328491).
- Instagram [community guidelines](https://srt.facebook.com/help/instagram/477434105621119/), [copyright](https://www.meta.com/help/policies/2202628709913826/), [AI labeling](https://about.fb.com/news/2024/02/labeling-ai-generated-images-on-facebook-instagram-and-threads/) and [transparency updates](https://about.fb.com/news/2024/04/metas-approach-to-labeling-ai-generated-content-and-manipulated-media/).
- TikTok [community guidelines](https://www.tiktok.com/community-guidelines/en/), [AI-generated content](https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content), [copyrighted sounds](https://support.tiktok.com/en/log-in-troubleshoot/troubleshooting/a-sound-was-removed-from-my-video).

Disclosure rules differ by platform. The gate conservatively requires a label for realistic synthetic audio/visuals where the platform's guidance applies; even fictional art requires a recorded decision. Policies can change, and the gate cannot establish ownership, clearance, factual accuracy or actual platform compliance from unverified declarations. No automated publishing integration exists; the publish skill requires the gate for any future provider or explicitly authorized operator.

## 2026-12-25: three-arm routing wiring benchmark

The existing paired runner has an explicit, fixture-only `--compare-routing`
mode. It uses the same case, resolved brief, prompts, metrics, request
limits and seeded execution order for direct baseline, fixed-model agentic
and rank-routed agentic planning. The fixture records selected synthetic
model labels; only the rank role selects `fixture-routed-rank`, while
every other role selects `fixture`. No provider is contacted, token usage
and cost estimates remain unknown, and no human review packet or judge
score is manufactured. The option rejects live runs and custom providers
before creating any output. Existing paired behavior remains available.

```bash
python -m contentflow.evals run --dataset evals/datasets/briefs.v1.jsonl --split all --compare-routing
python -m contentflow.evals run --dataset evals/datasets/wait-why.v1.jsonl --split all --compare-routing
```

Actual offline regression, 2026-12-25:

| Dataset | Direct | Fixed agentic | Rank-routed agentic |
|---|---:|---:|---:|
| AInsider synthetic briefs (36) | 36/36 | 36/36 | 36/36 |
| Wait Why synthetic briefs (4) | 4/4 | 4/4 | 4/4 |
| Total | 40/40 | 40/40 | 40/40 |

Across 120 simulated plans, 520 fixture ledger entries were checked;
40 rank entries selected the alternate label and none of the remaining
entries used it. No model selections mismatched the expected arm.
Reports (ignored local outputs): `out/evals/three-arm-fixture-briefs-20261225-170632`
and `out/evals/three-arm-fixture-wait-why-20261225-170632`.
Two dedicated tests passed, including live/custom-provider refusal.
These are wiring/contract results, not proof of actual model routing,
editorial quality, cost savings or improved latency.

For a future real three-arm experiment, first expand the isolated rank
replay across distinct briefs and validate rates, model availability and
funding. Preselect matched cases from both channels; keep cache/web
research off, preserve failures and distinguish internal gate metrics from
independent blinded assessments. Extend the existing paired review contract
to three candidates before enabling paid three-arm execution. No new provider
requests, renders or publication are authorized by the fixture result.
