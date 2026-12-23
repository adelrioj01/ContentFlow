# ContentFlow agentic workflow v2

The phase-2 workflow is an explicit LangGraph state machine. It uses specialized
model calls, not separate autonomous processes or a fleet of coding agents. The
phase-1 direct planner remains available as a baseline for controlled experiments.

```mermaid
flowchart TD
    B[Resolved brief and channel] --> E[Evidence packet]
    E --> I[Ideas agent]
    I --> R[Ranking agent]
    R --> S[Script writer]
    S --> C[Script critic]
    C -->|Pass| V[Visual planner]
    C -->|Retry available| S
    C -->|Exhausted| X[Blocked]
    V --> Q[Visual-plan critic]
    Q -->|Pass| P[Validated VideoPlan]
    Q -->|Retry available| V
    Q -->|Exhausted| X
    P --> T[Voice and Remotion]
    T --> A[Technical artifact gate]
    A -->|Pass| H[Human review required]
    A -->|Fail| X
```

## Run

Install the dependencies in requirements.txt; configure OPENAI_API_KEY and
CONTENTFLOW_MODEL (a model supporting Chat Completions JSON mode; the optional
web mode additionally needs Responses web-search support). Set per-channel
ElevenLabs voice credentials only when you want audio generation. No API billing
is incurred for --dry-run. Live API calls may incur charges.

```bash
python -m contentflow --brief content/brief.ainsider.example.json --workflow agentic --dry-run
python -m contentflow --brief content/brief.ainsider.example.json --workflow agentic --plan-only
python -m contentflow --brief content/brief.ainsider.example.json --workflow agentic --web-research --plan-only
```

The second command uses supplied source notes; it does not search the internet.
The third explicitly opts into paid web research: it sends topic and objective
to the hosted web search tool and saves cited URLs and titles. A source URL or ID
does not by itself prove a factual claim. The writer lists material claims and the
critic checks evidence; a declared factual claim without any source ID is blocked.
Independent fact-checking and calibrated evaluation remain future work.

To go directly from a brief to voice/render, omit --plan-only. To render a saved
plan after human inspection or recovery:

```bash
python -m contentflow --plan out/jobs/JOB_ID/plan.json --channel ainsider --technical-review
```

## Roles and routes

| Role | Output |
|---|---|
| Evidence collection | User-supplied notes, optional web citations |
| Ideas | 3–5 distinct candidates with evidence IDs |
| Rank | Relevance 30%, hook 25%, payoff 20%, novelty 15%, feasibility 10% |
| Script | Narration, headline, CTA, material claims |
| Script critic | 0–100 score, blockers, concrete revisions |
| Visual planner | Validated VideoPlan preserving the approved narration |
| Visual-plan critic | Review of proposed scenes, not of rendered media |

The application selects the top weighted rank with an ID tie-breaker. A score of
80+ with no blocker advances; otherwise the rejected stage receives its prior
draft and critique. By default each stage receives at most one revision.
Unknown evidence IDs, altered approved narration, hallucinated asset paths,
or malformed drafts fail contract validation. Scores are heuristic model judgments
and are not claims of actual retention, accuracy or platform safety.

## Budgets and recovery

Default maximum: 13 attempted model requests (including failed requests and one
retry on a transient connection, rate or server error), 4,000 output tokens per
request, one script revision and one visual revision. Optional web search requests
at most three hosted tool calls per Responses request. A default success path
uses six model requests, plus one with web research. Configure --max-calls,
--max-output-tokens, --max-script-revisions and --max-visual-revisions before a
run. These limits are not a dollar cap: input tokens, search charges, TTS and render
costs are separate. Usage for failed or interrupted API requests can be unknown.

Every job stores:
- workflow.json: resolved brief, exact prompt text and configuration
- checkpoints.sqlite: local LangGraph state
- usage.sqlite and usage.json: attempted requests, elapsed time, token counts where reported
- planning-report.json: sourced evidence, ranking, drafts, reviews and final state
- plan.json: only available after the creative quality gates pass
- artifact-review.json: technical report if actual rendering is requested

Resume only the creative graph:

```bash
python -m contentflow --resume-job out/jobs/JOB_ID
```

Resume uses the original model, prompt snapshot, limits and persisted request
budget; it does not automatically retry ElevenLabs or Remotion. A terminal
quality rejection is not rerun. A failed stage can be resumed after a transient
provider error. An interrupted external request can have been billed before a
checkpoint was written; the reserved slot is retained, and exact-once billing
is not guaranteed. Use one process per job. SQLite is local; cloud workers will
need shared persistence and job leasing.

## Technical gate and limitations

After Remotion, the deterministic gate inspects the actual MP4 using ffprobe
and FFmpeg: video presence, expected audio stream, 1080x1920 resolution, 30 FPS,
duration tolerance and decode success. A rejected file remains available for
debugging but the job is blocked. A technically valid export is not proof of
visual quality, caption accuracy, factual accuracy, rights compliance or audience
retention. Real multimodal artifact critique, audio silence/loudness analysis,
calibrated benchmarks, MCP adapters and autonomous production repair are later
work. No publication is performed or authorized by this workflow.

Official implementation references:
- https://docs.langchain.com/oss/python/langgraph/persistence
- https://developers.openai.com/api/docs/guides/tools-web-search
