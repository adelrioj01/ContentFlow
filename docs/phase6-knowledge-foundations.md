# Phase 6 — local knowledge retrieval foundation

## Scope and design decision

ContentFlow now has an optional, read-only retrieval layer. The current corpus
is small and metadata/text is already local, so an in-memory BM25 lexical
index is sufficient to test retrieval before introducing a vector database,
paid embeddings, a cloud service or another dependency. The index is built
fresh on demand. A small explicit editorial Spanish→English query glossary
and a separate Wait Why legacy asset-name alias table improve cross-language
recall; these are deterministic search hints, not semantic embeddings or
automatic translation.

The current prompt-based workflow and authoritative channel guide remain
unchanged. Retrieval never authorizes rendering or release, and old script
claims and reviewer scores are historical examples, not current facts or
approval. No generation, paid model calls, media materialization or publishing
was performed by this module or its evaluations.

## Allowed sources and provenance

One explicit channel slug is required. There is no global or cross-channel
search. `contentflow.knowledge.sources.build_corpus` only reads:

| Source | Projection |
|---|---|
| `channels/<id>.json` | Validated channel-specific editorial profile fields only, excluding account handle and provider settings |
| `channels/<id>.md` | Markdown text and headings, excluding fenced code, operational publishing sections and credential-bearing lines |
| `channels/<id>.assets.json` | Manifest metadata only: stable ID, kind, purpose, rights status, relative path, declared asset digest and dimensions, source provenance |
| `content/episodes/<id>/<number-slug>/script.md` | Historical script when its version header explicitly records user approval (not a current approval check) |
| Same episode, `work/loop-produccion.md` | Curated editorial corrections/critique blocks only, never raw provider logs, work artifacts or release status |

Local production notes may contain provider IDs and voice/account
details. The projection deliberately does not collect those fields. Arbitrary
files, `.env`, hidden paths, `out`, unapproved scripts, media bytes, transport
chunks, other channels and external URLs are not indexed. Markdown links are
not followed. Each source is limited to 256 KiB UTF-8, each channel to 200
episode folders and 12,000 chunks of at most 1,000 excerpt characters. Paths
are checked for traversal and links/junctions under the repository root;
profile and manifest channel IDs must match their file names, and preview
asset paths must stay in the channel namespace. The asset search can filter
manifest `local_preview` versus `reference_only`; it does not verify binary
availability or rights. Use the existing asset verifier and release gate for
those decisions.

Each chunk carries the channel, repository-relative source path, SHA-256 of
the exact original file bytes, a Markdown line range (with a part suffix for
long lines) or JSON pointer, and a content-addressed chunk ID. The corpus
fingerprint covers source versions, chunk IDs and skipped sources. A future
consumer can freeze exact results rather than silently consult a newer guide.

This is local configuration isolation, **not tenant authentication**. The
known credential markers, URLs, common key patterns, fenced code and private
key blocks are excluded defensively, and credential-seeking queries return
no results. This is not a comprehensive secret scanner or protection against
a malicious process that can alter the local repository/filesystem. The source
allowlist is primary. Do not put secret values in editorial documents or
commit local generated context artifacts.

## Reproduce locally (free/offline)

From the integrated checkout, using the existing Python environment:

```powershell
.\.venv\Scripts\python.exe -m contentflow.knowledge inspect --channel wait-why
.\.venv\Scripts\python.exe -m contentflow.knowledge search --channel wait-why --kind asset --local-preview-only --query "Johnny side profile" --top-k 3
.\.venv\Scripts\python.exe -m contentflow.knowledge search --channel wait-why --kind feedback --query "editorial feedback" --top-k 3
.\.venv\Scripts\python.exe -m contentflow.knowledge context --channel wait-why --query "payment calendar" --max-chars 4000
.\.venv\Scripts\python.exe -m contentflow.knowledge eval --public-only
.\.venv\Scripts\python.exe -m contentflow.knowledge eval
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_knowledge.py -v
```

`inspect` outputs counts/hashes, not raw content. `search` returns bounded
ranked source chunks with citations, and `context` builds a bounded JSON
reference-data packet (character limit of compact JSON; complete records,
not an LLM token estimator). Top-k is 1–20. Queries and results are not logged
or sent to another provider. Public-only builds from the portable profiles,
guides and catalog; the full evaluation additionally requires the user's
local episode text. Missing gold-source labels fail loudly rather than
being counted as a pass. Raw episode files are not included in the repository
change.

## Actual local retrieval measurements (2026-12-24)

Dataset: 27 developer-authored cases in a local-only dataset; the 21 public-only cases are versioned in `evals/datasets/knowledge.v1.jsonl`. Evaluation ran
against the real current approved/local source material. Gold targets are
explicit source/locator, asset ID or content selectors. This is a small
targeted regression dataset, not a held-out, independent quality assessment.
It includes cross-channel asset isolation, no-match and credential-query
negatives, several Spanish-to-English retrieval queries, and localized
historical script/correction questions. Multiple gold groups on some cases
measure labeled-group recall rather than treating every retrieved chunk as an
independent ground truth.

