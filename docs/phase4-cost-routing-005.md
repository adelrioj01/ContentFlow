# Phase 4 - controlled costs and ranking routing (2026-12-24)

## Implementation

- Optional execution-policy JSON selects exact models by role, explicit per-model standard list-price rates, an estimated USD cap per persisted job, and an opt-in job-local exact-response cache. Default remains fixed model and no caching.
- The SQLite ledger migrates old schemas and records model, pre-request reservation, actual-usage list-price estimate, token counts, elapsed time and failure status. An unknown or failed attempt retains the reservation. A missing rate or unknown historical reservation fails closed under a monetary guard; cache hits do not count as paid attempts.
- The guard uses UTF-8 bytes plus framing margin as a conservative input-token estimate and the full configured output cap. It is an estimate, **not** a hard provider billing limit. No web search under the guard, as tool context and extra charges are not bounded; provider discounts, cache-write premiums, taxes, regional and other pricing tiers are not included. Scope is LLM planning only; not ElevenLabs, image generation, render, subscription costs, or a monthly/account-wide limit. Set provider account limits separately.
- Cache stores response content inside the ignored job SQLite only, keyed by model, role, prompt, exact input, schema and output cap; no external cache, no cross-job reuse, no web caching. Invalid JSON and caller-rejected schema responses are not stored. A cache hit is revalidated by the caller; semantic rejection is still possible. Keep cache disabled for independent comparisons.
- Plan CLI: pass --execution-policy config/execution-policy.fixed.v1.json with the pinned mini model and --brief. Policy persists with agentic checkpoints; resume cannot replace it. The fixed example keeps routing and cache disabled. Experimental config routes rank only to GPT-6 Luna; do not make it the default yet.
- Benchmark CLI: --max-arm-usd 0.40 --rate-card config/rates.gpt-5.4-mini.v1.json applies separate estimated limits to baseline and agentic arms. Matching rate card, explicit live mode and no paid judge required. It does not silently apply routing or caching.
- Both planner and writer receive a numeric spoken-word target (not a structural gate). Wait Why visual contract v2 uses at most 16 words per beat rather than 26, with proportional duration hints and explicit action/framing/transitions/CTA safe space; existing v1 checkpoints retain their original contract. No editorial score threshold was lowered.

## Real fixed-model paired development iteration

Run: 20261224T113201Z-8f5199c3; dataset Wait Why v1 dev first case, same brief and guide, same gpt-5.4-mini-2026-03-17, no web, no cache, no routing or independent judge. This is a new development iteration after prompt and segmentation changes, not an unchanged replication. Estimated limit USD 0.40 per arm (USD 0.80 combined preflight guard).

| Metric | Baseline | Agentic |
|---|---:|---:|
| Contract pass | Yes | Blocked by visual review |
| LLM requests | 1 | 8 |
| Input tokens | 7,870 | 69,225 |
| Output tokens | 414 | 5,022 |
| Wall-clock planning (ms) | 3,938 | 48,093 |
| Estimated list-price USD | 0.00776550 | 0.07451775 |
| Narration words | 92 | 125 |
| Estimated WPM at 65 s | 84.9 | 115.4 |
| Internal script critique | N/A | 92/100 |
| Internal visual critique | N/A | 72 then 78/100 |

Baseline contract passes, but WPM warning means editorial pacing is weak. Agentic visual produced eight scenes, but revision remained below 80; no independent paired judgment or actual renders on this pair. A higher internal script score is not a blind quality win. No further full-pipeline paid retries until a substantive structured asset-binding/render design is implemented.

Pair total USD 0.08228325 estimated. Per-role estimates include ideas 0.00953475, rank 0.008019, script 0.00717450, script_review 0.00850050, visual (2) 0.02403075, visual_review (2) 0.01725825.

## Real single-role routing replay

Run: out/routing/20261224T113336Z-eb41ca17. Read-only metadata for both models verified via the local configured key before the replay. The new ranked request used identical source prompt, brief, ideas, evidence, output schema and output cap, changing only the rank model; no cache, no web, no retries. Candidate coverage validated and weighted ordering computed deterministically. Source run remains immutable.

| Metric | Original rank (mini) | Routed rank (Luna) |
|---|---:|---:|
| Selected idea ID | installment-stack | installment-stack |
| Input tokens | 8,322 | 8,322 |
| Output tokens | 395 | 1,034 |
| Latency (ms) | 3,953 | 9,875 |
| Estimated USD | 0.00801900 | 0.00134920 |

Single-call list-price saving 83.17%; latency increased ~2.5x. The selection match is evidence of compatibility on this one input, not general equivalence or production savings. No other roles were routed. Luna alias is not a pinned dated snapshot; reverify rate and availability for future experiments. Keep the existing default for like-for-like benchmark; a bigger controlled rank sample is needed before adoption. Source pricing: https://developers.openai.com/api/docs/models/gpt-6-luna (standard $0.10/M input, $0.50/M output; catalog checked 2026-12-24); existing pinned mini rate card retained. Do not equate these estimates to invoiced charges.

Combined OpenAI list-price estimate across historical pilots, this pair and rank replay: USD 0.31762720. ElevenLabs billing still unverified. No new audio, images, publication, infrastructure or cloud contracts.

## Next step and professional evidence

Make asset binding structured and deterministic: manifest IDs (not invented paths), verified local byte provenance, composition/safe zones, shot-level feasibility and deterministic preview for each arm. Compare independently with same assets and renderer, before any more paid retries. Cost governance, persisted state, reproducible routing experiment and honest negative results demonstrate AI Engineering and FDE discipline.
