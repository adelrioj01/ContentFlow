# Phase 4 — evaluation and cost evidence, parallel increment 007

## Independent silent-cut review packet

New module `contentflow.evals.render_review` and versioned
`config/render-review-rubric.v1.json` prepare exact MP4 copies with neutral
filenames and a coordinator-only mapping. Preparation checks source status and
hash, matching briefs and catalog, technical gate, silent 1080x1920/30fps
metadata, render bytes and digest. A blocked source requires explicit opt-in.
The saved review manifest binds both candidates and the rubric; the summarizer
validates the manifest digest, exact clip hashes, reviewer pseudonym, scores,
timestamps, per-criterion observations, independence/full-playback attestations,
and duplicates. Complete reviewer pairs only enter paired statistics, and a
declared blocker prevents a numerical pass. This does not establish genuine
independence, anonymize the content/embedded metadata, or authorize release.

Actual pilot-006 exports were prepared into
`out/render-reviews/pilot-006-verified/`. The `reviewer/` folder holds the two
private exact copies, neutral manifest and blank rating template; keep
`coordinator-only/` private. No human ratings were fabricated or collected.
The empty rating template correctly returns no scores or paired delta. The
original multiagent rejection remains unchanged.

## Audit of saved ranking experiments

New `contentflow.evals.routing_audit` reconstructs and hashes rank inputs from
real fixed-model/no-web experiments, deduplicates identical inputs, separates
distinct rank inputs from distinct briefs, verifies historical replay hashes
and rank coverage, measures top-1/top-2 agreement and ordered Kendall tau, and
estimates a bounded future sample using the recorded rate policy. It has no
live execution option.

Actual report: `out/routing-audit/pilot-007-final.json`.

| Recorded audit metric | Value |
|---|---:|
| Eligible distinct real rank inputs | 4 |
| Distinct briefs | 1 |
| Verified completed rank replay | 1 |
| Top-1 match | 1/1 |
| Top-2 overlap | 1.0 |
| Kendall tau (deterministic ID tie-break) | 1.0 |
| Mean absolute weighted-score difference | 2.788 |
| Pending distinct replays under prospective $0.20 cap | 3 |
| Pending conservative estimated reservation | USD 0.01876270 |

These are development examples from a single brief, not four independent
cases. The original verified replay (mini -> Luna) cost estimate was USD
0.00134920 vs 0.00801900 and elapsed 9.875 s vs 3.953 s, preserving all four
ranks. No claim of semantic equivalence, quality gain or full-pipeline routing.
Do not repeat the already verified call or activate the experimental routing
policy by default. No new API request was executed.

## Historical per-channel experiment cost reconciliation

New `contentflow.evals.cost_report --channel wait-why` reads live local
experiment metadata only, verifies paired usage/rate estimates against record
files, counts recovery/replay as separate attempts and excludes synthetic
runs. Unknown sums are explicitly null rather than zero. It is not a provider
invoice, account-wide billing meter or complete cost per video. The report
excludes regular operator jobs, TTS, rendering and subscriptions.

Actual local report: `out/phase4-007-cost-inventory-verified.json`.

| Scope | Recorded attempts | Known list-price estimate (USD) |
|---|---:|---:|
| Paired planning (8 arms) | 32 | 0.27963300 |
| Separate visual recovery | 4 | 0.03664500 |
| Single rank replay | 1 | 0.00134920 |
| Total recorded experiment subset | 37 | 0.31762720 |

All ten attributed experiment records have estimates. Not evidence of an
invoice, voice credit charge, production job cost or retention. No new paid
requests or payments were made in this development increment.

## Synthetic regression run

Both existing datasets were executed locally in simulated mode:

| Dataset | Cases | Direct passes | Agentic passes |
|---|---:|---:|---:|
| AInsider (`briefs.v1.jsonl`) | 36 | 36/36 | 36/36 |
| Wait Why (`wait-why.v1.jsonl`) | 4 | 4/4 | 4/4 |

These 80 fixture runs test contracts and wiring only. They are not actual LLM
outputs, costs, latencies, independent judgments or results of observing users.
The full two-dataset checks are now in the existing CI workflow.

## 2026-12-25: three-candidate silent-cut review contract

The existing `render_review` preparation and summary commands now accept
either the established baseline/agentic pair or exactly baseline, agentic
and agentic_routed. The third arm requires live source-arm records (the
current fixture-only three-arm benchmark is explicitly refused), matched
brief and asset inventory, passed silent vertical-render technical records,
and matching source and clip hashes for all arms. The existing rejected
creative candidate opt-in remains necessary. The coordinator randomly
assigns three labels; the reviewer receives only the three cuts, shared
brief, rubric and ratings template, never the source mapping.

The aggregator verifies each result against the manifest and copied cut
hashes. It uses only complete three-candidate ratings from the same
reviewer, reports incomplete triples separately and calculates all three
matched score deltas. Existing pair packets and reporting fields remain
supported. A gate failure or blocker remains visible; neither editorial
ratings nor technical passes authorize publication. Independence is
self-attested; local metadata is trusted, not cryptographically signed.

Eight focused tests passed (six existing pair checks and two new triple
checks). The new tests use temporary mock records and tiny mock bytes;
they check the contract and tamper rejection, not actual media quality.
No live three-arm source or third final MP4 yet exists. No editorial
ratings or provider requests were created. The real stage-v1 pair remains
available for independent editorial assessment; stage-v2 remains blocked
pending authorized egress attribution.
