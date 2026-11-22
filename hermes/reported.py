"""Durable ordered provider evidence outbox, independent of OC implementation."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
import os
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path

KINDS = frozenset({"capability", "definition", "run"})
IDENTIFIER = re.compile(r"[A-Za-z0-9_.:/-]{1,256}\Z")


def migrate_legacy_instance(
    path: Path,
    provider: str,
    legacy_instance: str,
    instance: str,
) -> bool:
    """Rebind an undelivered legacy outbox without losing queued evidence."""
    if not all(IDENTIFIER.fullmatch(value) for value in
               (provider, legacy_instance, instance)):
        raise ValueError("invalid provider identity")
    path = Path(path)
    if not path.exists():
        return False
    if not path.is_file() or path.is_symlink():
        raise ValueError("legacy outbox must be a regular file")
    db = sqlite3.connect(path, timeout=10)
    try:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"identity", "evidence", "snapshots"}.issubset(tables):
            raise ValueError("legacy outbox schema is incomplete")
        identities = db.execute("SELECT provider,instance FROM identity").fetchall()
        if identities == [(provider, instance)]:
            db.rollback()
            return False
        if identities != [(provider, legacy_instance)]:
            raise ValueError("outbox belongs to a different provider instance")
        if db.execute("SELECT COUNT(*) FROM evidence WHERE acknowledged!=0").fetchone()[0]:
            raise ValueError("delivered legacy evidence cannot be rebound")
        for table in ("receiver", "wire_reports"):
            if table in tables and db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                raise ValueError("delivery-bound legacy evidence cannot be rebound")
        rows = db.execute("SELECT sequence,payload FROM evidence ORDER BY sequence").fetchall()
        for sequence, raw in rows:
            payload = json.loads(raw)
            if (not isinstance(payload, dict) or payload.get("provider") != provider
                    or payload.get("instance") != legacy_instance):
                raise ValueError("legacy evidence identity does not match outbox")
            payload["instance"] = instance
            normalized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            db.execute("UPDATE evidence SET payload=?,digest=? WHERE sequence=?",
                       (normalized, hashlib.sha256(normalized.encode()).hexdigest(), sequence))
        if db.execute("SELECT COUNT(*) FROM snapshots WHERE sequence NOT IN "
                      "(SELECT sequence FROM evidence)").fetchone()[0]:
            raise ValueError("legacy snapshot references missing evidence")
        db.execute("UPDATE snapshots SET digest=(SELECT digest FROM evidence "
                   "WHERE evidence.sequence=snapshots.sequence)")
        db.execute("UPDATE identity SET instance=?", (instance,))
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


class EvidenceOutbox:
    @contextmanager
    def delivery_lock(self):
        """OS-owned lock: serializes processes and releases automatically on crash."""
        with open(str(self.path) + ".delivery.lock", "a+b") as lock:
            if os.name == "nt":
                import msvcrt
                lock.seek(0, 2)
                if not lock.tell():
                    lock.write(b"\0")
                    lock.flush()
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                if os.name == "nt":
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def __init__(self, path: Path, provider: str, instance: str):
        if not IDENTIFIER.fullmatch(provider) or not IDENTIFIER.fullmatch(instance):
            raise ValueError("invalid provider identity")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path, self.provider, self.instance = path, provider, instance
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS identity(provider TEXT, instance TEXT)")
            row = db.execute("SELECT provider, instance FROM identity").fetchone()
            if row and row != (provider, instance):
                raise ValueError("outbox belongs to a different provider instance")
            if not row:
                db.execute("INSERT INTO identity VALUES (?, ?)", (provider, instance))
            db.execute("""CREATE TABLE IF NOT EXISTS evidence(
                sequence INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT UNIQUE NOT NULL,
                digest TEXT NOT NULL, payload TEXT NOT NULL, acknowledged INTEGER NOT NULL DEFAULT 0)""")
            columns = {r[1] for r in db.execute("PRAGMA table_info(evidence)")}
            if "observed_at" not in columns:
                db.execute("ALTER TABLE evidence ADD COLUMN observed_at TEXT NOT NULL DEFAULT ''")
                db.execute("UPDATE evidence SET observed_at=? WHERE observed_at=''",
                           (datetime.now(timezone.utc).isoformat(),))
            db.execute("CREATE TABLE IF NOT EXISTS snapshots(kind TEXT,subject TEXT,digest TEXT,sequence INTEGER,PRIMARY KEY(kind,subject))")
        path.chmod(0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.execute("PRAGMA synchronous=FULL")
            with db:
                yield db
        finally:
            db.close()

    def put(self, event_key: str, kind: str, subject: str, facts: dict, *, snapshot=False) -> int:
        if kind not in KINDS or not IDENTIFIER.fullmatch(event_key) or not IDENTIFIER.fullmatch(subject):
            raise ValueError("invalid evidence identity")
        # Closed metadata contract: prompts, credentials, arbitrary bodies and paths never egress.
        allowed = {"state", "revision", "tool_count", "enabled", "alive", "model", "protocol",
                   "status", "input_tokens", "output_tokens", "total_tokens", "definition_id"}
        if not isinstance(facts, dict) or set(facts) - allowed:
            raise ValueError("unsupported evidence fields")
        for key, value in facts.items():
            if value is not None and not isinstance(value, (str, bool, int)):
                raise ValueError("evidence must contain scalar metadata")
            if isinstance(value, str) and (len(value) > 128 or "\n" in value):
                raise ValueError("metadata exceeds limits")
        payload = json.dumps({"schema": "provider-reported/1", "provider": self.provider,
                              "instance": self.instance, "kind": kind, "subject": subject,
                              "facts": facts}, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(payload.encode()).hexdigest()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if snapshot:
                last = db.execute("SELECT digest,sequence FROM snapshots WHERE kind=? AND subject=?",(kind,subject)).fetchone()
                if last and last[0] == digest:
                    return last[1]
                event_key = "snapshot:" + uuid.uuid4().hex
            row = db.execute("SELECT sequence, digest FROM evidence WHERE event_key=?", (event_key,)).fetchone()
            if row:
                if row[1] != digest:
                    raise ValueError("event id reused with different evidence")
                return row[0]
            number = db.execute("INSERT INTO evidence(event_key,digest,payload,observed_at) VALUES (?,?,?,?)",
                              (event_key, digest, payload, datetime.now(timezone.utc).isoformat())).lastrowid
            if snapshot:
                db.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?)",(kind,subject,digest,number))
            return number

    def pending(self, limit=100) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT sequence,event_key,digest,payload,observed_at FROM evidence WHERE acknowledged=0 ORDER BY sequence LIMIT ?",
                              (max(1, min(int(limit), 100)),)).fetchall()
        return [{**json.loads(payload), "sequence": sequence, "event_id": key, "digest": digest,
             "observed_at": observed_at}
            for sequence, key, digest, payload, observed_at in rows]

    def deliver_one(self, client, refs: dict, provider_id: str) -> bool:
        with self.delivery_lock():
            return self._deliver_locked(client, refs, provider_id)

    def _deliver_locked(self, client, refs: dict, provider_id: str) -> bool:
        from .resident_sender import report
        from .mcp_client import MCPClient
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS receiver(provider_id TEXT PRIMARY KEY)")
            existing = db.execute("SELECT provider_id FROM receiver").fetchone()
            if existing and existing[0] != provider_id:
                raise ValueError("outbox is bound to a different registered Provider")
            if not existing:
                db.execute("INSERT INTO receiver VALUES (?)", (provider_id,))
            db.execute("""CREATE TABLE IF NOT EXISTS wire_reports(
                evidence_sequence INTEGER PRIMARY KEY, kind TEXT NOT NULL,
                target_ref TEXT NOT NULL, wire_sequence INTEGER NOT NULL,
                tool_ref TEXT NOT NULL, arguments TEXT NOT NULL, payload_digest TEXT NOT NULL,
                UNIQUE(kind,target_ref,wire_sequence))""")
            # Preserve accepted legacy rows when upgrading an existing outbox.
            for sequence, key, digest, payload, observed in db.execute(
                "SELECT sequence,event_key,digest,payload,observed_at FROM evidence "
                "WHERE acknowledged=1 AND sequence NOT IN (SELECT evidence_sequence FROM wire_reports)"
            ).fetchall():
                old = {**json.loads(payload), "sequence": sequence, "event_id": key,
                       "digest": digest, "observed_at": observed}
                if old["kind"] not in KINDS:
                    continue
                args, kind, target, expected = report(old, provider_id)
                db.execute("INSERT INTO wire_reports VALUES (?,?,?,?,?,?,?)",
                    (sequence, kind, target, sequence, refs[old["kind"]],
                     json.dumps(args, sort_keys=True), expected))
        rows = self.pending(1)
        if not rows:
            return False
        row = rows[0]
        if row["kind"] not in KINDS:
            # OC retired this report kind (Connections); queued evidence is dropped.
            with self.connect() as db:
                db.execute("UPDATE evidence SET acknowledged=1 WHERE sequence=?", (row["sequence"],))
            return True
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            wire = db.execute("SELECT kind,target_ref,wire_sequence,tool_ref,arguments,payload_digest "
                              "FROM wire_reports WHERE evidence_sequence=?", (row["sequence"],)).fetchone()
            if wire is None:
                _, kind, target, _ = report(row, provider_id)
                number = db.execute("SELECT COALESCE(MAX(wire_sequence),0)+1 FROM wire_reports "
                                    "WHERE kind=? AND target_ref=?", (kind, target)).fetchone()[0]
                args, kind, target, expected_digest = report({**row, "sequence": number}, provider_id)
                wire = (kind, target, number, refs[row["kind"]],
                        json.dumps(args, sort_keys=True), expected_digest)
                db.execute("INSERT INTO wire_reports VALUES (?,?,?,?,?,?,?)", (row["sequence"], *wire))
        kind, target, number, tool_ref, arguments, expected_digest = wire
        if refs[row["kind"]] != tool_ref:
            raise ValueError("persisted evidence tool ref changed")
        result = MCPClient.content(client.invoke(tool_ref, json.loads(arguments)))
        ack = result.get("receipt", {})
        if (result.get("ok") is not True or not isinstance(ack, dict)
            or type(ack.get("sequence")) is not int or ack != {
            "kind": kind, "target_ref": target, "sequence": number,
            "payload_digest": expected_digest,
        }):
            raise ValueError("missing matching durable evidence acknowledgement")
        with self.connect() as db:
            db.execute("UPDATE evidence SET acknowledged=1 WHERE sequence=? AND digest=?",
                       (row["sequence"], row["digest"]))
        return True
