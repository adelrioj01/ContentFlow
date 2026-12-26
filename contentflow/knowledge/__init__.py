"""Optional local retrieval foundation; no model, network or vector DB needed."""

from .contracts import Chunk, Corpus, SearchHit, Source, SourceKind
from .index import KnowledgeIndex
from .sources import build_corpus

__all__ = ["Chunk", "Corpus", "KnowledgeIndex", "SearchHit", "Source", "SourceKind", "build_corpus"]
