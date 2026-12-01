"""Ingest job: PDF outline and printed page labels to a versioned embedded index.

Run as `python -m archivist.ingest --edition "<edition and printing>"`. Exits non-zero
on any failure. Logs counts and coverage only, never corpus text, prompts or keys.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO

from archivist import index as ix
from archivist.models import Busy, ConfigError, ModelClient

log = logging.getLogger("archivist.ingest")

EMBED_BATCH = 100
CHUNK_WORDS = 350  # roughly 500 tokens
CHUNK_OVERLAP = 40
BUSY_BACKOFF_START_S = 5
BUSY_BACKOFF_CAP_S = 300
BUSY_MAX_TOTAL_WAIT_S = 3600  # total sleeping across the run, then give up


class IngestError(Exception):
    """A clear, owner-readable failure (no corpus text in the message)."""


@dataclass(frozen=True)
class Section:
    chapter: str
    section: str
    first: int  # physical page indexes, inclusive
    last: int


@dataclass(frozen=True)
class Extracted:
    sections: list[Section]
    texts: list[str]  # per physical page
    labels: list[str]  # printed label per physical page


def extract(pdf: bytes) -> Extracted:
    from pypdf import PdfReader

    try:
        reader = PdfReader(BytesIO(pdf))
        if reader.is_encrypted:
            raise IngestError("PDF is encrypted")
        n = len(reader.pages)
        if "/PageLabels" not in reader.root_object:
            raise IngestError("PDF has no printed page labels")
        labels = list(reader.page_labels)
        outline = reader.outline
        if not outline:
            raise IngestError("PDF has no outline (chapters and sections)")
        entries: list[tuple[str, str, int]] = []

        def add(chapter: str, title: str, dest) -> None:
            page = reader.get_destination_page_number(dest)
            if page is not None and 0 <= page < n:
                entries.append((chapter, title, page))

        def nested(items: list, chapter: str) -> None:
            for it in items:
                if isinstance(it, list):
                    nested(it, chapter)
                else:
                    add(chapter, it.title, it)

        for i, it in enumerate(outline):
            if isinstance(it, list):
                continue
            add(it.title, it.title, it)
            if i + 1 < len(outline) and isinstance(outline[i + 1], list):
                nested(outline[i + 1], it.title)
        texts = [p.extract_text() or "" for p in reader.pages]
    except IngestError:
        raise
    except Exception as e:
        raise IngestError(f"PDF could not be read ({type(e).__name__})") from None
    if not entries:
        raise IngestError("PDF outline has no usable page destinations")
    entries.sort(key=lambda e: e[2])  # stable: outline order within a page
    sections = []
    for i, (chapter, title, first) in enumerate(entries):
        nxt = entries[i + 1][2] if i + 1 < len(entries) else n
        # shortcut: an entry that shares its start page with the next one owns no pages
        # (e.g. a chapter heading on its first section's page); upgrade to sub-page
        # splitting if a book needs it.
        if nxt == first and i + 1 < len(entries):
            continue
        sections.append(Section(chapter, title, first, max(first, nxt - 1)))
    if any(not labels[p].strip() for s in sections for p in range(s.first, s.last + 1)):
        raise IngestError("PDF has pages in the outline without a printed page label")
    return Extracted(sections, texts, labels)


def chunk(
    ex: Extracted, words: int = CHUNK_WORDS, overlap: int = CHUNK_OVERLAP
) -> list[dict]:
    out = []
    for s in ex.sections:
        toks = [(w, p) for p in range(s.first, s.last + 1) for w in ex.texts[p].split()]
        step = words - overlap
        for i in range(0, len(toks), step):
            part = toks[i : i + words]
            out.append(
                {
                    "id": f"c{len(out) + 1:05d}",
                    "chapter": s.chapter,
                    "section": s.section,
                    "page_start": ex.labels[part[0][1]],
                    "page_end": ex.labels[part[-1][1]],
                    "text": " ".join(w for w, _ in part),
                }
            )
            if i + words >= len(toks):
                break
    return out


def _coverage(ex: Extracted) -> tuple[float, float]:
    n = len(ex.texts)
    covered = sum(s.last - s.first + 1 for s in ex.sections)
    return covered / n, sum(1 for x in ex.labels if x.strip()) / n


def embed_with_resume(
    store: ix.Store,
    client: ModelClient,
    key: str,
    texts: list[str],
    sleep: Callable[[float], None] = time.sleep,
) -> list[list[float]]:
    """Embed per batch, persisting each batch so a rerun resumes; bounded Busy wait."""
    vectors: list[list[float]] = []
    waited = 0
    backoff = BUSY_BACKOFF_START_S
    for b, i in enumerate(range(0, len(texts), EMBED_BATCH)):
        name = f"work/{key}/{b:05d}.json"
        saved = store.get(name)
        if saved is not None:
            vectors.extend(json.loads(saved))
            continue
        while True:
            try:
                got = client.embed(texts[i : i + EMBED_BATCH])
                break
            except Busy as busy:
                wait = max(busy.retry_after, backoff)
                if waited + wait > BUSY_MAX_TOTAL_WAIT_S:
                    raise IngestError(
                        f"embedding model stayed busy for {waited}s; progress is saved,"
                        " rerun the job later to resume"
                    ) from None
                log.warning("embedding busy, waiting %ss", wait)
                sleep(wait)
                waited += wait
                backoff = min(BUSY_BACKOFF_CAP_S, backoff * 2)
        store.put(name, json.dumps(got).encode())
        vectors.extend(got)
    return vectors


def prune(store: ix.Store, keep: int = ix.RETAIN_VERSIONS) -> list[str]:
    """Delete all but the newest `keep` versions; the current one is always kept."""
    names = store.list("index/")
    versions = {n.split("/")[1] for n in names if n.count("/") >= 2}
    newest = sorted(versions, key=lambda v: v.rsplit("-", 1)[1], reverse=True)
    drop = set(newest[keep:]) - {ix.current_version(store)}
    for n in names:
        if n.count("/") >= 2 and n.split("/")[1] in drop:
            store.delete(n)
    return sorted(drop)


def run(
    store: ix.Store,
    client: ModelClient,
    edition: str,
    expected_model: str,
    pdf_name: str | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Ingest; returns the new (or already current) version name."""
    sources = [n for n in store.list("source/") if n.lower().endswith(".pdf")]
    if pdf_name:
        sources = [n for n in sources if n == f"source/{pdf_name}"]
    if len(sources) != 1:
        raise IngestError(
            f"expected exactly one PDF under source/, found {len(sources)}"
            + ("" if pdf_name else " (use --pdf to choose)")
        )
    pdf = store.get(sources[0]) or b""
    sha = hashlib.sha256(pdf).hexdigest()
    model = client.embedding_model
    if model != expected_model:  # AC-4: refuse before spending quota or writing
        raise IngestError("embedding model differs from EMBEDDING_MODEL_ID; refusing")

    cur = ix.current_version(store)
    cur_manifest = ix.read_manifest(store, cur) if cur else None
    if cur_manifest and (
        cur_manifest.pdf_sha256,
        cur_manifest.edition,
        cur_manifest.embedding_model,
        cur_manifest.schema_version,
    ) == (sha, edition, model, ix.SCHEMA_VERSION):
        log.info("index %s is already current; nothing to do", cur)
        return cur or ""

    ex = extract(pdf)
    chunks = chunk(ex)
    if not chunks:
        raise IngestError("PDF outline sections contain no text")
    outline_cov, label_cov = _coverage(ex)
    texts = [c["text"] for c in chunks]
    key = hashlib.sha256("\0".join([sha, model, *texts]).encode()).hexdigest()[:24]
    vectors = embed_with_resume(store, client, key, texts, sleep)
    dims = {len(v) for v in vectors}
    if len(vectors) != len(chunks) or len(dims) != 1:
        raise IngestError("embedding results are inconsistent")
    manifest = ix.Manifest(
        schema_version=ix.SCHEMA_VERSION,
        edition=edition,
        pdf_sha256=sha,
        embedding_model=model,
        embedding_dims=dims.pop(),
        chunk_count=len(chunks),
        pages=len(ex.texts),
        outline_coverage=round(outline_cov, 4),
        page_label_coverage=round(label_cov, 4),
        created_utc=now().strftime("%Y%m%dT%H%M%SZ"),
    )
    version = ix.version_name(manifest)
    lines = (
        ix.Chunk(**c, embedding=[round(x, 6) for x in v]).model_dump_json()
        for c, v in zip(chunks, vectors, strict=True)
    )
    store.put(f"index/{version}/chunks.jsonl", "\n".join(lines).encode())
    store.put(f"index/{version}/manifest.json", manifest.model_dump_json().encode())
    store.put(ix.CURRENT, version.encode())  # atomic flip, only after a full write
    dropped = prune(store)
    for n in store.list(f"work/{key}/"):
        store.delete(n)
    log.info(
        "ingest done: version=%s chunks=%d outline_coverage=%.1f%% "
        "page_label_coverage=%.1f%% embedding_model=%s pruned=%d",
        version,
        manifest.chunk_count,
        outline_cov * 100,
        label_cov * 100,
        model,
        len(dropped),
    )
    return version


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(prog="archivist.ingest")
    ap.add_argument("--edition", required=True, help="edition and printing")
    ap.add_argument("--pdf", help="object name under source/ (default: the only PDF)")
    args = ap.parse_args(argv)
    try:
        from archivist.models import from_env

        bucket = os.environ.get("CORPUS_BUCKET")
        if not bucket:
            raise ConfigError("missing env: CORPUS_BUCKET")
        client = from_env()
        run(
            ix.GcsStore(bucket),
            client,
            args.edition,
            os.environ["EMBEDDING_MODEL_ID"],
            args.pdf,
        )
    except (IngestError, ConfigError) as e:
        log.error("ingest failed: %s", e)
        return 1
    except Exception as e:  # message may carry provider detail; log the type only
        log.error("ingest failed unexpectedly (%s)", type(e).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
