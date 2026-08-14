"""Compatibility façade over the first-class federated Notebook authority."""

from __future__ import annotations

import _repo


def _manager():
    return _repo.notebook_api().manager()


def _error(call):
    try:
        return call()
    except Exception as error:  # noqa: BLE001 - legacy tools return shaped errors.
        return {"error": str(error)}


def search(query, max_hits=40):
    def run():
        hits = _manager().search(query, limit=max_hits)
        return {"query": query, "count": len(hits),
                "hits": [{"file": row["path"], "line": row["line"], "text": row["text"]}
                         for row in hits]}
    return _error(run)


def read(relpath, limit=20000):
    def run():
        row = _manager().read(relpath, byte_budget=limit)
        content = row["body"] + ("\n…(truncated)" if row.get("truncated") else "")
        return {"file": row["path"], "content": content,
                "truncated": bool(row.get("truncated")), "bytes": row.get("bytes")}
    return _error(run)


def list_(limit=300):
    def run():
        result = _manager().list_metadata(limit=limit)
        return {"count": result["count"],
                "files": [row["path"] for row in result["entries"]],
                "truncated": result["truncated"]}
    return _error(run)


def capture(note_kind="fleeting", body="", title=None, source_ref=None,
            author=None, inbox_scope="", origin="cockpit",
            context_view=None, context_selection=None):
    def run():
        row = _manager().capture(
            note_kind=note_kind, body=body, title=title, source_ref=source_ref,
            author=author, inbox_scope=inbox_scope, origin=origin,
            context_view=context_view, context_selection=context_selection)
        return {"ok": True, "note_kind": note_kind, "relpath": row["path"],
                "bytes": row["bytes"], "ref": row["ref"]}
    return _error(run)
