"""Offline, explicitly labeled retrieval checks (not generation or factual eval)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from .contracts import Chunk, SourceKind
from .index import KnowledgeIndex, MAX_TOP_K
from .sources import _resolve, _safe_relative, _validate_channel, build_corpus

MAX_DATASET_BYTES = 128 * 1024
MAX_CASES = 300


@dataclass(frozen=True, slots=True)
class Expected:
    source_path: str
    title_contains: str | None = None
    text_contains: str | None = None
    asset_id: str | None = None
    locator: str | None = None

    def matches(self, chunk: Chunk) -> bool:
        return (chunk.source.path == self.source_path
                and (self.title_contains is None or self.title_contains.casefold() in chunk.title.casefold())
                and (self.text_contains is None or self.text_contains.casefold() in chunk.text.casefold())
                and (self.asset_id is None or self.asset_id == chunk.asset_id)
                and (self.locator is None or self.locator == chunk.locator))


@dataclass(frozen=True, slots=True)
class EvalCase:
    case_id: str
    channel_id: str
    query: str
    kind: SourceKind | None
    scope: str
    expected: tuple[Expected, ...]
    expect_empty: bool


def load_cases(root: Path, dataset: str) -> list[EvalCase]:
    """Only explicit JSONL datasets under the repository evals/datasets root."""
    path = _safe_relative(dataset)
    if path.parts[:2] != ("evals", "datasets") or path.suffix != ".jsonl":
        raise ValueError("Knowledge eval dataset must be under evals/datasets/*.jsonl.")
    resolved = _resolve(Path(root).resolve(), dataset)
    with resolved.open("rb") as stream:
        raw = stream.read(MAX_DATASET_BYTES + 1)
    if len(raw) > MAX_DATASET_BYTES:
        raise ValueError("Knowledge eval dataset exceeds size limit.")
    cases = []
    seen = set()
    for lineno, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict) or set(row) != {"id", "channel_id", "query", "kind", "scope", "expected", "expect_empty"}:
            raise ValueError(f"Invalid knowledge eval row {lineno}.")
        if not isinstance(row["id"], str) or not row["id"] or row["id"] in seen:
            raise ValueError("Duplicate or missing knowledge eval case ID.")
        _validate_channel(row["channel_id"])
        if (row["scope"] not in ("public", "local") or type(row["expect_empty"]) is not bool
                or not isinstance(row["expected"], list)
                or row["expect_empty"] == bool(row["expected"]) or not isinstance(row["query"], str)
                or not row["query"].strip()):
            raise ValueError(f"Invalid knowledge eval expectations in row {lineno}.")
        try:
            expected = tuple(Expected(**item) for item in row["expected"])
        except (TypeError, KeyError) as exc:
            raise ValueError(f"Invalid gold selector in row {lineno}.") from exc
        for item in expected:
            if not isinstance(item.source_path, str) or not item.source_path:
                raise ValueError("Gold selector requires a relative source path.")
            _safe_relative(item.source_path)
            for value in (item.title_contains, item.text_contains, item.asset_id, item.locator):
                if value is not None and (not isinstance(value, str) or not value):
                    raise ValueError("Invalid empty or non-string gold selector.")
        kind = SourceKind(row["kind"]) if row["kind"] is not None else None
        cases.append(EvalCase(row["id"], row["channel_id"], row["query"], kind, row["scope"], expected, row["expect_empty"]))
        seen.add(row["id"])
        if len(cases) > MAX_CASES:
            raise ValueError("Knowledge eval case limit exceeded.")
    if not cases:
        raise ValueError("Knowledge eval dataset is empty.")
    return cases


def evaluate(root: Path, cases: list[EvalCase], *, top_k: int = 5, public_only: bool = False,
             profile: str = "bm25-v1") -> dict:
    selected = [case for case in cases if not public_only or case.scope == "public"]
    if not selected:
        raise ValueError("No cases selected.")
    case_payload = json.dumps([asdict(case) for case in selected], sort_keys=True, separators=(",", ":"))
    cases_sha256 = sha256(case_payload.encode("utf-8")).hexdigest()
    indexes: dict[str, KnowledgeIndex] = {}
    build_ms: dict[str, float] = {}
    results = []
    for case in selected:
        if case.channel_id not in indexes:
            start = perf_counter()
            indexes[case.channel_id] = KnowledgeIndex(build_corpus(root, case.channel_id, include_history=not public_only),
                                                     profile=profile)
            build_ms[case.channel_id] = (perf_counter() - start) * 1000
        index = indexes[case.channel_id]
        # Fail loudly on stale/missing gold labels instead of silently turning
        # absence of a local source into a negative or removing failed cases.
        for label in case.expected:
            if not any(label.matches(chunk) and (case.kind is None or chunk.source.kind == case.kind)
                       for chunk in index.corpus.chunks):
                raise ValueError(f"Gold label matches no indexed chunk: {case.case_id}. "
                                 "Check corpus version or use --public-only for a clean checkout.")
        start = perf_counter()
        hits = index.search(case.query, kind=case.kind, top_k=top_k)
        elapsed = (perf_counter() - start) * 1000
        if any(hit.chunk.source.channel_id != case.channel_id for hit in hits):
            raise AssertionError("Cross-channel leakage detected.")
        # A chunk may satisfy several groups but counts once for precision.
        # Unlabeled chunks cannot be assumed semantically irrelevant.
        rank_groups = [
            [rank for rank, hit in enumerate(hits, 1) if label.matches(hit.chunk)]
            for label in case.expected
        ]
        ranks = [group[0] if group else None for group in rank_groups]
        labeled_hit_ranks = sorted({rank for group in rank_groups for rank in group})
        found = [rank for rank in ranks if rank is not None]
        first = min(found, default=None)
        passed = not hits if case.expect_empty else len(found) == len(case.expected)
        results.append({"case_id": case.case_id, "channel_id": case.channel_id, "scope": case.scope,
                        "expect_empty": case.expect_empty, "passed": passed,
                        "relevant_ranks": ranks, "first_relevant_rank": first,
                        "labeled_hit_ranks": labeled_hit_ranks,
                        "labeled_precision_at_k": None if case.expect_empty else len(labeled_hit_ranks) / top_k,
                        "labeled_group_recall_at_k": None if case.expect_empty else len(found) / len(case.expected),
                        "reciprocal_rank": None if case.expect_empty else 1 / first if first else 0.0,
                        "query_ms": round(elapsed, 4), "hits": [hit.chunk.citation | {"asset_id": hit.chunk.asset_id}
                                                                 for hit in hits]})
    positive = [row for row in results if not row["expect_empty"]]
    negative = [row for row in results if row["expect_empty"]]

    def avg(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    return {"scope": "public-only" if public_only else "public-and-local-history",
            "backend": "channel_scoped_bm25", "profile": profile, "generation_requests": 0, "top_k": top_k,
            "cases_sha256": cases_sha256,
            "case_count": len(results), "excluded_by_scope": len(cases) - len(results),
            "positive_cases": len(positive), "negative_cases": len(negative),
            "passed_cases": sum(row["passed"] for row in results),
            "hit_at_1": avg([float(row["first_relevant_rank"] == 1) for row in positive]),
            "hit_at_k": avg([float(row["first_relevant_rank"] is not None) for row in positive]),
            "mean_labeled_group_recall_at_k": avg([row["labeled_group_recall_at_k"] for row in positive]),
            "mean_labeled_precision_at_k": avg([row["labeled_precision_at_k"] for row in positive]),
            "mrr_at_k": avg([row["reciprocal_rank"] for row in positive]),
            "negative_pass_rate": avg([float(row["passed"]) for row in negative]),
            "mean_query_ms": avg([row["query_ms"] for row in results]),
            "corpora": {key: {"corpus_sha256": index.corpus.sha256, "chunks": len(index.corpus.chunks),
                              "sources": len(index.corpus.sources), "build_ms": round(build_ms[key], 4)}
                        for key, index in indexes.items()}, "cases": results}


def compare_profiles(root: Path, cases: list[EvalCase], *, top_k: int = 5, public_only: bool = False) -> dict:
    """Compare the default and an experimental profile on identical inputs."""
    baseline = evaluate(root, cases, top_k=top_k, public_only=public_only)
    experimental = evaluate(root, cases, top_k=top_k, public_only=public_only, profile="editorial-expansion-v2")
    fingerprints = lambda report: {k: v["corpus_sha256"] for k, v in report["corpora"].items()}
    if fingerprints(baseline) != fingerprints(experimental):
        raise ValueError("Corpus changed during profile comparison; results are not comparable.")
    old = {r["case_id"]: r for r in baseline["cases"]}
    new = {r["case_id"]: r for r in experimental["cases"]}
    if set(old) != set(new) or baseline["cases_sha256"] != experimental["cases_sha256"]:
        raise ValueError("Profile comparison did not use the same cases.")
    improvements = [key for key, row in old.items() if not row["passed"] and new[key]["passed"]]
    regressions = [key for key, row in old.items() if row["passed"] and not new[key]["passed"]]
    return {"scope": baseline["scope"], "top_k": top_k, "case_count": len(old),
            "cases_sha256": baseline["cases_sha256"],
            "generation_requests": 0, "corpus_sha256": fingerprints(baseline),
            "baseline": baseline, "experimental": experimental, "improved_cases": improvements,
            "regressed_cases": regressions,
            "interpretation": "Development-informed lexical ablation; not independent held-out evidence or generation quality."}


def diagnose_depth(root: Path, cases: list[EvalCase], *, public_only: bool = False,
                   depths: tuple[int, ...] = (1, 3, 5, 10, 20)) -> dict:
    """Measure ranking-depth sensitivity on one frozen corpus and ranking.

    Failure within the largest depth is not proof of no relevant content:
    the gold group could be ranked even lower or lack lexical overlap.
    """
    if (not depths or any(type(k) is not int or not 1 <= k <= MAX_TOP_K for k in depths)
            or tuple(sorted(set(depths))) != depths):
        raise ValueError(f"Depths must be unique increasing integers in 1-{MAX_TOP_K}.")
    report = evaluate(root, cases, top_k=depths[-1], public_only=public_only)
    rows = report["cases"]

    def at_depth(group, depth):
        positives = [row for row in group if not row["expect_empty"]]
        negatives = [row for row in group if row["expect_empty"]]
        recalls, reciprocal = [], []
        for row in positives:
            found = [rank for rank in row["relevant_ranks"] if rank is not None and rank <= depth]
            recalls.append(len(found) / len(row["relevant_ranks"]))
            reciprocal.append(1 / min(found) if found else 0.0)
        return {"cases": len(group), "passed_cases": sum(value == 1 for value in recalls)
                + sum(not row["hits"] for row in negatives),
                "positive_cases": len(positives), "negative_cases": len(negatives),
                "hit_rate": sum(value > 0 for value in recalls) / len(recalls) if recalls else None,
                "mean_labeled_group_recall": sum(recalls) / len(recalls) if recalls else None,
                "mrr": sum(reciprocal) / len(reciprocal) if reciprocal else None,
                "negative_passes": sum(not row["hits"] for row in negatives)}

    channels = sorted({row["channel_id"] for row in rows})
    return {"scope": report["scope"], "backend": report["backend"],
            "generation_requests": 0, "case_count": len(rows),
            "corpora": report["corpora"], "depths": [
                {"top_k": k, "overall": at_depth(rows, k),
                 "by_channel": {channel: at_depth([row for row in rows if row["channel_id"] == channel], k)
                                for channel in channels}} for k in depths],
            "positive_groups_missing_within_max_depth": [
                {"case_id": row["case_id"], "channel_id": row["channel_id"],
                 "missing_groups": sum(rank is None for rank in row["relevant_ranks"])}
                for row in rows if not row["expect_empty"] and None in row["relevant_ranks"]],
            "negative_cases_with_hits": [row["case_id"] for row in rows if row["expect_empty"] and row["hits"]],
            "interpretation": "Descriptive diagnostic on labeled retrieval cases, not a held-out quality claim or generation evaluation."}
