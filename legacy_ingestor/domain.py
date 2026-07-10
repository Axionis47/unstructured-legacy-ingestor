from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Literal
import unicodedata


@dataclass(frozen=True)
class Location:
    kind: Literal["page", "byte_offset", "row_key"]
    value: int | str


@dataclass(frozen=True)
class Document:
    location: Location
    text: str


@dataclass(frozen=True)
class ExtractionIssue:
    location: Location
    reason: str


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    location: Location
    ordinal: int
    text: str


def chunk_document(source: str, document: Document) -> list[Chunk]:
    words = unicodedata.normalize("NFKC", document.text).split()
    size, overlap = 120, 20
    chunks = []
    for ordinal, start in enumerate(range(0, len(words), size - overlap)):
        identity = json.dumps(
            [source, document.location.kind, document.location.value, ordinal],
            separators=(",", ":"),
        )
        chunks.append(Chunk(
            sha256(identity.encode()).hexdigest(), source, document.location, ordinal,
            " ".join(words[start:start + size]),
        ))
        if start + size >= len(words):
            break
    return chunks
