# ContentFlow common production protocol (v1)

Read the [production guide](../production-guide.md), [channel guide](../../channels/README.md), and [shared status](../workstreams/STATUS.md) before starting. The pipeline contracts and approval requirements apply in every mode.

| Mode | Execution | Cost | Status |
|---|---|---|---|
| Assisted | ChatGPT/Codex and local components | Subscription limits and provider credits | Operational |
| Agentic | Python/LangGraph, independent APIs, and local components | Provider tokens and credits | Under validation |
| Creative hybrid | Shared brief and artifacts across both modes | Depends on the selected stages | Documented handoffs |

Use assisted production by default and use the agentic route to validate automation. Confirm authorization before paid requests. Creative hybrid production combines stages locally, with remote inference through configured APIs.

## Production sequence

1. **Script.** Review the channel guide, profile, asset inventory, and related episodes. Propose and rank five original ideas when a topic has not been selected. Confirm the idea and capture the brief, sources, audience, constraints, and mode. Review the hook, factual grounding, humor, clarity, payoff, and channel fit. Approve the exact spoken text.
2. **Audio.** Generate the approved script using the channel voice via the authorized ElevenLabs API. Listen, approve the take, and record its duration and measured phrase, pause, word, and action timings. Keep the approved script, take, and marks together.
3. **Animation.** Build the storyboard, shots, actions, and captions from the approved timing. Reuse authorized assets with documented provenance. Review the animatic with narration. If dialogue changes, approve the revised script and align the animation to the new take.
4. **Final review.** Assemble with Remotion/FFmpeg and local resources where authorized. Review the actual media for legibility, narration, continuity, sound, captions, and format. Log blocked execution and escalate to engineering. Obtain approval of the exact final cut and destination before scheduling or publishing. Preserve rights evidence and required disclosures.
5. **Evidence.** Record the stage owner and mode, tool, version, attempts, model, tokens, estimated versus billed cost, elapsed time, assets, failures, and human intervention when known. Distinguish simulations from production results and hypotheses from measured audience outcomes. Keep credentials, private media, and sensitive logs out of GitHub. Write project records in English.

## Delivery formats

- Deliver vertical editorial previews as WebM/VP8 at 720 × 1280 and 30 fps, preserving duration. Generate the preview directly when supported and optimize for intelligible movement and captions.
- Keep AVI, image sequences, and heavyweight files for justified technical tests, existing evidence, or explicit production needs. Preserve original sources and evidence.
- Use a compatible compressed MP4 for an authorized release export. Keep the preview and release approval records distinct.

## Handoffs

[Assisted](production-assisted.md) and [agentic](production-agentic.md) production share the brief, guides, assets, contracts, and review. For creative hybrid work, assign the mode of each stage before execution and record changes. Preserve failed attempts and identify manual interventions clearly. Keep benchmark arms consistent. Route shared pipeline issues through the [engineering protocol](engineering-development.md).

## Starter prompt

> Produce an original video for CHANNEL in MODE. Read this protocol, the selected mode, the channel guide, and the shared status. Start with five original ideas and rank them. Follow the editorial approvals and authorized budget.
