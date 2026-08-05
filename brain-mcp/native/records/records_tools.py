"""brain-mcp · records tools — metadata-only receipt index for Cockpit.

The index is append-only JSONL under ``hermes-home/memories/records``. It stores
only durable references and outcomes; answer text, card bodies, tool results and
memory content remain in their authoritative systems.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import threading
from contextlib import contextmanager


SCHEMA_VERSION = 1
INDEX_FILE = "index.jsonl"

_LOCK = threading.Lock()
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_REF = re.compile(r"^([a-z][a-z0-9+.-]*)://[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$")
_TARGET_SCHEMES = frozenset(("cockpit", "area", "goal", "project", "team", "memory",
                                                         "infra", "message", "kanban", "workitem"))
_EVIDENCE_SCHEMES = frozenset(("snapshot", "profile", "intent", "kanban", "repo",
                                                             "brain-mcp", "memory", "runlog", "records", "artifact",
                                                             "semantic", "https"))
_OUTCOMES = {
    "answer": frozenset(("answered", "degraded", "failed")),
    "change": frozenset(("applied", "failed")),
    "run": frozenset(("staged", "completed", "failed", "canceled")),
    "workitem": frozenset(("accepted", "canceled")),
}


class Rejected(ValueError):
    """The caller supplied a receipt outside the Records contract."""


class Corrupt(RuntimeError):
    """The durable index cannot be read without dropping audit evidence."""


def _home_for_caller():
    """当前调用者的家(ADR 0091 W1-c)。多家模式关 → 基础 home;拿不到 → None。

    与 `session_tools` / `workitem_store` 同款 —— `tenancy/home.py` 是"家从 1 个变 N 个"
    的**唯一**入口,直读 `HERMES_HOME` 就是绕过它。绕过的后果只在 `OC_MULTI_HOME=1`
    时显形:别人都分家了,这一份还在公共区,于是**看起来隔离了、实际没有**。
    """
    try:
        import principal_ctx
        import home as _home
        return _home.home_for(principal_ctx.current_or(None))
    except Exception:  # noqa: BLE001
        return None


def _root():
    base = os.environ.get("OC_RECORDS_ROOT")
    if not base:
        home = _home_for_caller() or os.environ.get("HERMES_HOME")
        base = (os.path.join(home, "memories", "records") if home else
                "~/workspace/one-creator/hermes-home/memories/records")
    return os.path.abspath(os.path.expanduser(base))


def _path():
    return os.path.join(_root(), INDEX_FILE)


def _timestamp(value):
    text = str(value or "").strip()
    try:
        parsed = datetime.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
    except ValueError as exc:
        raise Rejected("timestamp must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise Rejected("timestamp must include a timezone")
    return text


def _refs(values, field, schemes, required=True):
    if not isinstance(values, (list, tuple)):
        raise Rejected(f"{field} must be a list")
    if required and not values:
        raise Rejected(f"{field} must not be empty")
    if len(values) > 20:
        raise Rejected(f"{field} exceeds 20 refs")
    out = []
    for value in values:
        ref = str(value or "").strip()
        match = _REF.fullmatch(ref)
        if not match or match.group(1) not in schemes:
            raise Rejected(f"{field} contains an invalid semantic ref")
        if ref not in out:
            out.append(ref)
    return out


def _record(receipt_id, type, timestamp, actor, target_refs, outcome,
            evidence_refs, memory_ref=None):
    rid = str(receipt_id or "").strip()
    if not _ID.fullmatch(rid):
        raise Rejected("receipt_id must be a stable 1-128 character id")
    kind = str(type or "").strip()
    if kind not in _OUTCOMES:
        raise Rejected(f"type must be one of {sorted(_OUTCOMES)}")
    result = str(outcome or "").strip()
    if result not in _OUTCOMES[kind]:
        raise Rejected(f"outcome '{result}' is invalid for type '{kind}'")
    who = str(actor or "").strip()
    if not _ACTOR.fullmatch(who):
        raise Rejected("actor must be a stable machine-readable identity")
    memory = None
    if memory_ref is not None:
        memory = _refs([memory_ref], "memory_ref", frozenset(("memory",)))[0]
    record = {
        "schema_version": SCHEMA_VERSION,
        "receipt_id": rid,
        "type": kind,
        "timestamp": _timestamp(timestamp),
        "actor": who,
        "target_refs": _refs(target_refs, "target_refs", _TARGET_SCHEMES),
        "outcome": result,
        "evidence_refs": _refs(evidence_refs, "evidence_refs", _EVIDENCE_SCHEMES),
    }
    if memory is not None:
        record["memory_ref"] = memory
    return record


def _read_handle(handle):
    handle.seek(0)
    records = []
    try:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
                record = _record(
                    raw.get("receipt_id"), raw.get("type"), raw.get("timestamp"),
                    raw.get("actor"), raw.get("target_refs"), raw.get("outcome"),
                    raw.get("evidence_refs"), raw.get("memory_ref"))
            except (AttributeError, json.JSONDecodeError, Rejected) as exc:
                raise Corrupt(f"records index is corrupt at line {number}") from exc
            if raw != record:
                raise Corrupt(f"records index has unknown fields at line {number}")
            records.append(record)
    except OSError as exc:
        raise Corrupt("records index cannot be read") from exc
    return records


@contextmanager
def _locked_index(path):
    """Lock the shared index inode across Cockpit and Hermes containers."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        handle = open(path, "a+", encoding="utf-8", newline="\n")
    except OSError as exc:
        raise Corrupt("records index cannot be opened") from exc
    try:
        if os.name == "posix":
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield handle
    finally:
        if os.name == "posix":
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def append(receipt_id, type, timestamp, actor, target_refs, outcome,
           evidence_refs, memory_ref=None):
    """Idempotently append one metadata-only receipt.

    Reusing an id with identical data is a no-op. Reusing it with different data
    is rejected so retries cannot silently rewrite history.
    """
    record = _record(receipt_id, type, timestamp, actor, target_refs, outcome,
                     evidence_refs, memory_ref)
    path = _path()
    encoded = json.dumps(record, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    with _LOCK:
        with _locked_index(path) as handle:
            for existing in _read_handle(handle):
                if existing["receipt_id"] != record["receipt_id"]:
                    continue
                if existing != record:
                    raise Rejected("receipt_id already exists with different data")
                return {"ok": True, "deduped": True, "record": existing,
                        "ref": f"records://{record['receipt_id']}"}
            try:
                handle.seek(0, os.SEEK_END)
                handle.write(encoded + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            except OSError as exc:
                raise Corrupt("records index cannot be written") from exc
    return {"ok": True, "deduped": False, "record": record,
            "ref": f"records://{record['receipt_id']}"}


def list_(limit=200):
    """Return newest receipts first. A corrupt source fails as a whole."""
    try:
        maximum = int(limit)
    except (TypeError, ValueError) as exc:
        raise Rejected("limit must be an integer") from exc
    if maximum < 1 or maximum > 500:
        raise Rejected("limit must be between 1 and 500")
    with _LOCK:
        with _locked_index(_path()) as handle:
            records = _read_handle(handle)
    return {"records": list(reversed(records[-maximum:])), "count": len(records)}