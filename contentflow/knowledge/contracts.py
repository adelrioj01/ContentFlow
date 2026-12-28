"""Immutable retrieval records with source-version and locator provenance."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from hashlib import sha256
import json


class SourceKind(StrEnum):
    PROFILE = "profile"
    GUIDE = "guide"
    ASSET = "asset"
    SCRIPT = "script"
    FEEDBACK = "feedback"


@dataclass(frozen=True, slots=True)
class Source:
    channel_id: str
    path: str  # repository-relative, never an absolute host path
    kind: SourceKind
    sha256: str  # exact original file bytes, before selective projection


@dataclass(frozen=True, slots=True)
class Chunk:
    id: str
    source: Source
    locator: str  # Markdown line range or JSON pointer
    title: str
    text: str
    # Author-maintained aliases are search hints, not evidence from the source.
    aliases: tuple[str, ...] = ()
    asset_id: str | None = None
    # Manifest-declared metadata only; retrieval does not verify binaries.
    asset_metadata: tuple[tuple[str, str], ...] = ()

    @classmethod
    def create(cls, source: Source, locator: str, title: str, text: str,
               *, aliases: tuple[str, ...] = (), asset_id: str | None = None,
               asset_metadata: tuple[tuple[str, str], ...] = ()) -> Chunk:
        canonical = json.dumps([source.channel_id, source.path, source.kind.value,
                                source.sha256, locator, title, text, aliases, asset_id, asset_metadata],
                               ensure_ascii=False, separators=(",", ":"))
        return cls(sha256(canonical.encode("utf-8")).hexdigest(), source, locator,
                   title, text, aliases, asset_id, asset_metadata)

    @property
    def citation(self) -> dict:
        return {"kind": self.source.kind.value, "path": self.source.path,
                "sha256": self.source.sha256, "locator": self.locator, "chunk_id": self.id}


@dataclass(frozen=True, slots=True)
class Corpus:
    channel_id: str
    chunks: tuple[Chunk, ...]
    sources: tuple[Source, ...]
    # Only non-sensitive skip reasons and relative paths; no rejected content.
    skipped: tuple[str, ...] = ()

    @property
    def sha256(self) -> str:
        canonical = json.dumps([self.channel_id, [asdict(item) for item in self.sources],
                                [chunk.id for chunk in self.chunks], self.skipped],
                               ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return sha256(canonical.encode("utf-8")).hexdigest()

    def summary(self) -> dict:
        counts = {kind.value: sum(c.source.kind == kind for c in self.chunks)
                  for kind in SourceKind}
        return {"channel_id": self.channel_id, "corpus_sha256": self.sha256,
                "sources": [asdict(source) for source in self.sources],
                "chunks": len(self.chunks), "chunk_counts": counts,
                "skipped": list(self.skipped), "generation_requests": 0}


@dataclass(frozen=True, slots=True)
class SearchHit:
    chunk: Chunk
    score: float

    def to_dict(self) -> dict:
        return {"channel_id": self.chunk.source.channel_id, "title": self.chunk.title,
                "text": self.chunk.text, "asset_id": self.chunk.asset_id,
                "asset_metadata": dict(self.chunk.asset_metadata) if self.chunk.asset_id else None,
                "score": round(self.score, 8), "source": self.chunk.citation,
                "search_aliases": list(self.chunk.aliases),
                "historical": self.chunk.source.kind in (SourceKind.SCRIPT, SourceKind.FEEDBACK)}
