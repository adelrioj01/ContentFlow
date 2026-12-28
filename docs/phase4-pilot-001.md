# Live pilot 001 - Wait Why, 2026-12-24

Run ID: 20261224T102404Z-8f97eeaf
Case: wait-why-01 (development, fictional installments); model:
gpt-5.4-mini-2026-03-17. Both arms used the same brief, guide and model,
with web search disabled. No judge, TTS, or render was requested.

| Metric | Baseline | Agentic |
|---|---:|---:|
| Contract pass | No | No |
| Attempted model requests (all successful provider responses) | 1 | 6 |
| Input tokens | 8,716 | 47,533 |
| Output tokens | 752 | 2,872 |
| Wall-clock planning time (seconds) | 5.750 | 30.766 |
| Estimated cost, USD | 0.009921 | 0.04857375 |

Total: 7 requests, 56,249 input tokens, 3,624 output tokens, USD 0.05849475
estimated with uncached list rates. Actual billed amount is unverified.
The agentic arm cost approximately 4.9x and took approximately 5.35x as long;
neither reached a valid plan. This single dev case is not evidence that either
creative approach is better, and retention cannot be inferred.

## Failure analysis from local artifacts

- Baseline: provider returned a response, but the VideoPlan validator raised
  ValidationError. The original validator field errors were not stored, so
  the exact field and cause cannot be recovered from this run's artifacts.
- Agentic: the writer produced two scripts; both critic reviews scored 78
  against the 80 threshold, with no critical blockers. The first review
  requested clearer installment math, faster hook, explicit fictional
  context, and sharper payoff. The second still flagged phrasing, repetition,
  visual specificity, and omission of the no-interest/no-fees qualification
  from spoken narration. The workflow correctly ended at script_review_limit;
  visual attempts were zero.

## Development changes before pilot 002

1. Keep the 80-point gate, no extra agent iterations and no lowered thresholds.
2. Add baseline validation diagnostics (field locations and error types only;
   no raw validation inputs) and at most one schema-only repair using its
   existing two-request ledger, shared with retry attempts.
3. Clarify the exact scene contract and caption concatenation; strengthen
   actionable revision and script-review scoring anchors. The same editorial
   guide and model are retained. The next run is a new development experiment,
   not an unchanged replication or a held-out evaluation.
4. Retain all original pilot output in ignored out/evals and report the failure
   in aggregate. No single result establishes relative quality.

OpenAI metadata authentication was verified by the operator. ElevenLabs
initial voice metadata failed with HTTP 401; operator reports granting Read
permission. Recheck before any audio generation, without replacing the voice.

Re-run the same one-case development command from the Phase 4 runbook once
offline tests pass. Avoid a larger sweep until both arms produce comparable
outputs. No paid calls made during the diagnosis and code changes.
