"""Account-owned durable drafts, immutable package bytes and import previews."""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from typing import Any

from storage.migrations import Migration
from storage.relational import SQLiteRepository

from ..api.sharing import SharingConflictError, SharingUnavailable


_LOG = logging.getLogger(__name__)


SQL = """
CREATE TABLE oc_account_share_draft (
 id TEXT PRIMARY KEY, owner_ref TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=1),
 source_ref TEXT NOT NULL, source_kind TEXT NOT NULL, source_title TEXT NOT NULL,
 subject TEXT NOT NULL, body TEXT NOT NULL, recipients TEXT NOT NULL CHECK(json_valid(recipients)),
 attachments TEXT NOT NULL CHECK(json_valid(attachments)),
 selection TEXT NOT NULL CHECK(json_valid(selection)), package BLOB NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('draft','sending','sent','failed','unknown')),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 send_intent_id TEXT, intent TEXT CHECK(intent IS NULL OR json_valid(intent)),
 share_id TEXT, error TEXT
);
CREATE INDEX oc_account_share_draft_owner ON oc_account_share_draft(owner_ref,updated_at,id);
CREATE TABLE oc_account_share_preview (
 id TEXT PRIMARY KEY, owner_ref TEXT NOT NULL, digest TEXT NOT NULL, package BLOB NOT NULL,
 plan TEXT NOT NULL CHECK(json_valid(plan)), created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('ready','applying','applied','failed')),
 result TEXT CHECK(result IS NULL OR json_valid(result)), error TEXT
);
CREATE INDEX oc_account_share_preview_owner ON oc_account_share_preview(owner_ref,expires_at);
CREATE INDEX oc_account_share_preview_origin ON oc_account_share_preview(
 owner_ref,json_extract(plan,'$._origin.kind'),json_extract(plan,'$._origin.id'),created_at
);
"""

_FIELDS = frozenset({
    "source_ref", "source_kind", "source_title", "subject", "body", "recipients",
    "attachments", "selection", "package", "status", "updated_at", "send_intent_id", "intent",
    "share_id", "error",
})
_JSON = frozenset({"recipients", "attachments", "selection", "intent"})


def schema_contributions():
    return (Migration("account.sharing.v1", "account.sharing", 1, SQL, ("account.v5",)),)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _draft(row: Any) -> dict:
    value = dict(row)
    for name in _JSON:
        value[name] = json.loads(value[name]) if value[name] is not None else None
    value["package"] = bytes(value["package"]) if value["package"] is not None else b""
    return value


