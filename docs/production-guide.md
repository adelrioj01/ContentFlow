# ContentFlow production guide v1

## Scope and evidence
This is a consolidated, versioned baseline reconstructed from the project conversation history and the GitHub rendering template. It is not a verbatim copy of any newer local guide. Preserve new changes here after testing; don't silently change existing behavior.

## Instruction hierarchy
This guide applies to every channel. Channel JSON and Markdown in `channels/`
define identity and editorial preferences, not new execution logic. The task brief
can refine topic, objective, audience, tone and duration; fixed branding is owned
by the selected channel. Skills specify how each workflow stage operates. Neither
a channel profile nor a brief can override evidence, rights, validation or approval
requirements. The baseline planner reads this guide, the creation skill, and the selected channel
guide. The optional phase-2 LangGraph workflow loads role-specific skills and prompts
with the same channel guide; see agentic-workflow.md.

## Pipeline
1. Research ideas and preserve evidence for factual claims. Generate multiple angles; rank relevance, hook, originality, payoff and feasibility.
2. Select an angle and create a brief with topic, objective and source notes. Set a channel profile to supply audience, tone, language, duration and brand defaults; record platform requirements as constraints.
3. Draft the script; review hook, clarity, factual support, pacing and retention. Revise on concrete feedback until pass or bounded attempts. The baseline planner generates a single draft; the agentic workflow runs bounded script and visual-plan review loops.
4. Produce continuous speech from the approved script using the channel's ElevenLabs API voice. Approve the take and mark actual phrase, pause and cue times.
5. Plan and animate scenes against that take. Align cuts, movement, captions and effects to its timing. Record provenance for owned or licensed assets.
6. Render 9:16. Inspect the actual output for text clipping, frozen/black frames, sound, caption accuracy and alignment, pacing and narrative coherence. The agentic technical gate checks the actual MP4 streams, dimensions, FPS, duration and decoding. The optional phase-3 diagnostics flag black/frozen/silent intervals and audio peaks; an explicitly enabled sampled-frame judge can inspect visual relevance and text readability. Caption timing is estimated when measured marks are absent; human review remains required for full audiovisual integrity.
7. Revise specific failing scenes or audio; do not weaken the rubric to obtain a pass.
8. Require explicit human approval for the exact artifact and destination before publishing. The current pipeline never publishes.

## Changes and experiments
Each run retains its resolved brief, resulting plan, props and manifest. When a channel is selected, retain the exact profile and guide plus the profile version and guide hash. Track prompt and schema versions; when comparing variants retain the same brief, model and rubric. The guide specifies target behavior; see README for executable functionality.
