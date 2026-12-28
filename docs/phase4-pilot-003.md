# Live pilot 003 - Wait Why, 2026-12-24

Run ID: 20261224T104059Z-f88c466f. The same development case and model
were retained. Both API metadata checks verified.

| Metric | Baseline | Agentic |
|---|---:|---:|
| Contract pass | Yes | No |
| Requests | 1 | 7 |
| Input tokens | 7,690 | 58,343 |
| Output tokens | 388 | 3,795 |
| Planning seconds | 4.062 | 34.516 |
| Estimated cost USD | 0.00751350 | 0.06083475 |

Pilot 003 cost estimate USD 0.06834825; cumulative three pilots USD
0.19734975 (not an invoice). No audio, rendered media or publication.
Baseline passed the structural contract but only had 47 spoken words over
planned 65 seconds (43.4 WPM warning); visual direction also conflated
monthly and aggregate total in one scene. Structural success is not
editorial success.

Agentic script passed at 88/100 with no critical blockers; it contained
121 spoken words. Visual attempt 1 was structurally valid but scored 72,
with repetitive ledger compositions and weak visual payoff. The reviewer
also misunderstood full-scene captions as two-word display blocks.
Attempt 2 was rejected by deterministic validation (exact sub-cause was
not recorded in this run). No independent pair judgment was possible.

## Changes and scoped recovery
- For future visual planning, Python segments the approved script into
  ordered beats. The LLM supplies one visual scene per beat ID without
  copying narration, heading or CTA. Python attaches exact words and
  validates the complete plan. Older workflow snapshots keep their
  original contract. Baseline prompt now explicitly targets spoken duration.
- Visual critic distinguishes whole-scene caption text from the renderer's
  1–2-word on-screen caption blocks; script critic receives computed WPM.
- The separate visual recovery CLI reuses the saved critic-passed script
  and previous valid visual draft/review, not the idea/ranking/writing
  stages. It checks the source evidence, preserves source digest and
  stores its own results in ignored out/recovery. Request ceiling four
  inclusive of retries. No automatic publication or generation of TTS.
- This recovery is not a successful autonomous A/B pair; report it as
  a targeted follow-up. Stop if blocked rather than silently weaken
  acceptance. Human approval is still required before producing media.

Dry-run (no API calls):
    python -m contentflow.agentic.recover_visual --source out/evals/20261224T104059Z-f88c466f/wait-why-01/agentic

With explicit approval, add --live and appropriate --env-file and
--rate-card options. The user's local launcher handles this step.