class SharingRepository(SQLiteRepository):
    @contextmanager
    def _read(self):
        try:
            with super()._read() as connection:
                yield connection
        except sqlite3.Error as error:
            _LOG.exception("account sharing SQL read failed")
            raise SharingUnavailable("sharing_storage_read_failed") from error

    @contextmanager
    def _write(self):
        try:
            with super()._write() as connection:
                yield connection
        except sqlite3.Error as error:
            _LOG.exception("account sharing SQL write failed")
            raise SharingUnavailable("sharing_storage_write_failed") from error

    def get(self, owner_ref: str, draft_id: str) -> dict:
        with self._read() as connection:
            row = connection.execute(
                "SELECT * FROM oc_account_share_draft WHERE id=? AND owner_ref=?",
                (draft_id, owner_ref),
            ).fetchone()
        if row is None:
            raise FileNotFoundError("share_draft_not_found")
        return _draft(row)

    def list(self, owner_ref: str) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT id,owner_ref,revision,source_ref,source_kind,source_title,subject,body,"
                "recipients,attachments,selection,NULL AS package,status,created_at,updated_at,"
                "send_intent_id,intent,share_id,error FROM oc_account_share_draft "
                "WHERE owner_ref=? ORDER BY updated_at DESC,id DESC LIMIT 100",
                (owner_ref,),
            ).fetchall()
        return [_draft(row) for row in rows]

    def create(self, value: dict) -> dict:
        names = ("id", "owner_ref", "revision", "source_ref", "source_kind", "source_title",
                 "subject", "body", "recipients", "attachments", "selection", "package", "status",
                 "created_at", "updated_at", "send_intent_id", "intent", "share_id", "error")
        arguments = tuple(
            _json(value[name]) if name in _JSON and value[name] is not None else value[name]
            for name in names
        )
        with self._write() as connection:
            count = connection.execute(
                "SELECT count(*) FROM oc_account_share_draft WHERE owner_ref=?", (value["owner_ref"],),
            ).fetchone()[0]
            if count >= 100:
                raise ValueError("share_draft_limit_reached_delete_unused_drafts")
            connection.execute(
                f"INSERT INTO oc_account_share_draft ({','.join(names)}) VALUES ({','.join('?' for _ in names)})",
                arguments,
            )
        return self.get(value["owner_ref"], value["id"])

    def update(self, owner_ref: str, draft_id: str, expected_revision: int, **changes: object) -> dict:
        if not changes or not set(changes) <= _FIELDS:
            raise ValueError("share_draft_update_fields_invalid")
        names = tuple(changes)
        values = tuple(
            _json(changes[name]) if name in _JSON and changes[name] is not None else changes[name]
            for name in names
        )
        with self._write() as connection:
            result = connection.execute(
                "UPDATE oc_account_share_draft SET revision=revision+1,"
                + ",".join(f"{name}=?" for name in names)
                + " WHERE id=? AND owner_ref=? AND revision=?",
                (*values, draft_id, owner_ref, expected_revision),
            )
            if result.rowcount != 1:
                exists = connection.execute(
                    "SELECT 1 FROM oc_account_share_draft WHERE id=? AND owner_ref=?",
                    (draft_id, owner_ref),
                ).fetchone()
                if exists is None:
                    raise FileNotFoundError("share_draft_not_found")
                raise SharingConflictError("share_draft_revision_conflict")
        return self.get(owner_ref, draft_id)

    def delete(self, owner_ref: str, draft_id: str, expected_revision: int) -> None:
        with self._write() as connection:
            row = connection.execute(
                "SELECT revision,status FROM oc_account_share_draft WHERE id=? AND owner_ref=?",
                (draft_id, owner_ref),
            ).fetchone()
            if row is None:
                raise FileNotFoundError("share_draft_not_found")
            if row["revision"] != expected_revision:
                raise SharingConflictError("share_draft_revision_conflict")
            if row["status"] in {"sending", "unknown"}:
                raise SharingConflictError("share_send_must_be_reconciled")
            connection.execute("DELETE FROM oc_account_share_draft WHERE id=? AND owner_ref=?",
                               (draft_id, owner_ref))

    def create_preview(self, value: dict) -> None:
        with self._write() as connection:
            connection.execute("DELETE FROM oc_account_share_preview WHERE expires_at<? AND state='ready'",
                               (value["created_at"],))
            count = connection.execute(
                "SELECT count(*) FROM oc_account_share_preview WHERE owner_ref=? AND state IN ('ready','applying')",
                (value["owner_ref"],),
            ).fetchone()[0]
            if count >= 10:
                raise ValueError("share_preview_limit_reached")
            connection.execute(
                "INSERT INTO oc_account_share_preview "
                "(id,owner_ref,digest,package,plan,created_at,expires_at,state) VALUES (?,?,?,?,?,?,?,'ready')",
                (value["id"], value["owner_ref"], value["digest"], value["package"],
                 _json(value["plan"]), value["created_at"], value["expires_at"]),
            )

    def get_preview(self, owner_ref: str, preview_id: str) -> dict:
        with self._read() as connection:
            row = connection.execute(
                "SELECT * FROM oc_account_share_preview WHERE id=? AND owner_ref=?",
                (preview_id, owner_ref),
            ).fetchone()
        if row is None:
            raise FileNotFoundError("share_preview_not_found")
        result = dict(row)
        result["package"] = bytes(result["package"])
        result["plan"] = json.loads(result["plan"])
        result["result"] = json.loads(result["result"]) if result["result"] is not None else None
        return result

    def origin_receipt(self, owner_ref: str, kind: str, identity: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT id,state,result,created_at,expires_at,"
                "json_extract(plan,'$._package_digest') AS package_digest "
                "FROM oc_account_share_preview WHERE owner_ref=? "
                "AND json_extract(plan,'$._origin.kind')=? AND json_extract(plan,'$._origin.id')=? "
                "ORDER BY CASE state WHEN 'applied' THEN 0 WHEN 'failed' THEN 1 "
                "WHEN 'applying' THEN 2 ELSE 3 END,julianday(created_at) DESC,id DESC LIMIT 1",
                (owner_ref, kind, identity),
            ).fetchone()
        if row is None:
            return None
        value = dict(row)
        value["result"] = json.loads(value["result"]) if value["result"] is not None else None
        return value

    def claim_preview(self, owner_ref: str, preview_id: str, digest: str, now: str) -> dict:
        with self._write() as connection:
            result = connection.execute(
                "UPDATE oc_account_share_preview SET state='applying' "
                "WHERE id=? AND owner_ref=? AND digest=? AND julianday(expires_at)>julianday(?) AND state='ready'",
                (preview_id, owner_ref, digest, now),
            )
            if result.rowcount != 1:
                raise SharingConflictError("share_preview_stale_or_already_applying")
        return self.get_preview(owner_ref, preview_id)

    def finish_preview(self, owner_ref: str, preview_id: str, *, result: dict | None = None,
                       error: str | None = None) -> None:
        with self._write() as connection:
            connection.execute(
                "UPDATE oc_account_share_preview SET state=?,result=?,error=?,package=X'' "
                "WHERE id=? AND owner_ref=? AND state='applying'",
                ("failed" if error is not None else "applied",
                 None if result is None else _json(result), error, preview_id, owner_ref),
            )


__all__ = ["SharingRepository", "schema_contributions"]
