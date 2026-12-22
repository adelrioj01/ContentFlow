# ContentFlow production guide v1

## Scope and evidence
This is a consolidated, versioned baseline reconstructed from the project conversation history and the GitHub rendering template. It is not a verbatim copy of any newer local guide. Preserve new changes here after testing; don't silently change existing behavior.

## Pipeline
1. Research ideas and preserve evidence for factual claims. Generate multiple angles; rank relevance, hook, originality, payoff and feasibility.
2. Select an angle and create a brief with audience, objective, tone, platform, duration, brand and source notes.
3. Draft the script; review hook, clarity, factual support, pacing and retention. Revise on concrete feedback until pass or bounded attempts. The phase-1 planner generates a single draft; the automated loop is phase 2.
4. Plan visually meaningful scene changes, varied styles and movement. For comedy, use diverse, contextually appropriate sound effects. Avoid repetitive template effects, unnecessary pauses and filler.
5. Produce continuous speech with ElevenLabs through its API when configured; preserve the user's chosen voice in environment configuration. No browser automation for synthesis. Use only owned/licensed visual/audio assets, and record provenance.
6. Render 9:16. Inspect the actual output for text clipping, frozen/black frames, sound, caption accuracy and alignment, pacing and narrative coherence. In phase 1 captions are estimated from scene duration; transcription-based word alignment is future work.
7. Revise specific failing scenes or audio; do not weaken the rubric to obtain a pass.
8. Require explicit human approval for the exact artifact and destination before publishing. Phase 1 never publishes.

## Changes and experiments
Each run retains its source, resulting plan, props and manifest. Track prompt and schema versions; when comparing variants retain the same brief, model and rubric. The guide specifies target behavior; see README for executable functionality.
