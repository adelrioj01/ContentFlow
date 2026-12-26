# Phase 4 - real validation pilot (2026-12-23)

## Audit
- Foundation ref: 34256be87327f87e5793200efab4d19953fd6c30; GitHub Actions reported success, not production validation.
- Wait Why integration ref: 6920fc98df3f158243af848c12059676825a2bb5 (four commits ahead). It includes story assets and the release gate; preserve this branch and untracked episodes.
- On Windows, the original suite had 17 errors and 3 skips without UTF-8 reads and FFmpeg on PATH. With explicit UTF-8 reads and local FFmpeg on PATH, all 69 original tests passed.
- Separate local OpenAI key and model were absent. ElevenLabs key and Wait Why voice setting were present in separate local files. AInsider voice was absent. Presence is not authentication.
- No live requests, paid charges, or publication performed in this audit.

## Configuration (PowerShell, from repo root)
Use the existing ignored .env file. Add OPENAI_API_KEY and CONTENTFLOW_MODEL to it using a local editor; never paste credentials into chat, terminal arguments, logs or Git. Use a model ID available to the API project that supports JSON-object chat completions. The existing parent .env contains the installed ElevenLabs setting; alternatively use the repo file only if populated locally. The first explicit file wins, and existing process environment takes precedence over files. Files accept literal NAME=VALUE (optionally quoted), blank lines and whole-line comments; no interpolation or execution. Only known ContentFlow settings are loaded. The preflight checks presence only, never contacts providers.

    $env:PATH = "$(Resolve-Path ../.tools/ffmpeg/bin);$env:PATH"
    .\.venv\Scripts\python.exe -m contentflow.preflight --channel wait-why --env-file .env --env-file ../.env
    .\.venv\Scripts\python.exe -m unittest discover -s tests -q
    bun run check

Use your own existing FFmpeg path if the above local path does not exist. Keep the approved channel voice; do not silently substitute another voice.

## Pilot protocol
Start with Wait Why dev case wait-why-01, a fictional installment story with known source notes. Same brief, channel guide and generator model for both arms; no web search. Do not enable routing or cache in the first comparison: otherwise the experiment confounds model choice with architecture. Model routing is a subsequent experiment, after measured role-level quality and usage.

    .\.venv\Scripts\python.exe -m contentflow.evals --env-file .env --env-file ../.env run --dataset evals/datasets/wait-why.v1.jsonl --split dev --limit 1 --live --dry-run

This reports a maximum of 15 attempted LLM requests (2 baseline, 13 agentic), or 17 with an independent judge. The default generation cap is 4,000 output tokens per request. These are not USD caps: check live model prices and account credits before authorizing a paid run. The first pilot uses blind human ratings (no paid judge); add a verified rate card with --rate-card if available. Remove --dry-run only with funding and user approval. Record unknown or failed usage as unknown, not zero. Keep the experiment's JSON, CSV, trace, plan files and reviewer ratings locally.

When both plans exist, review anonymized candidates before rendering. Stage cataloged assets and attach verified local paths; story scenes cannot render just from generated text. Render each approved candidate using the same voice, model and settings, with --plan, --channel wait-why and --technical-review. Track chosen assets, human edits/time, spoken characters, actual TTS charges if available, render time and media diagnostics separately for each arm. Do not publish: the release gate and user approval remain required.

Evaluate script quality, hook, coherence, visual storytelling, channel fit, grounding, and potential retention (heuristic; not observed views). Report actual cost from provider billing where available, rate-card estimates otherwise, LLM attempts/latency, narration and render latency, failures, and required human interventions. One pair is a smoke test, not statistically persuasive. Expand to additional fixed briefs only after diagnosing failures and obtaining budget approval.

## Remaining work
- Validate key, model compatibility, provider balance and voice availability.
- Rate card and USD guard, per-role model/cost tracking including judge, TTS and failed attempts.
- Confirm render and visual assets on both real arms, measure actual human intervention and review independently.
- Compare routing strategies after the fixed-model pilot; no infrastructure/cloud changes yet.

