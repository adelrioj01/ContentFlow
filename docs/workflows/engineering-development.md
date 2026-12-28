# ContentFlow engineering development (v1)

Read the [shared status](../workstreams/STATUS.md), [AI Engineering guide](../workstreams/ai-engineering.md), [architecture decisions](../architecture-and-decisions.md), and [real validation](../phase4-real-validation.md). Work in the shared repository.

## Priorities

- Validate the multi-channel audiovisual system with real videos and controlled comparisons. Measure editorial quality, cost, latency, calls, and human intervention.
- Keep [assisted](production-assisted.md), [agentic](production-agentic.md), and creative hybrid production usable at their verified level.
- Expand MCP, retrieval, operations, and reproducibility where production or evaluation evidence supports the work.
- Evaluate deployment choices separately from editorial production based on security, egress, cost, and reliability. Obtain authorization before contracting infrastructure.

## Method

1. Inspect code, tests, the active branch, and relevant pull requests. Preserve concurrent changes, private episodes, and original assets.
2. Prioritize observed failures and editorial feedback. Reuse components and define acceptance criteria against the existing contracts.
3. Run authorized tools and tests directly. Follow security controls and document blocked actions. Delegate only when authorized.
4. Report reproducible measurements and distinguish simulations from production results. Compare cost estimates with invoices when available and confirm the budget before paid calls.
5. Keep credentials, private media, and sensitive artifacts out of Git. Review diffs and record handoffs, evidence, decisions, risks, and next steps in the shared status.
6. Write project documentation and records in English. Preserve source evidence and the requested language of localized media.

## Starter prompt

> Continue ContentFlow engineering using this protocol and the shared status. Verify local and remote state, prioritize real validation, and resolve authorized blockers while preserving production.
