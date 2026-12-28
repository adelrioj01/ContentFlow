# Advanced Individual Study — proposed experimental methodology

This is an internal research-method design for the ContentFlow project, not an
approved change to any university proposal, a submitted report, or completed
academic evidence. Align the final submission with the instructor-approved
scope and dates separately.

## Research questions

1. Does a bounded multiagent strategy improve independent rendered-video
   quality relative to direct generation under the same channel brief, model,
   guide, inventory and budget constraints?
2. How do model routing, request limits, caching and deterministic validation
   affect cost estimates, elapsed time and reliability? Which results generalize
   across distinct briefs and channels rather than one development example?
3. Can scoped tool interfaces and local knowledge retrieval improve grounding
   and asset selection without exposing unrelated context, media or credentials?

## Experimental design

- **Unit:** a distinct channel brief, not a retry or candidate generated from
  the same brief. Preserve synthetic dev/test split and add independent real
  pilot briefs from both channels only after editorial requirements are fixed.
- **Baseline:** direct planning. **Treatment:** bounded LangGraph using the
  same pinned model and common render settings. Cache off, no separate live
  web research unless explicitly included as a separate experiment because
  it changes context, cost and reproducibility.
- **Development:** debug and tune prompts on dev only. Keep failed sources and
  iterations as development evidence. Do not tune against held-out scores.
- **Holdout:** preregister a small, diverse set of briefs by channel and genre
  before running the final comparison. A target of at least 10 distinct pairs
  per channel is a planning hypothesis, not a completed or powered sample;
  actual size depends on budget and editor time. Do not overstate significance.
- **Blinding:** use neutral filenames, identical review rubric, randomly mapped
  candidates, and separate mapping from raters; ask independent reviewers to
  watch both complete cuts at normal speed and record timestamped evidence.
  A filename-masked packet alone does not guarantee independent review.
- **Technical failures:** report failed/blocked cases alongside success rate.
  Do not drop them silently or assign fabricated quality scores. Rejected
  plans rendered as technical previews remain rejected sources; evaluate such
  previews separately rather than presenting them as autonomous success.
- **Cost:** track attempted model calls, known tokens, list-price estimate and
  actual invoice/credits when obtainable. Record TTS and renderer time, human
  corrections and interventions separately. Unknown costs are not zero.
- **Analysis:** report paired score differences, complete-pair denominator,
  pass/fail rates and median latency with distribution and limitations. With
  adequate independent cases, estimate uncertainty by resampling cases rather
  than individual agent calls. Avoid claims of measured retention without
  actual authorized post-publication analytics.

## Knowledge/tools study

Begin with a developer-labeled retrieval set: source-level and chunk-level
relevance, citation verification, channel-isolation negatives, and explicit
no-result cases. Keep a holdout query set before tuning synonyms or adding
semantic embeddings. Measure retrieval recall/precision and latency with the
same corpus, then evaluate its impact on creative output separately. The
initial local BM25 retrieval result is development evidence, not proof of
general retrieval quality. Tool transport tests and mocked provider adapters
do not establish live remote interoperability.

For blinded planning review, use the brief as the unit of analysis. Report
eligible and rated cases, average paired reviewer effects within each brief,
then give each rated brief equal weight. Retain the reviewer-level summary
as a diagnostic. Report missing ratings and pair coverage before interpreting
the mean. The [operator retrieval set](phase6-knowledge-foundations.md) is a
frozen developer-authored set. Its precision is based on explicit labels and
may undercount useful unlabeled results. Reserve held-out claims for queries
and labels collected independently of model tuning.

## Learning outcome evidence

| Area | Evidence to retain |
|---|---|
| Modular software engineering | Versioned contracts, CLI, regression tests, CI and ADRs |
| Agentic AI | LangGraph state, bounded loops, failure recovery and fixed baseline |
| Evaluation and observability | Paired reports, technical and blinded editorial scores, trace metadata |
| Retrieval/tool integration | Citation-bearing corpus, explicit tool permissions, offline evaluation and genuine local MCP protocol smoke |
| Deployment literacy | Local planning image specification, reproducibility constraints; cloud only if supported by experiment |
| Responsible application engineering | Secret isolation, provenance, source preservation, unknown cost treatment, human release authorization |

Related: [portfolio case study](portfolio-case-study.md), [architecture and decisions](architecture-and-decisions.md),
[phase-4 evaluation hardening](phase4-evaluation-hardening-007.md) and [shared status](workstreams/STATUS.md).
