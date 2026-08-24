"""Metadata-only, owner-scoped receipt ledger policy."""
from __future__ import annotations

from datetime import datetime
import json
import re

from oc_app.persistence.object_db import connect, immediate_transaction


class ReceiptRejected(ValueError):
    """The submitted receipt is outside the durable audit contract."""


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$")
_REF = re.compile(r"^([a-z][a-z0-9+.-]*)://[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}$")
_OUTCOMES = {
    "answer": frozenset(("answered", "degraded", "failed")),
    "change": frozenset(("applied", "failed")),
    "run": frozenset(("staged", "completed", "failed", "canceled")),
    "workitem": frozenset(("accepted", "canceled")),
    "distribution": frozenset(("prepared", "applied", "verified", "rolled_back", "failed")),
}
_TARGET_SCHEMES = frozenset(("cockpit", "area", "goal", "project", "team", "memory", "infra", "message", "kanban", "workitem", "project-intent", "distribution"))
_EVIDENCE_SCHEMES = frozenset(("snapshot", "profile", "intent", "kanban", "repo", "work", "oc-app", "memory", "runlog", "records", "artifact", "semantic", "https"))


def _timestamp(value: object) -> str:
    text = str(value or "").strip()
    try:
        parsed = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
    except ValueError as error:
        raise ReceiptRejected("timestamp must be ISO-8601") from error
    if parsed.tzinfo is None:
        raise ReceiptRejected("timestamp must include a timezone")
    return text


def _refs(value: object, field: str, schemes: frozenset[str]) -> list[str]:
    if not isinstance(value, list) or not value or len(value) > 20:
        raise ReceiptRejected(f"{field} must be a non-empty list of at most 20 refs")
    result: list[str] = []
    for raw in value:
        ref = str(raw or "").strip()
        match = _REF.fullmatch(ref)
        if not match or match.group(1) not in schemes:
            raise ReceiptRejected(f"{field} contains an invalid semantic ref")
        if ref not in result:
            result.append(ref)
    return result


def _document(*, receipt_id: object, type: object, timestamp: object, actor: object,
              target_refs: object, outcome: object, evidence_refs: object,
              memory_ref: object = None) -> dict:
    rid, kind, result, who = (str(receipt_id or "").strip(), str(type or "").strip(),
                              str(outcome or "").strip(), str(actor or "").strip())
    if not _ID.fullmatch(rid): raise ReceiptRejected("receipt_id must be a stable 1-128 character id")
    if kind not in _OUTCOMES or result not in _OUTCOMES[kind]: raise ReceiptRejected("invalid receipt type or outcome")
    if not _ACTOR.fullmatch(who): raise ReceiptRejected("actor must be a stable machine-readable identity")
    record = {"schema_version": 1, "receipt_id": rid, "type": kind, "timestamp": _timestamp(timestamp),
              "actor": who, "target_refs": _refs(target_refs, "target_refs", _TARGET_SCHEMES),
              "outcome": result, "evidence_refs": _refs(evidence_refs, "evidence_refs", _EVIDENCE_SCHEMES)}
    if memory_ref is not None:
        record["memory_ref"] = _refs([memory_ref], "memory_ref", frozenset(("memory",)))[0]
    return record


def append_receipt(*, owner_ref: str, **payload: object) -> dict:
    """Append once, or prove an identical owner-scoped retry is idempotent."""
    record = _document(**payload)
    encoded = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with connect() as connection, immediate_transaction(connection):
        existing = connection.execute("SELECT doc,owner_ref FROM record WHERE id=?", (record["receipt_id"],)).fetchone()
        if existing is not None:
            if existing["owner_ref"] != owner_ref or existing["doc"] != encoded:
                raise ReceiptRejected("receipt_id already exists with different content or owner")
            return {"ok": True, "deduped": True, "record": record, "ref": f"records://{record['receipt_id']}"}
        connection.execute("INSERT INTO record(id,owner_ref,at,kind,target_ref,outcome,doc) VALUES(?,?,?,?,?,?,?)",
                           (record["receipt_id"], owner_ref, record["timestamp"], record["type"],
                            record["target_refs"][0], record["outcome"], encoded))
    return {"ok": True, "deduped": False, "record": record, "ref": f"records://{record['receipt_id']}"}
