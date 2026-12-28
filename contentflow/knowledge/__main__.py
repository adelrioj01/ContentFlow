"""Run local read-only knowledge inspection, retrieval and offline evaluation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .contracts import SourceKind
from .evaluation import compare_profiles, diagnose_depth, evaluate, load_cases
from .index import KnowledgeIndex
from .sources import build_corpus

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = "evals/datasets/knowledge.v1.jsonl"


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("inspect", "search", "context"):
        sub = commands.add_parser(command)
        sub.add_argument("--channel", required=True)
        sub.add_argument("--public-only", action="store_true", help="Ignore local episode history.")
        if command in ("search", "context"):
            sub.add_argument("--query", required=True)
            sub.add_argument("--kind", choices=[kind.value for kind in SourceKind])
            sub.add_argument("--top-k", type=int, default=5)
        if command == "search":
            sub.add_argument("--local-preview-only", action="store_true", help="Asset metadata filter; not permission or verification.")
        if command == "context":
            sub.add_argument("--max-chars", type=int, default=6000)
    sub = commands.add_parser("eval")
    sub.add_argument("--dataset", default=DEFAULT_DATASET)
    sub.add_argument("--top-k", type=int, default=5)
    sub.add_argument("--public-only", action="store_true", help="Run only the portable channel-guide/catalog cases.")
    diagnostic = commands.add_parser("diagnose-depth", help="Measure the same BM25 ranking at k=1,3,5,10,20")
    diagnostic.add_argument("--dataset", default=DEFAULT_DATASET)
    diagnostic.add_argument("--public-only", action="store_true", help="Ignore local episode history.")
    comparison = commands.add_parser("compare-profiles", help="Offline comparison of baseline and experimental lexical expansion")
    comparison.add_argument("--dataset", default=DEFAULT_DATASET)
    comparison.add_argument("--top-k", type=int, default=5)
    comparison.add_argument("--public-only", action="store_true", help="Ignore local episode history.")
    return parser


def main(argv: list[str] | None = None, *, root: Path = ROOT) -> int:
    args = create_parser().parse_args(argv)
    if args.command == "compare-profiles":
        output = compare_profiles(root, load_cases(root, args.dataset), top_k=args.top_k, public_only=args.public_only)
        exit_code = 0  # descriptive; no automatic adoption or gate
    elif args.command == "diagnose-depth":
        output = diagnose_depth(root, load_cases(root, args.dataset), public_only=args.public_only)
        exit_code = 0  # descriptive diagnostic, not a coverage gate
    elif args.command == "eval":
        output = evaluate(root, load_cases(root, args.dataset), top_k=args.top_k, public_only=args.public_only)
        exit_code = int(output["passed_cases"] != output["case_count"])
    else:
        corpus = build_corpus(root, args.channel, include_history=not args.public_only)
        if args.command == "inspect":
            output = corpus.summary()
        else:
            index = KnowledgeIndex(corpus)
            if args.command == "search":
                hits = index.search(args.query, kind=args.kind, top_k=args.top_k, local_preview_only=args.local_preview_only)
                output = {"channel_id": args.channel, "corpus_sha256": corpus.sha256,
                          "generation_requests": 0, "hits": [hit.to_dict() for hit in hits]}
            else:
                output = index.context(args.query, kind=args.kind, top_k=args.top_k, max_chars=args.max_chars)
        exit_code = 0
    # ASCII transport remains robust on legacy Windows terminals.
    print(json.dumps(output, indent=2, ensure_ascii=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