| Actual corpus | Sources | Chunks |
|---|---:|---:|
| AInsider | 2 | 13 |
| Wait Why, portable only | 3 | 85 |
| Wait Why, including approved local history | 5 | 103 |

Wait Why full counts: profile 8, guide 39, asset manifest metadata 38,
historical script 8 and editorial feedback 10. Recorded full corpus SHA-256 (local evidence, not a portable corpus):
`dfbe3cbf4f13c610e57aec0adfcfc380e3c953ec6a4fd00af81dabb67032c687`.
AInsider corpus SHA-256:
`0cedc85119cec177dcaaec2e0143129b8158831f2813cac03dc00dcaf53bb7e6`.

| Metric (k=5) | Portable only | Including local history |
|---|---:|---:|
| Positive cases | 18 | 24 |
| Negative cases | 3 | 3 |
| Cases passed | 21/21 | 27/27 |
| Hit@1 / Hit@5 | 100% / 100% | 100% / 100% |
| Mean reciprocal rank@5 | 1.0 | 1.0 |
| Mean labeled-group Recall@5 | 100% | 100% |
| Empty-result negative pass rate | 100% | 100% |
| Mean query time (one local run) | 0.305 ms | 0.268 ms |
| Provider generation requests | 0 | 0 |

The initial lexical-only development run passed 25/27. The Spanish query
about facts/hypotheses/future scenarios missed the English AInsider guide;
the credential-query negative returned irrelevant editorial chunks, not
credentials. The explicit bilingual glossary and fail-closed credential query
guard addressed both, and the same development dataset then passed 27/27.
The result is therefore development/regression evidence, not proof of unseen
semantic retrieval quality. No new corpus was tuned to fake a score. The original datasets with local-history labels remain in ignored `out/private-knowledge.v1.jsonl` and `out/private-knowledge.challenge.v1.jsonl`; do not commit them. The full
and portable JSON reports are saved locally under ignored `out/phase6-knowledge-eval-all.json`
and `out/phase6-knowledge-eval-public.json`. Thirteen dedicated offline retrieval
tests passed, including path/isolation, secret projection, stable provenance,
metadata-only assets, budgeted context, missing gold labels and portable corpus
regression.

## Next steps / gaps

- Evaluate retrieval on more independently labeled episodes and actual user
  queries, including difficult paraphrases, script similarity/novelty, and
  negative/out-of-distribution examples. Old scripts must not be used to
  reconstruct or fabricate new facts. Retrieval relevance is not editorial
  quality, factual accuracy or permission.
- Curate a richer versioned source of human feedback rather than indexing
  arbitrary production logs. Add structured approval/reference metadata only
  when the source-of-truth contract is defined.
- Integrate a bounded, frozen reference packet into opt-in planning, then
  compare with/without retrieval using the same brief, guide and model. Keep the
  original generation/release gates. Scale to persistent storage or embeddings
  only if a larger measured corpus shows that lexical recall is insufficient.

## Additional opt-in planning integration and challenge test
The frozen bounded reference packet is now optionally available via `--retrieve-knowledge` on explicit agentic brief, plan-only runs. The default/resume workflow does not retrieve. Ten focused offline planning tests exercise fake-provider integration and bounded provenance. No live generation with retrieval has been performed.

A separate developer-authored ten-case paraphrase challenge (local-history scope, top-k 5) scored **6/10 passed**, Hit@1 20%, Hit@5 70%, mean labeled-group recall 65%, MRR@5 0.37. These results (local `out/phase6-knowledge-challenge.json`) reveal much weaker generalization than the tuned development set. The challenge is not an independent external evaluation. Do not claim production-semantic retrieval quality or tune against the challenge and then call it held out.

The versioned eight-case public-only challenge was rerun after excluding local history labels: **4/8 passed**, Hit@1 25%, Hit@5 62.5%, mean labeled-group recall 56.25%, MRR@5 0.396. The exit code was 1 (the challenge did not pass). This intentionally remains an evaluation, not a blocking CI test.

## 2026-12-25: ranking-depth diagnostics

The new `diagnose-depth` command evaluates each case once at maximum k=20
and derives the nested ranking prefixes at k=1,3,5,10,20. It reports exact
case coverage, labeled-group recall, reciprocal rank, negative failures,
per-channel breakdown and groups missing within the maximum depth. It
does not modify the index, query aliases, prompt context or generation
defaults; its exit status is descriptive, not an acceptance gate.

```bash
python -m contentflow.knowledge diagnose-depth --dataset evals/datasets/knowledge.challenge.v1.jsonl --public-only
```

Actual existing public challenge results (eight developer-authored cases):

| k | Complete cases | Mean labeled-group recall | AInsider (2) | Wait Why (6) |
|---:|---:|---:|---:|---:|
| 1 | 1/8 | 18.75% | 0/2 | 1/6 |
| 3 | 3/8 | 50% | 0/2 | 3/6 |
| 5 | 4/8 | 56.25% | 0/2 | 4/6 |
| 10 | 5/8 | 68.75% | 0/2 | 5/6 |
| 20 | 5/8 | 68.75% | 0/2 | 5/6 |

