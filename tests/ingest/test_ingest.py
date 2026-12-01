import logging

import pytest

from archivist import index as ix
from archivist import ingest as ing
from archivist.models import ConfigError
from tests.fakes import EMBED, FakeClock, FakeStore, make_client
from tests.ingest.pdfs import build

OK = '{"text": "ok"}'  # FakeTransport sentinel: default vectors
EDITION = "Fictional Handbook, 1st printing"


def store_with(pdf):
    return FakeStore({"source/book.pdf": pdf})


def go(store, client=None, clock=None, **kw):
    clock = clock or FakeClock()
    client = client or make_client(clock=clock)[0]
    return ing.run(
        store, client, kw.pop("edition", EDITION), kw.pop("model", EMBED),
        now=clock, sleep=clock.advance, **kw,
    )  # fmt: skip


def test_ac1_chunks_have_chapter_section_and_printed_label():
    store = store_with(build())
    idx = ix.load_index(store, go(store))
    got = {(c.chapter, c.section, c.page_start, c.page_end) for c in idx.chunks}
    assert got == {
        ("Preface", "Preface", "i", "ii"),
        ("Chapter One", "1.1 Alpha", "1", "1"),
        ("Chapter One", "1.2 Beta", "2", "3"),
        ("Chapter Two", "Chapter Two", "4", "4"),
        ("Chapter Two", "2.1 Gamma", "5", "5"),
    }
    by_section = {c.section: c for c in idx.chunks}
    assert "pg2" in by_section["1.1 Alpha"].text
    assert by_section["Preface"].page_start == "i"


def test_ac1_roman_offset_and_chunk_ids():
    store = store_with(build())
    idx = ix.load_index(store, go(store))
    assert [c.id for c in idx.chunks] == [f"c{i:05d}" for i in range(1, 6)]
    assert idx.manifest.pages == 7
    assert idx.manifest.page_label_coverage == 1.0
    assert idx.manifest.outline_coverage == 1.0


def test_small_chunks_split_within_section_with_page_range():
    ex = ing.extract(build())
    parts = ing.chunk(ex, words=8, overlap=2)
    s12 = [p for p in parts if p["section"] == "1.2 Beta"]
    assert len(s12) > 2
    assert s12[0]["page_start"] == "2" and s12[-1]["page_end"] == "3"


@pytest.mark.parametrize(
    "pdf,msg",
    [
        (build(labels=False), "no printed page labels"),
        (build(outline=False), "no outline"),
        (b"%PDF-1.4 not really", "could not be read"),
        (b"", "could not be read"),
    ],
)
def test_ac2_bad_pdf_fails_with_message_and_writes_nothing(pdf, msg):
    store = store_with(pdf)
    with pytest.raises(ing.IngestError, match=msg):
        go(store)
    assert store.puts == []


def test_ac3_current_flips_last_and_manifest_records_provenance():
    store = store_with(build())
    version = go(store)
    assert store.puts[-1] == ix.CURRENT
    assert store.puts.index(f"index/{version}/manifest.json") < len(store.puts) - 1
    m = ix.read_manifest(store, version)
    assert (m.edition, m.embedding_model) == (EDITION, EMBED)
    assert len(m.pdf_sha256) == 64 and version.startswith(m.pdf_sha256)


def test_ac4_embedding_model_mismatch_refused_before_any_write():
    store = store_with(build())
    with pytest.raises(ing.IngestError, match="EMBEDDING_MODEL_ID"):
        go(store, model="some-other-model")
    assert store.puts == []


def test_ac5_log_has_counts_and_no_corpus_text(caplog):
    store = store_with(build())
    with caplog.at_level(logging.INFO, logger="archivist.ingest"):
        go(store)
    text = caplog.text
    assert "chunks=5" in text and "outline_coverage=100.0%" in text
    assert "page_label_coverage=100.0%" in text and f"embedding_model={EMBED}" in text
    assert "pg2" not in text and "w2x1" not in text


def test_ac6_retention_keeps_last_three_after_flip():
    store = store_with(build())
    clock = FakeClock()
    versions = []
    for i in range(5):
        clock.advance(60)
        versions.append(go(store, clock=clock, edition=f"ed{i}"))
    present = {n.split("/")[1] for n in store.list("index/") if n.count("/") >= 2}
    assert present == set(versions[-3:])
    assert ix.current_version(store) == versions[-1]


