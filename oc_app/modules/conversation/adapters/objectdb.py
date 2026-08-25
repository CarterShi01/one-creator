"""Owner-scoped durable conversation index; answer bodies remain in Provider runs."""
from __future__ import annotations

import contextlib
import json
import uuid
from datetime import datetime, timezone

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain import append_turn as decide_append_turn
from ..domain import new_conversation, owner_ref, public, summary

_MAX_SESSIONS = 200


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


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
        stamp, owner = _now(), owner_ref(principal)
        row = new_conversation("sess-" + uuid.uuid4().hex[:24], principal, runtime, anchor, stamp)
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            db.execute("INSERT INTO conversation(id,owner_ref,created_at,updated_at,doc) VALUES(?,?,?,?,?)",
                       (row["id"], owner, stamp, stamp, json.dumps(row, ensure_ascii=False)))
            # Legacy contract evicts by creation order, rather than activity.
            db.execute("DELETE FROM conversation WHERE owner_ref=? AND id NOT IN (SELECT id FROM conversation WHERE owner_ref=? ORDER BY created_at DESC,id DESC LIMIT ?)", (owner, owner, _MAX_SESSIONS))
        return public(row)

    def list(self, principal: str) -> dict:
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            rows = db.execute("SELECT doc FROM conversation WHERE owner_ref=? ORDER BY updated_at DESC", (owner_ref(principal),)).fetchall()
        values = [json.loads(row["doc"]) for row in rows]
        groups, order = {}, []
        for item in values:
            anchor = item.get("anchor") or None
            key = f"{anchor['kind']}:{anchor['slug']}" if anchor else ""
            if key not in groups: groups[key] = {"anchor": anchor, "sessions": []}; order.append(key)
            groups[key]["sessions"].append(summary(item))
        return {"groups": [groups[key] for key in order if key] + [groups[key] for key in order if not key]}

    def get(self, principal: str, conversation_id: str) -> dict:
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            row = db.execute("SELECT doc FROM conversation WHERE id=? AND owner_ref=?", (conversation_id, owner_ref(principal))).fetchone()
        if row is None: raise KeyError("conversation not found")
        return public(json.loads(row["doc"]))

    def append_turn(self, principal: str, conversation_id: str, question: str, run_id: str, flow_id: str | None = None) -> dict:
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            row = db.execute("SELECT doc FROM conversation WHERE id=? AND owner_ref=?", (conversation_id, owner_ref(principal))).fetchone()
            if row is None: raise KeyError("conversation not found")
            stamp = _now()
            value = decide_append_turn(json.loads(row["doc"]), question, run_id, flow_id, stamp)
            db.execute("UPDATE conversation SET updated_at=?,doc=? WHERE id=? AND owner_ref=?", (stamp, json.dumps(value, ensure_ascii=False), conversation_id, owner_ref(principal)))
        return public(value)

    def delete(self, principal: str, conversation_id: str) -> None:
        with contextlib.closing(connect()) as db, immediate_transaction(db):
            self._migrate_legacy_sessions(db)
            if not db.execute("DELETE FROM conversation WHERE id=? AND owner_ref=?", (conversation_id, owner_ref(principal))).rowcount: raise KeyError("conversation not found")
