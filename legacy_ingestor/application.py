from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Protocol

from .domain import Chunk, Document, ExtractionIssue, chunk_document

Vector = dict[str, float]


@dataclass(frozen=True)
class EmbeddedChunk:
    chunk: Chunk
    vector: Vector


@dataclass(frozen=True)
class IndexStats:
    chunks: int
    issues: int


@dataclass(frozen=True)
class SearchHit:
    chunk: Chunk
    score: float


class SourceReader(Protocol):
    def read(self) -> Iterator[Document | ExtractionIssue]: ...


class Embedder(Protocol):
    def embed(self, text: str) -> Vector: ...


class VectorIndex(Protocol):
    def replace_source(
        self, source: str, items: Iterable[EmbeddedChunk | ExtractionIssue],
    ) -> IndexStats: ...

    def search(self, vector: Vector, limit: int) -> list[SearchHit]: ...

    def issues(self, source: str) -> list[ExtractionIssue]: ...


@dataclass
class LegacyIngestor:
    index: VectorIndex
    embedder: Embedder

    def ingest(self, source: str, reader: SourceReader) -> IndexStats:
        def prepare() -> Iterator[EmbeddedChunk | ExtractionIssue]:
            for item in reader.read():
                if isinstance(item, ExtractionIssue):
                    yield item
                    continue
                chunks = chunk_document(source, item)
                if not chunks:
                    yield ExtractionIssue(item.location, "no readable text")
                for chunk in chunks:
                    vector = self.embedder.embed(chunk.text)
                    if vector:
                        yield EmbeddedChunk(chunk, vector)
                    else:
                        yield ExtractionIssue(item.location, f"chunk {chunk.ordinal} has no searchable terms")

        return self.index.replace_source(source, prepare())

    def search(self, query: str, limit: int) -> list[SearchHit]:
        vector = self.embedder.embed(query)
        return self.index.search(vector, limit) if vector else []

    def issues(self, source: str) -> list[ExtractionIssue]:
        return self.index.issues(source)