def test_idempotent_rerun_writes_nothing():
    store = store_with(build())
    v = go(store)
    n = len(store.puts)
    assert go(store) == v and len(store.puts) == n


def test_busy_is_retried_with_backoff_then_succeeds():
    from archivist.models import ModelFailure

    clock = FakeClock()
    client, tr = make_client({EMBED: [ModelFailure("rate"), OK]}, clock)
    store = store_with(build())
    go(store, client=client, clock=clock)
    assert tr.count(EMBED) == 2 and ix.current_version(store)


def test_busy_beyond_bounded_wait_fails_and_keeps_progress(monkeypatch):
    from archivist.models import ModelFailure

    monkeypatch.setattr(ing, "EMBED_BATCH", 3)  # 5 chunks -> 2 batches
    clock = FakeClock()
    # first batch ok, then the model stays unavailable
    client, tr = make_client({EMBED: [OK, ModelFailure("quota")]}, clock)
    store = store_with(build())
    with pytest.raises(ing.IngestError, match="busy"):
        go(store, client=client, clock=clock)
    assert not store.get(ix.CURRENT)
    assert len(store.list("work/")) == 1  # batch 0 persisted
    # rerun resumes: only the unfinished batch is embedded
    client2, tr2 = make_client(clock=clock)
    clock.advance(24 * 3600)
    go(store, client=client2, clock=clock)
    assert tr2.count(EMBED) == 1
    assert store.list("work/") == []


def test_chunk_batches_never_exceed_100(monkeypatch):
    client, tr = make_client()
    store = FakeStore()
    texts = [f"t{i}" for i in range(250)]
    ing.embed_with_resume(store, client, "k", texts)
    assert len(store.list("work/k/")) == 3


def test_main_exits_nonzero_on_failure(monkeypatch, caplog):
    monkeypatch.delenv("CORPUS_BUCKET", raising=False)
    assert ing.main(["--edition", "x"]) == 1
    assert "CORPUS_BUCKET" in caplog.text


def test_main_requires_edition():
    with pytest.raises(SystemExit) as e:
        ing.main([])
    assert e.value.code != 0


def test_main_unexpected_error_is_nonzero_without_message(monkeypatch, caplog):
    monkeypatch.setenv("CORPUS_BUCKET", "b")
    monkeypatch.setattr(ix, "GcsStore", lambda b: 1 / 0)
    monkeypatch.setattr("archivist.models.from_env", lambda: object())
    assert ing.main(["--edition", "x"]) == 1
    assert "ZeroDivisionError" in caplog.text


def test_config_error_is_nonzero(monkeypatch):
    def boom():
        raise ConfigError("missing env: GEMINI_API_KEY")

    monkeypatch.setenv("CORPUS_BUCKET", "b")
    monkeypatch.setattr("archivist.models.from_env", boom)
    assert ing.main(["--edition", "x"]) == 1


def test_loader_rejects_incomplete_and_wrong_schema():
    store = FakeStore({ix.CURRENT: b"abc-20260101T000000Z"})
    with pytest.raises(ix.IndexLoadError, match="incomplete"):
        ix.load_index(store)
    with pytest.raises(ix.IndexLoadError, match="no current"):
        ix.load_index(FakeStore())


def test_gcs_store_roundtrip_with_fake_bucket():
    class Blob:
        def __init__(self, bucket, name):
            self.b, self.name = bucket, name

        def exists(self):
            return self.name in self.b.d

        def download_as_bytes(self):
            return self.b.d[self.name]

        def upload_from_string(self, data):
            self.b.d[self.name] = data

        def delete(self):
            del self.b.d[self.name]

    class Bucket:
        d: dict = {}

        def blob(self, name):
            return Blob(self, name)

        def list_blobs(self, prefix):
            return [Blob(self, n) for n in self.d if n.startswith(prefix)]

    class Client:
        def bucket(self, name):
            return Bucket()

    s = ix.GcsStore("b", client=Client())
    assert s.get("x") is None
    s.put("a/x", b"1")
    assert s.get("a/x") == b"1" and s.list("a/") == ["a/x"]
    s.delete("a/x")
    assert s.list("a/") == []