Three gold groups were not retrieved within k=20 (both AInsider viewer
promise cases and the Wait Why protagonist-expression asset case).
Increasing context alone does not resolve them. This is a descriptive
diagnostic, not a claim that the relevant terms never match or that a
vector index would solve the cases. Keep k=5 as the existing default;
investigate paraphrasing and asset descriptors, then evaluate any change
on new independently labeled queries as well as regressions. The existing
development set still passes 21/21. Two focused diagnostic tests passed.
Local report: `out/knowledge-depth-public-20261225-170746.json`.
Zero provider calls; no embedding storage, no retrieval tuning and no
live RAG-generation quality claim.

## 2026-12-25: explicit experimental lexical expansion

An opt-in evaluation profile, `editorial-expansion-v2`, adds bounded
Spanish/English editorial concept groups at weight 0.35, activated only
by original query tokens. Expansion does not recurse or modify evidence.
Scope, sensitive-query refusal, source provenance and exact asset IDs
remain in force. The production default is still `bm25-v1`; the new
profile is exercised through the offline `compare-profiles` command, not
enabled by production planning. Comparisons reject any corpus fingerprint
or case-set change between arms.

```bash
python -m contentflow.knowledge compare-profiles --dataset evals/datasets/knowledge.challenge.v1.jsonl --public-only
python -m contentflow.knowledge compare-profiles --dataset evals/datasets/knowledge.transfer.v1.jsonl --public-only
```

Actual portable evaluations at k=5:

| Dataset | Default complete cases | Experimental complete cases | Group recall default / experimental |
|---|---:|---:|---:|
| Existing development | 21/21 | 21/21 | 100% / 100% |
| Known challenge | 4/8 | 7/8 | 56.25% / 87.5% |
| New transfer cases (developer-authored) | 9/10 | 9/10 | 87.5% / 87.5% |

The challenge gains were the two previously missing AInsider questions
and the Wait Why protagonist-expression query. No complete-case
regressions were measured in these sets. Negative controls in development
and transfer sets passed for both profiles. Ten new transfer examples
were defined after freezing the expansion, using different editorial
questions and two scope/security negatives. They are developer-authored,
not independent blind evidence. No tuning was performed after evaluating
the transfer set. The known challenge informed the development vocabulary,
so 7/8 is development-informed, not a held-out result. Equal transfer
coverage is insufficient reason to adopt the profile as default.

Local ignored reports: `out/profile-comparison-knowledge.v1-20261225-171631.json`,
`out/profile-comparison-knowledge.challenge.v1-20261225-171631.json`,
and `out/profile-comparison-transfer-20261225-171702.json`.
Four focused tests cover default compatibility, isolation and sensitive-query
refusal, corpus drift, and the transfer set. No provider requests, embeddings,
vector database or production-generation changes. Next: independently label
new real operator queries and compare downstream generation under a
separately approved budget before changing retrieval defaults.

## 2026-12-27: operator scenarios and labeled precision

The public [operator dataset](../evals/datasets/knowledge.operator.v1.jsonl)
adds 12 production-style questions and controls authored against both channel
guides. Queries and gold selectors were frozen before running either existing
profile. The cases have no independent human labels. The run ignores local
episode history.

```bash
python -m contentflow.knowledge compare-profiles --dataset evals/datasets/knowledge.operator.v1.jsonl --public-only
python -m contentflow.knowledge diagnose-depth --dataset evals/datasets/knowledge.operator.v1.jsonl --public-only
```

Both profiles scored 10/12 complete cases at k=5, with labeled Precision@5
0.16, labeled-group Recall@5 0.80 and MRR@5 0.80. Both passed the cross-channel
asset and credential-query controls. The baseline recovered the two Wait Why
approval passages by k=20, while the surreal sight-gag guidance remained
outside the top 20. This gives no reason to switch the default profile.

Precision counts chunks matching any gold selector divided by k, counting
unfilled positions as zero. Each matched chunk counts once even if multiple
groups label it. Scores are averaged across positive cases. Labels are
selective, so an uncredited hit may still be useful. Recall counts distinct
gold groups. The report now records a SHA-256 fingerprint of the ordered
parsed cases, including queries and selectors, alongside corpus fingerprints.
Profile comparisons fail if either fingerprint changes.

Selected-case fingerprint for this run:
`da24ac4081292f9417d87aa48ae4d393c1b166e348352e62d550368a7cc0486e`.
All 31 knowledge tests passed using the project virtual environment. The
comparison made zero provider requests. For downstream evaluation, pair the
same approved brief and pinned planner configuration with retrieval disabled
and enabled. Freeze each case's corpus and retrieved citations, run both arms
without cache reuse, and have reviewers score groundedness, relevance and
editorial quality before revealing the arms. Compare per-case quality,
latency and token cost. Live paired evidence remains pending.
