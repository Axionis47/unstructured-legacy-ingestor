from collections import Counter
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
import heapq
import json
from math import sqrt
from pathlib import Path
import re
import sqlite3

from ..application import EmbeddedChunk, IndexStats, SearchHit, Vector
from ..domain import Chunk, ExtractionIssue, Location


class TermEmbedder:
    def embed(self, text: str) -> Vector:
        counts = Counter(re.findall(r"[^\W_]+", text.casefold()))
        norm = sqrt(sum(count * count for count in counts.values()))
        return {term: count / norm for term, count in counts.items()} if norm else {}


SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    location_kind TEXT NOT NULL,
    location_value TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    body TEXT NOT NULL,
    vector TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_by_source ON chunks (source);
CREATE TABLE IF NOT EXISTS issues (
    source TEXT NOT NULL,
    location_kind TEXT NOT NULL,
    location_value TEXT NOT NULL,
    reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS issues_by_source ON issues (source);
"""


@dataclass(frozen=True)
class SqliteVectorIndex:
    path: Path

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=30)
        try:
            connection.executescript(SCHEMA)
        except sqlite3.Error:
            connection.close()
            raise
        return connection

    def replace_source(
        self, source: str, items: Iterable[EmbeddedChunk | ExtractionIssue],
    ) -> IndexStats:
        chunks = issues = 0
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM chunks WHERE source = ?", (source,))
            db.execute("DELETE FROM issues WHERE source = ?", (source,))
            for item in items:
                if isinstance(item, ExtractionIssue):
                    db.execute("INSERT INTO issues VALUES (?, ?, ?, ?)", (
                        source, item.location.kind, json.dumps(item.location.value), item.reason,
                    ))
                    issues += 1
                else:
                    chunk = item.chunk
                    db.execute("INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?, ?)", (
                        chunk.id, source, chunk.location.kind, json.dumps(chunk.location.value),
                        chunk.ordinal, chunk.text, json.dumps(item.vector),
                    ))
                    chunks += 1
        return IndexStats(chunks, issues)

    def search(self, vector: Vector, limit: int) -> list[SearchHit]:
        def score_rows(rows: Iterable[tuple]) -> Iterable[SearchHit]:
            for id_, source, kind, value, ordinal, body, terms in rows:
                indexed = json.loads(terms)
                score = sum(weight * indexed.get(term, 0.0) for term, weight in vector.items())
                if score:
                    yield SearchHit(Chunk(id_, source, Location(kind, json.loads(value)), ordinal, body), score)

        with closing(self.connect()) as db:
            rows = db.execute("SELECT * FROM chunks")
            return heapq.nsmallest(limit, score_rows(rows), key=lambda hit: (-hit.score, hit.chunk.id))

    def issues(self, source: str) -> list[ExtractionIssue]:
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT location_kind, location_value, reason FROM issues WHERE source = ? ORDER BY rowid",
                (source,),
            )
            return [ExtractionIssue(Location(kind, json.loads(value)), reason) for kind, value, reason in rows]
