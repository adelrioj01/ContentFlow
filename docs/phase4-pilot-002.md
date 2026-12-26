# Live pilot 002 - Wait Why, 2026-12-24

Run ID: 20261224T103224Z-05e61a06. Same development brief and generator
model as pilot 001, with revised prompts and schema-only retry. Both OpenAI
model metadata and ElevenLabs voice metadata verified. TTS was not attempted.

| Metric | Baseline | Agentic |
|---|---:|---:|
| Contract pass | No | No |
| Requests | 2 | 6 |
| Input tokens | 18,824 | 47,879 |
| Output tokens | 1,840 | 2,711 |
| Planning seconds | 15.328 | 29.093 |
| Estimated cost USD | 0.022398 | 0.04810875 |

Pilot 002 total USD 0.07050675; cumulative 001–002 estimated USD 0.12900150.
These are list-price estimates, not verified invoices.

## Root cause and changes
- Baseline first attempt returned six nonconforming captionWords literal
  values. Second attempt had six scene-level value errors; exact validator
  messages were not retained, so the precise second cause is unknown.
- Agentic rejected both scripts at 78/100 without critical blockers.
  The revised second script explicitly stated simultaneous purchases,
  20+20+20 per month, 60 each month and 180 over three months. Some
  feedback still repeated resolved ambiguity. No visual attempt was made.
- Both arms now use CreativePlanDraft, a strict, small model-facing schema
  with title/body/duration/accent/caption per scene. No renderer-specific
  fields or duplicate narration. Deterministic assembly supplies branding,
  combines captions, and sets Wait Why story layout with two-word caption
  blocks. Existing VideoPlan inputs/render contracts remain unchanged.
  Pydantic continues to validate colors, bounds, and asset restrictions.
- ScriptAssessment provides six criterion scores and evidence. Code
  computes the weighted score (hook 15, clarity 20, grounding 25, pacing 15,
  payoff 15, brand fit 10). Threshold 80 and all blocker rules unchanged.
  Legacy saved workflows retain their original contract on resume.
- This is a new development iteration with changed generation and review
  contracts, not an unchanged replication; preserve the original outputs.
  No conclusion about quality advantage or audience retention is warranted.

Next: one paid third pilot only. Stop and inspect if it still fails; do not
increase the call budget or lower the threshold to manufacture a success.
If the critic remains the sole blocker, introduce an explicit human-review
path, separate from autonomous benchmark acceptance.
