"""Owner-scoped durable conversation index; answer bodies remain in Provider runs."""
from __future__ import annotations

import contextlib
import json
import re
import uuid
from datetime import datetime, timezone

from oc_app.persistence.object_db import connect, immediate_transaction

_ANCHORS = frozenset({"project", "workitem", "goal", "area", "idea"})
_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_MAX_SESSIONS = 200
_MAX_TURNS = 100


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _owner(principal: str) -> str:
    return principal if principal.startswith("principal://") else f"principal://{principal}"


def _anchor(value):
    if value is None: return None
    if not isinstance(value, dict): raise ValueError("anchor must be an object")
    kind, slug = value.get("kind"), value.get("slug")
    if kind not in _ANCHORS or not isinstance(slug, str) or not _SLUG.match(slug):
        raise ValueError("anchor kind or slug is invalid")
    result = {"kind": kind, "slug": slug.strip()}
    if isinstance(value.get("label"), str) and value["label"].strip(): result["label"] = value["label"].strip()[:80]
    return result


def _public(value: dict) -> dict:
    """Keep the former session response contract while making owner physical."""
    return {key: item for key, item in value.items() if key != "owner"}


def _ref(value: dict) -> dict:
    return {key: item for key, item in value.items() if key not in {"owner", "turns"}}


class ConversationRepository:
    def _migrate_legacy_sessions(self, db) -> None:
        """Import the old private ``session`` rows exactly once, if present.

        The tables intentionally coexist during rollout.  This makes the
        migration restart-safe and preserves browser deep links (``sess-*``)
        before the retired compatibility host is removed.
        """
        has_session = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='session'").fetchone()
        if has_session:
            db.execute("INSERT OR IGNORE INTO conversation(id,owner_ref,created_at,updated_at,doc) "
                       "SELECT id,owner_ref,created_at,updated_at,doc FROM session")

    def create(self, principal: str, runtime: str = "panel", anchor=None) -> dict:
        if runtime not in {"panel", "hermes"}: raise ValueError("runtime must be panel or hermes")
        stamp, owner = _now(), _owner(principal)
        row = {"schema_version": 1, "id": "sess-" + uuid.uuid4().hex[:24], "hermes_session_id": None,
               "runtime": runtime, "preview": "", "created_at": stamp, "updated_at": stamp,
               "flow_ids": [], "turns": [], "owner": principal}
        checked = _anchor(anchor)
        if checked: row["anchor"] = checked
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            db.execute("INSERT INTO conversation(id,owner_ref,created_at,updated_at,doc) VALUES(?,?,?,?,?)",
                       (row["id"], owner, stamp, stamp, json.dumps(row, ensure_ascii=False)))
            # Legacy contract evicts by creation order, rather than activity.
            db.execute("DELETE FROM conversation WHERE owner_ref=? AND id NOT IN (SELECT id FROM conversation WHERE owner_ref=? ORDER BY created_at DESC,id DESC LIMIT ?)", (owner, owner, _MAX_SESSIONS))
        return _public(row)

    def list(self, principal: str) -> dict:
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            rows = db.execute("SELECT doc FROM conversation WHERE owner_ref=? ORDER BY updated_at DESC", (_owner(principal),)).fetchall()
        values = [json.loads(row["doc"]) for row in rows]
        groups, order = {}, []
        for item in values:
            anchor = item.get("anchor") or None
            key = f"{anchor['kind']}:{anchor['slug']}" if anchor else ""
            if key not in groups: groups[key] = {"anchor": anchor, "sessions": []}; order.append(key)
            groups[key]["sessions"].append(_ref(item))
        return {"groups": [groups[key] for key in order if key] + [groups[key] for key in order if not key]}

    def get(self, principal: str, conversation_id: str) -> dict:
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            row = db.execute("SELECT doc FROM conversation WHERE id=? AND owner_ref=?", (conversation_id, _owner(principal))).fetchone()
        if row is None: raise KeyError("conversation not found")
        return _public(json.loads(row["doc"]))

    def append_turn(self, principal: str, conversation_id: str, question: str, run_id: str, flow_id: str | None = None) -> dict:
        text = str(question or "").strip()
        if not text or len(text) > 2000 or not str(run_id or "").strip(): raise ValueError("question and run_id are required")
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            row = db.execute("SELECT doc FROM conversation WHERE id=? AND owner_ref=?", (conversation_id, _owner(principal))).fetchone()
            if row is None: raise KeyError("conversation not found")
            value, stamp = json.loads(row["doc"]), _now()
            turn = {"question": text, "run_id": str(run_id), "at": stamp}
            if flow_id: turn["flow_id"] = str(flow_id)[:128]
            value["turns"] = list(value.get("turns") or [])[-(_MAX_TURNS - 1):] + [turn]
            if not value.get("preview"):
                preview = " ".join(text.split())[:60]
                value["preview"] = preview + "…" if len(" ".join(text.split())) > 60 else preview
            if flow_id and flow_id not in value.get("flow_ids", []): value["flow_ids"] = list(value.get("flow_ids") or []) + [str(flow_id)[:128]]
            value["updated_at"] = stamp
            db.execute("UPDATE conversation SET updated_at=?,doc=? WHERE id=? AND owner_ref=?", (stamp, json.dumps(value, ensure_ascii=False), conversation_id, _owner(principal)))
        return _public(value)

    def delete(self, principal: str, conversation_id: str) -> None:
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            if not db.execute("DELETE FROM conversation WHERE id=? AND owner_ref=?", (conversation_id, _owner(principal))).rowcount: raise KeyError("conversation not found")
