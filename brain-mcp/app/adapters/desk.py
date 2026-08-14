"""Bounded shallow metadata projection for the authenticated principal's Desk."""
from __future__ import annotations

import egress as W
from kernel import storage_port


def index(*, principal=None, limit=50):
    owner = storage_port.principal(principal)
    result = storage_port.desk(owner, audit=None).list_metadata("", limit=limit)
    entries = [{"ref": row.get("ref"), "name": row.get("name"),
                "kind": row.get("kind"), "size": max(0, int(row.get("size") or 0)),
                "mtime": int(row.get("mtime_ns") or 0), "mime": row.get("mime_type")}
               for row in result.get("entries") or []]
    return W.desk_snapshot({"root_ref": result.get("ref"), "entries": entries,
                            "truncated": result.get("truncated")})
