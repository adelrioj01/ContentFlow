# ContentFlow engineering architecture and decision log

## Product boundary

ContentFlow turns a channel-specific brief into a private, reviewable short
video. The operator owns channel identity, assets, preferences, approvals and
the publication decision. The system owns orchestration, typed validation,
resource bindings, execution budgets, reproducible artifacts and diagnostics.
It is a local engineering application in development, not a fully autonomous
production service, nor a hosted multi-tenant SaaS.

```mermaid
flowchart TD
  B[Channel profile + guide + brief] --> C{Execution mode}
  C --> D[Direct baseline planner]
  C --> G[LangGraph ideas / rank / writer-critic / visual-critic]
  D --> V[Typed creative VideoPlan]
  G --> V
  G --> P[(SQLite checkpoints + request ledger)]
  V --> E[Deterministic contract and budget checks]
  E --> A[Verified local asset binding]
  I[(Channel asset manifest + original archive)] --> A
  A --> R[Remotion frames + FFmpeg]
  R --> H[Private silent cut / human editorial review]
  H -->|explicit approval| T[Configured narration + final assembly]
  T --> Q[Technical and human release gates]
  Q -->|separate human authorization| U[External publishing workflow]
  D --> L[(Local JSONL trace and job metadata)]
  G --> L
  R --> L
  L --> M[Paired benchmark, signal diagnostics, operator overview]
```

The diagram expresses the intended gate order for production. The human-assisted
pilot 004 validated narration/final assembly, while the autonomous benchmark
validated only silent technical renders. The existing CLI has legacy paths;
calling it directly is not evidence that every editorial gate was automated.
The publishing workflow is separate; this repository never auto-publishes.

## Current architecture vs bounded extensions

| Boundary | Current implementation / evidence | Not claimed |
|---|---|---|
| Planning | Python/Pydantic, direct baseline and LangGraph with persisted graph state | Agentic quality superiority |
| Execution policy | Fixed baseline, optional per-role model routing, request limits, estimate guard, opt-in job-local exact cache | Provider-enforced monetary ceiling or actual invoice |
| Rendering | Remotion + native FFmpeg, verified asset IDs and silent paired real exports | Autonomous complete video with approved spoken audio |
| Evaluation | Synthetic dev/test cases, live fixed-model planning pilots, independent-rating package and real MP4 technical gate | Paid independent quality ratings or observed retention |
| Tool boundary | Local allowlisted MCP tool subset, channel-scoped validation and metadata-only auditing | General remote MCP host, vidIQ publication or live MCP provider generation |
| Knowledge boundary | Local bounded lexical retrieval from explicit channel sources; citations and development evaluation | General semantic recall, cloud vector DB, cross-channel shared private knowledge |
| Operations | Loopback Studio dashboard and JSON CLI using shared channel-scoped job metadata | Authenticated tenants, scheduling or hosted deployment |
| Portability | Planning-only Dockerfile and strict context allowlist | Built/tested image or cloud infrastructure |

## Decisions and alternatives

### ADR-001 – Keep direct baseline alongside LangGraph

**Decision:** choose orchestration per job, not by defaulting to more agents.
Keep the same brief, guide and model for controlled paired experiments.
**Why:** additional agent calls increase latency and cost, and internal critique
does not establish independent quality. **Alternative:** direct-only model,
which would be cheaper but would not exercise iterative quality gates.
**Revisit:** use a larger set of distinct briefs and blinded rendered reviews.

### ADR-002 – Local media first, hybrid only with evidence

**Decision:** retain licensed/original media and rendering locally. Add worker
interfaces and planning image only when needed. **Why:** preserves production,
avoids unnecessary transfer/storage, and allows existing Remotion/FFmpeg
assets to be reused. **Revisit:** measure concurrency, availability, queue wait,
operator effort and storage/egress; validate autonomous end-to-end first.

### ADR-003 – Typed asset IDs rather than model-supplied file paths

**Decision:** validate channel inventory, original/staged byte hashes and
local-preview scope before binding bounded scene templates. **Why:** prevents
hallucinated references and makes asset provenance reproducible. **Tradeoff:**
finite templates and static source poses constrain expressiveness; add action
capabilities only when an actual story needs them. **Revisit:** measure physical
staging and visual grounding with timestamped video evidence.

### ADR-004 – Distinguish technical, editorial and release decisions

**Decision:** a decodable MP4, a model critic and an independent editor are
three different types of evidence. A failed creative gate must remain visible
even when its technical preview renders. **Why:** prevents a successfully
rendered but poor or unapproved cut from being called production-ready.
**Revisit:** independent ratings, approved script/cut, exact artifact digest,
destination-specific compliance and separate authorization are all needed.

### ADR-005 – Persist execution scope, guard estimated spend, cache carefully

**Decision:** one persisted ledger and model/rate policy per job; no implicit
paid retries, no cache during independent A/B comparisons. Rates are explicit
dated inputs and unknown usage stays unknown. **Why:** enables accountability
and failure recovery. **Tradeoff:** estimate guards are not provider billing
limits; cache hits do not prove semantic quality. **Revisit:** actual invoices,
per-channel budgets and larger routed-model samples.

### ADR-006 – Start with least-privilege local MCP and retrieval

**Decision:** build statically registered tools and explicit local read-only
knowledge sources. No model-controlled paths, credentials, connector endpoints
or remote side effects. **Why:** capabilities and retrieval are useful only
within a well-defined trust boundary. **Tradeoff:** lexical search and a narrow
stdio protocol subset do not cover every host/integration. **Revisit:** add SDK
conformance or embeddings only with a specific measured failure or requirement.

### ADR-007 – Productize a readable operational surface before a dashboard

**Decision:** expose metadata-only channel job summaries and an offline
operator workflow before building a UI or authenticating tenants. **Why:**
production failures, unknown costs, stale guides and unreviewed output should
be observable through a small stable surface. **Revisit:** actual multi-user
requirements, permission model, workflow controls and usability evidence.

**2026-12-27 update:** use a loopback, server-rendered dashboard on the same
overview contract. The first operator workflow is channel selection and
diagnosis of recorded production failures or unavailable costs. This adds a
browser entry point with no package or deployment overhead. Revisit when
operators need to resume jobs or record approvals from the UI.

## Failure isolation and trust boundaries

- Provider failures retain an incomplete or failed ledger entry and consume a
  request/reservation budget; no credential/error payloads in metadata export.
- Contract-invalid and editorially rejected outputs are not silent successes.
- A binding must not read arbitrary model-supplied paths; binary source assets
  are local, not included in repository snapshots or Docker build context.
- Operator views are local channel filters, not authentication or isolation
  against a user with filesystem access. Real shared-tenancy needs explicit
  authorization and data partitioning before deployment.
- New experiments write new job directories. The prior source candidates and
  measurements are retained. The human-reviewed final cut remains independent
  of new experiments and should never be overwritten by them.

See [phase-4 validation](phase4-real-validation.md), [MCP foundations](phase5-mcp-foundations.md),
[knowledge foundations](phase6-knowledge-foundations.md), [local portability](phase7-local-portability.md)
and [shared status](workstreams/STATUS.md) for implementation and real evidence.