This phase demonstrates experimental design, secrets management, cross-platform debugging, reproducibility, observability and customer-specific deployment readiness.

## 2026-12-24: provider configuration update

The first-pilot generator is pinned to gpt-5.4-mini-2026-03-17. Official
standard rates checked 2026-12-24: USD 0.75 per million input tokens and USD
4.50 per million output tokens. See
https://developers.openai.com/api/docs/models/gpt-5.4-mini (model and rate card).
The rate card applies only to this pilot without web search. The output-token
ceiling is 60,000 tokens across 15 attempts (USD 0.27 for output alone); input
tokens, failed-request uncertainty, taxes, and TTS are additional.

Credentials are present locally but metadata authentication has not been
verified in the restricted execution environment (OpenAI APIConnectionError).
Run the following from the user's normal PowerShell, not a sandboxed shell:

    .\.venv\Scripts\python.exe -m contentflow.live_check --channel wait-why --env-file .env --env-file ../.env

This checks read-only model and voice metadata and makes no generation requests.
A restricted API key might permit generation but deny metadata access; a
failed metadata probe is not by itself proof of an invalid credential.
Billing and actual generation remain unverified.

After confirmation and authorization to spend, run the single-pair pilot:

    .\.venv\Scripts\python.exe -m contentflow.evals --env-file .env --env-file ../.env run --dataset evals/datasets/wait-why.v1.jsonl --split dev --limit 1 --live --rate-card config/rates.gpt-5.4-mini.v1.json

This is bounded by request and output-token caps, not a hard USD budget.
Review the report and errors before any retry or TTS.

See [live pilot 001 results and failure analysis](phase4-pilot-001.md).
The next run uses revised prompts and a bounded baseline schema repair. It is
a development iteration; preserve the first result and do not compare it as
an unchanged replication.

See [live pilot 002 results](phase4-pilot-002.md). After the second live run,
the creative draft contract was narrowed and the internal script reviewer
now returns per-criterion evidence and scores. The renderer contract and
human publishing approval are unchanged.

See [pilot 003 and visual-only recovery](phase4-pilot-003.md).
Baseline structural success is not editorial success. The agentic script
gate passed; the visual gate did not. The follow-up reuses the accepted
script with a separate four-request ceiling rather than re-running the
whole paired benchmark.

[Visual recovery 003 results](phase4-visual-recovery-003.md): network direct
access verified, both visual plans structurally valid but critic scored 78
twice. Next decision is human review rather than more autonomous retries.

[Human-assisted visual pilot 004](phase4-visual-pilot-004.md): approved
revised script and actual 60-second silent visual export, technically valid.
Visual approval was then obtained. [Final private pilot 004](phase4-final-pilot-004.md)
records successful direct ElevenLabs synthesis, word alignment and technically
validated final A/V render. This is assisted production, not autonomous success.

[Cost governance and routing pilot 005](phase4-cost-routing-005.md):
optional persisted estimated USD guard, per-role cost, opt-in job-local cache,
shorter visual beats, a fixed-model real A/B and a real isolated rank replay.
The full agentic visual gate remains blocked; routing rank only matched the
selected idea but did not validate full-pipeline equivalence.

[Verified asset binding pilot 006](phase4-visual-binding-006.md): automatic
local asset resolution, bounded visual templates and paired silent rendering
from the already saved real plans without new provider requests. The prior
agentic creative rejection is preserved; technical render is not editorial
approval or evidence of equivalent quality.

## Parallel increment (2026-12-24/25)
See [stage-v2 visual composition](phase4-visual-composition-007.md) and [evaluation hardening](phase4-evaluation-hardening-007.md). The bounded 24.5-second sample passed technical validation; the full paired stage-v2 render and global suite were blocked by an unexpected telemetry egress policy rejection. No bypass or new paid requests. Phase 4 is not closed; preserve the earlier full stage-v1 private evidence and obtain independent editorial reviews before further release decisions.

