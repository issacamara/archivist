"""archivist.entries: saved entries (SAD Entries store, ADR-003).

Layout: Firestore `entries/{id}` with {question, answer, citation, created_at,
updated_at, schema_version: 1}. Single owner (SAD): access is gated by the allowed-
principals guard in archivist.api, so the principal is not stored. Ids are server-made
uuid4 hex. The store interface (`create`, `list`, `update`, `delete`) has a Firestore
implementation and an in-memory fake in tests.
"""

import re
import uuid
from datetime import UTC, datetime
from typing import Protocol

from fastapi import FastAPI, Request, Response

from archivist.api import ApiError, EntryCreate, EntryUpdate

SCHEMA_VERSION = 1
MAX_CITATION_IDS = 20  # one answer cites a handful of passages
LIST_LIMIT = 500  # BR-006 expects under 200 entries; no paging needed
_ID = re.compile(r"[0-9a-f]{32}")


class EntryStore(Protocol):
    def create(self, entry_id: str, doc: dict) -> None: ...
    def list(self, limit: int) -> list[dict]:
        """Docs with `id`, newest created_at first, ties by id descending."""
        ...

    def update(self, entry_id: str, fields: dict) -> dict | None:
        """Atomic: the updated doc, or None if it does not exist."""
        ...

    def delete(self, entry_id: str) -> bool:
        """Atomic: True if a document was removed, False if it did not exist."""
        ...


class FirestoreStore:
    def __init__(self, project: str | None = None):
        from google.cloud import firestore  # runtime dependency, imported lazily

        self._fs = firestore
        self._col = firestore.Client(project=project).collection("entries")

    def create(self, entry_id, doc):
        self._col.document(entry_id).create(doc)  # fails if the id exists

    def list(self, limit):
        q = self._col.order_by("created_at", direction=self._fs.Query.DESCENDING)
        return [{**d.to_dict(), "id": d.id} for d in q.limit(limit).stream()]

    def update(self, entry_id, fields):
        from google.api_core.exceptions import NotFound

        ref = self._col.document(entry_id)
        try:
            ref.update(fields)  # precondition exists=True: atomic vs. delete
        except NotFound:
            return None
        snap = ref.get()
        return {**snap.to_dict(), "id": snap.id} if snap.exists else None

    def delete(self, entry_id):
        from google.api_core.exceptions import NotFound

        try:
            self._col.document(entry_id).delete(
                option=self._fs.Client.write_option(exists=True)
            )
        except NotFound:
            return False
        return True


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _view(doc: dict) -> dict:
    return {
        "id": doc["id"],
        "question": doc["question"],
        "answer": doc["answer"],
        "citation": doc["citation"],
        "created_at": _iso(doc["created_at"]),
        "updated_at": _iso(doc["updated_at"]),
    }


def _now() -> datetime:
    # millisecond precision so what is stored equals what the API returns
    now = datetime.now(UTC)
    return now.replace(microsecond=now.microsecond // 1000 * 1000)


def build_citation(passages) -> list[dict]:
    """One citation per (chapter, section): printed page or first-last range."""
    groups: dict[tuple[str, str], list] = {}
    for p in passages:
        groups.setdefault((p.chapter, p.section), []).append(p)
    out = []
    for (chapter, section), ps in groups.items():
        start, end = ps[0].page_start, ps[-1].page_end
        out.append(
            {
                "chapter": chapter,
                "section": section,
                "page": start if start == end else f"{start}-{end}",
                "chunk_ids": [p.id for p in ps],
            }
        )
    return out


def install(app: FastAPI, store: EntryStore | None, project: str | None = None) -> None:
    """Register /api/entries routes. A None store is built on first use (Firestore)."""
    holder = {"store": store}

    def get_store() -> EntryStore:
        if holder["store"] is None:
            holder["store"] = FirestoreStore(project)
        return holder["store"]

    def call(fn, *args):
        """Store errors become a generic 503; no Firestore text is ever returned."""
        try:
            return fn(*args)
        except Exception:
            raise ApiError(503, "internal", "Saved entries are unavailable. Try again.")

    def check_id(entry_id: str) -> None:
        if not _ID.fullmatch(
            entry_id
        ):  # cannot exist; also keeps odd ids off Firestore
            raise ApiError(404, "not_found", "Entry not found.")

    @app.get("/api/entries")
    def list_entries():
        docs = call(lambda: get_store().list(LIST_LIMIT))
        return [_view(d) for d in docs]

    @app.post("/api/entries", status_code=201)
    def create_entry(body: EntryCreate, request: Request):
        ids = list(dict.fromkeys(body.citation_ids))  # drop duplicates, keep order
        if len(ids) > MAX_CITATION_IDS:
            raise ApiError(400, "validation", "Invalid request: citation_ids")
        retriever = request.app.state.index.retriever
        if retriever is None:
            raise ApiError(503, "not_ready", "The book index is not ready.")
        passages = retriever.get_many(ids)
        if len(passages) != len(ids):  # unknown id: never trust client text
            raise ApiError(400, "validation", "Invalid request: citation_ids")
        now = _now()
        doc = {
            "question": body.question,
            "answer": body.answer,
            "citation": build_citation(passages),
            "created_at": now,
            "updated_at": now,
            "schema_version": SCHEMA_VERSION,
        }
        entry_id = uuid.uuid4().hex
        call(lambda: get_store().create(entry_id, doc))
        return _view({**doc, "id": entry_id})

    @app.patch("/api/entries/{entry_id}")
    def update_entry(entry_id: str, body: EntryUpdate):
        check_id(entry_id)
        fields = body.model_dump(exclude_unset=True)
        fields["updated_at"] = _now()
        doc = call(lambda: get_store().update(entry_id, fields))
        if doc is None:
            raise ApiError(404, "not_found", "Entry not found.")
        return _view(doc)

    @app.delete("/api/entries/{entry_id}", status_code=204)
    def delete_entry(entry_id: str):
        check_id(entry_id)
        if not call(lambda: get_store().delete(entry_id)):
            raise ApiError(404, "not_found", "Entry not found.")
        return Response(status_code=204)
