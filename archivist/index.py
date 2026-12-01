"""Index format shared by the ingest job (writer) and the index loader (reader).

Layout in the corpus bucket (schema_version 1):

  index/<pdf-sha256>-<utc>/chunks.jsonl   one Chunk JSON object per line
  index/<pdf-sha256>-<utc>/manifest.json  Manifest JSON, written after chunks.jsonl
  index/current                           text object: the version folder name

<utc> is %Y%m%dT%H%M%SZ. A version is complete only when its manifest exists;
`index/current` is written last, so a reader never sees a partial version.
Embedding contract (also for #15 queries): the manifest's embedding_model and
embedding_dims (768 by default, archivist.models.EMBEDDING_DIMS) must equal the runtime
EMBEDDING_MODEL_ID and dims; vectors are L2-normalised (cosine = dot product);
documents use task "document" (RETRIEVAL_DOCUMENT), questions task "query"
(RETRIEVAL_QUERY). The loader rejects chunks whose vector length differs from
embedding_dims; the caller compares the model and dims with its configuration.
Page labels (page_start, page_end) are the PDF's printed labels ("iv", "12"), never
physical page numbers. Embeddings are rounded to 5 decimals.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel

SCHEMA_VERSION = 1
CURRENT = "index/current"
RETAIN_VERSIONS = 3


class Store(Protocol):
    """Object-store seam: names are bucket-relative."""

    def get(self, name: str) -> bytes | None: ...
    def put(self, name: str, data: bytes) -> None: ...
    def list(self, prefix: str) -> list[str]: ...
    def delete(self, name: str) -> None: ...


class Chunk(BaseModel):
    id: str
    chapter: str
    section: str
    page_start: str
    page_end: str
    text: str
    embedding: list[float]


class Manifest(BaseModel):
    schema_version: int
    edition: str
    pdf_sha256: str
    embedding_model: str
    embedding_dims: int
    chunk_count: int
    pages: int
    outline_coverage: float  # share of PDF pages that belong to an outline section
    page_label_coverage: float  # share of PDF pages that carry a printed label
    created_utc: str


@dataclass(frozen=True)
class Index:
    version: str
    manifest: Manifest
    chunks: list[Chunk]

    @property
    def embedding_model(self) -> str:
        return self.manifest.embedding_model

    @property
    def embedding_dims(self) -> int:
        return self.manifest.embedding_dims


class IndexLoadError(Exception):
    """The stored index is missing or does not match the schema."""


def version_name(manifest: Manifest) -> str:
    return f"{manifest.pdf_sha256}-{manifest.created_utc}"


def current_version(store: Store) -> str | None:
    raw = store.get(CURRENT)
    return raw.decode().strip() if raw else None


def read_manifest(store: Store, version: str) -> Manifest | None:
    raw = store.get(f"index/{version}/manifest.json")
    return Manifest.model_validate_json(raw) if raw else None


def load_index(store: Store, version: str | None = None) -> Index:
    """Load a complete index (the current one by default); raises IndexLoadError."""
    version = version or current_version(store)
    if not version:
        raise IndexLoadError("no current index")
    manifest = read_manifest(store, version)
    raw = store.get(f"index/{version}/chunks.jsonl")
    if manifest is None or raw is None:
        raise IndexLoadError(f"index {version} is incomplete")
    if manifest.schema_version != SCHEMA_VERSION:
        raise IndexLoadError(f"unsupported index schema {manifest.schema_version}")
    chunks = [Chunk.model_validate(json.loads(ln)) for ln in raw.splitlines() if ln]
    if any(len(c.embedding) != manifest.embedding_dims for c in chunks):
        raise IndexLoadError(f"index {version} has vectors of the wrong length")
    if len(chunks) != manifest.chunk_count:
        raise IndexLoadError(f"index {version} chunk count does not match its manifest")
    return Index(version, manifest, chunks)


class GcsStore:
    def __init__(self, bucket: str, client=None):
        from google.cloud import storage

        self.bucket = (client or storage.Client()).bucket(bucket)

    def get(self, name: str) -> bytes | None:
        blob = self.bucket.blob(name)
        return blob.download_as_bytes() if blob.exists() else None

    def put(self, name: str, data: bytes) -> None:
        self.bucket.blob(name).upload_from_string(data)

    def list(self, prefix: str) -> list[str]:
        return [b.name for b in self.bucket.list_blobs(prefix=prefix)]

    def delete(self, name: str) -> None:
        self.bucket.blob(name).delete()
