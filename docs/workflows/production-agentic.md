# ContentFlow agentic production (v1)

Read the [common protocol](production-common.md), [LangGraph workflow](../agentic-workflow.md), [real validation](../phase4-real-validation.md), [evaluation guide](../evaluation-and-observability.md), [knowledge foundation](../phase6-knowledge-foundations.md), and shared status.

## Planning and execution

- Check the configured OpenAI and ElevenLabs credentials, model, channel voice, and local tools without displaying credential values. Check the run budget and caps per model, role, and revision before calls.
- Use sourced research, ranked ideas, the script writer and critic, and the visual planner and critic. Supply external research explicitly where discovery is unavailable. Retrieval is optional and channel-scoped. Preserve factual sources separately from historical reference context.
- Preserve the brief, guides, prompt versions, policies, checkpoints, editorial decisions, and artifacts. Obtain required human approvals.
- Start production with `--audio-first --plan-only`. Approve the exported script, record it, and submit the approved take and measured word marks with `--resume-job --approved-audio`. Plan animation on that timeline. Render with the existing take where authorized. Check the actual MP4 streams, dimensions, decoding, and editorial quality. Record failures and security holds. [Commands and approval format](../agentic-workflow.md#audio-first-production)
- Record calls, failures, replays, tokens, model, estimated cost under versioned rates, latency, iterations, quality, human intervention, and approval state. Record separate provider, narration, and render charges when available.

## Comparisons

Use the same brief, guide, sources, and constraints across benchmark arms. Control routing, cache, and budget. Record manual fixes and any workflow changes. Prefer blinded, matched comparisons. Treat synthetic tests and judge scores as evidence for their specific scope. In hybrid production, hand off artifacts and failures with the method identified.

## Starter prompt

> Produce an original Wait Why video in agentic mode. Follow the common and agentic protocols. Verify availability and budget, start with ideas and ranking, keep evidence, and wait for approval before narration and publication.