## 2026-12-25: independent CI verification and interrupted-render hardening

- PR #3 remains open and draft. Its audited head was
  `ab52bb4517bced0294d774f70c59d2ed46629a42`. The local checkout is still
  on `feat/wait-why-channel-v1` at `6920fc9`, with 86 changed/untracked
  entries at audit start; do not switch branches or stage everything.
- [GitHub Actions run 51859691037](https://github.com/adelrioj01/ContentFlow/actions/runs/51859691037)
  succeeded. Job 160331518476 logs report **188 tests run, 187 passed, one
  skipped** (Windows Webpack TEMP compatibility) on Ubuntu. Dependency
  integrity, both simulated benchmark datasets and TypeScript checks were
  successful. This is remote CI evidence for that revision, not a local
  Windows integrated-suite pass or audiovisual validation.
- Offline inspection found 746 JPEG files in the interrupted stage-v2
  baseline directory; no completed MP4, pair summary or agentic result.
  Existing ContentFlow tracing writes local JSONL; the inspected production
  media calls launch Remotion and FFmpeg/ffprobe. The offline test suite also
  launches FFmpeg and the local Python MCP subprocess. No explicit Visual
  Studio telemetry reference was found in the inspected project source.
  These observations do not identify the process responsible for the
  reported HTTPS connection. Read-only access to the Sysmon, DNS Client
  Operational and Security event log inventories was denied with
  UnauthorizedAccessException; no historical connection attribution was
  possible through those logs. No telemetry was sent deliberately, no
  security settings were modified, and the blocked commands were not retried.
- Render-pair reports are now created before execution with both arms
  pending, then atomically checkpointed at binding, rendering and checking.
  Explicit KeyboardInterrupt is recorded as interrupted; a hard process
  termination may leave an in-progress state, never a technical pass.
  The original creative statuses remain separate.
- Media subprocess environment excludes configured OpenAI, ElevenLabs and
  Langfuse variables (case-insensitive prefixes); normal runtime settings
  including proxy configuration are not altered. This is credential
  minimization, not telemetry suppression, an egress sandbox or a claim
  that the security block is resolved. Three new local tests passed with
  mocked subprocesses and an interrupted render; no actual media process
  was started by these tests.
- Offline configuration check: OpenAI key/model, ElevenLabs key and Wait
  Why voice are present; AInsider-specific voice is absent. No live
  authentication or account balance was checked. The known historical
  experiment estimate remains USD 0.3176272, not the available budget or
  actual invoice; no new paid calls in this increment.

Next: obtain approved process-level attribution of the unexpected egress
before rerunning the full Windows pair or integrated suite. Preserve the
incomplete files. In the meantime use the verified stage-v1 review packet
for an independent, blinded editorial assessment; no scores have yet been
collected. Expand live matched experiments to both channels only after
the render path and funding are confirmed. Keep the PR draft.


## 2026-12-25: render egress recovery hold and frame consistency

See [local render recovery runbook](render-egress-recovery.md).
The original connection remains unattributed; the environment does not
provide an available approval mechanism for the rejected operation. The
local incident packet records partial output timestamps, existing runtime
fingerprints and frozen production hashes. The security hold is not lifted.
The authorized sequence requires owner disposition/scoped permission, a
short synthetic diagnostic with accepted security disposition, then explicit
production permission and full technical/editorial gates. No blocked
command was retried and no security settings were modified.

A separate frame-count defect was corrected: positive half-frame rounding
now matches Remotion in silent sequence validation, timed audio alignment
and artifact review. Four focused safety tests passed with subprocesses
mocked, including the 164-frame regression. No new paid request or actual
render was performed; the local integrated suite remains unverified.
