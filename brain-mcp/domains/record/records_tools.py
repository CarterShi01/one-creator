"""brain-mcp · records tools -- metadata-only receipt ledger for
Cockpit.

The source of truth moved from an append-only JSONL file to `oc.db`'s
`record` table; **the public surface is unchanged, byte-for-byte**
(`append(receipt_id, type, timestamp, actor, target_refs, outcome,
evidence_refs, memory_ref=None)`, `list_(limit=200)`, error types
`Rejected` / `Corrupt`).

## What stayed semantically the same

- `append()` is idempotent: the same id with identical content is a
  no-op; the same id with different content is `Rejected`.
- Only a fixed set of fields is persisted
  (`schema_version/receipt_id/type/timestamp/actor/target_refs/outcome/evidence_refs[/memory_ref]`)
  -- answer text, card content, and memory content never enter this
  ledger; that restriction is the entire reason it exists as a
  metadata-only index.

## One semantic change made **deliberately**

The old implementation's `list_()` read the **entire file** every time
and validated **every line**, and any single bad line made the whole
call raise `Corrupt` -- reflecting a stance that an audit ledger is
either fully trustworthy or loudly broken, at the cost of O(total row
count).

The new implementation only queries and validates **the page it
actually returns** (`ORDER BY seq DESC LIMIT N`). This isn't cutting
corners: the write path already validates every record through
`_record()` before it's inserted, and a database isn't nearly as easy
to bypass as "any process can `open(path, 'a')` and append a line of
garbage" -- bypassing the write path to edit a database row directly is
much harder than bypassing a file lock to `open(...).write()`. As a
result, corruption outside the returned window goes from being
"detected on every call" to "producing no active signal" -- that's a
**known, documented** tradeoff, not an oversight.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import os
import re
import secrets
import sys

_STORE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "store")
if _STORE_DIR not in sys.path:
    sys.path.insert(0, _STORE_DIR)

import oc_store  # noqa: E402


SCHEMA_VERSION = 1
INDEX_FILE = "index.jsonl"          # export filename, kept for tests/tooling to reference (no longer the source-of-truth path)

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_CONFIRMATION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_CONFIRMATION_PREFIX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_APPROVAL_SOURCE = re.compile(r"^(command:/|cockpit:)[a-z][a-z0-9-]{0,31}$")
_REF = re.compile(r"^([a-z][a-z0-9+.-]*)://[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$")
_TARGET_SCHEMES = frozenset(("cockpit", "area", "goal", "project", "team", "memory",
                                                         "infra", "message", "kanban", "workitem",
                                                         "project-intent"))
_EVIDENCE_SCHEMES = frozenset(("snapshot", "profile", "intent", "kanban", "repo", "work",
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


def _db():
    """Test isolation: `OC_RECORDS_DB` pins the database path directly (a
    peer of the old `OC_RECORDS_ROOT`). When unset, falls back to
    `oc_store`'s default resolution (which follows the principal/home).
    """
    override = os.environ.get("OC_RECORDS_DB")
    return os.path.abspath(os.path.expanduser(override)) if override else None


def _conn():
    return oc_store.connect_closing(_db())


def _root():
    """Compatibility shim for isolated tests.

    Production returns the single central database path; tenant isolation is
    an `owner_ref` row predicate, never a caller-selected physical root.
    """
    return _db() or oc_store.db_path()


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


def _decode_row(row):
    """Row -> record dict. Malformed JSON or an unknown field -> `Corrupt` (same semantics as the old implementation)."""
    try:
        raw = json.loads(row["doc"])
    except (TypeError, ValueError) as exc:
        raise Corrupt(f"records index is corrupt at receipt {row['id']!r}") from exc
    try:
        record = _record(
            raw.get("receipt_id"), raw.get("type"), raw.get("timestamp"),
            raw.get("actor"), raw.get("target_refs"), raw.get("outcome"),
            raw.get("evidence_refs"), raw.get("memory_ref"))
    except (AttributeError, Rejected) as exc:
        raise Corrupt(f"records index is corrupt at receipt {row['id']!r}") from exc
    if raw != record:
        raise Corrupt(f"records index has unknown fields at receipt {row['id']!r}")
    return record


def _caller():
    """The principal for this call. **When it can't be determined, that's
    anonymous (`""`), never a fallback to the founder.**

    A hard project rule: "unrecognized identity means anonymous, not
    the founder. Any default that falls back to the founder is a
    disaster."
    """
    try:
        import principal_ctx
        return str(principal_ctx.current_or("") or "")
    except Exception:  # noqa: BLE001 -- bare host / tenancy not wired up
        return ""


def _owner_ref():
    return oc_store.owner_ref(_caller())


def append(receipt_id, type, timestamp, actor, target_refs, outcome,
           evidence_refs, memory_ref=None):
    """Idempotently append one metadata-only receipt.

    Reusing an id with identical data is a no-op. Reusing it with different data
    is rejected so retries cannot silently rewrite history.

    This also writes an `owner_ref` column, **determined by caller
      identity, never by an argument**. `actor` and `owner_ref` are not the
      same thing: the former is "who did this" (which might be
      `agent://cto`), the latter is "who this record belongs to" (always
      a principal). Conflating them would leave a receipt for "an agent
      acting on A's behalf" with no real owner.
    """
    record = _record(receipt_id, type, timestamp, actor, target_refs, outcome,
                     evidence_refs, memory_ref)
    encoded = json.dumps(record, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    targets = record["target_refs"]
    with _conn() as conn:
        with oc_store.txn(conn):
            existing = conn.execute(
                "SELECT doc,owner_ref FROM record WHERE id=?",
                (record["receipt_id"],)).fetchone()
            if existing is not None:
                if str(existing["owner_ref"]) != _owner_ref():
                    raise Rejected("receipt_id already exists for another owner")
                current = json.loads(existing["doc"])
                if current != record:
                    raise Rejected("receipt_id already exists with different data")
                return {"ok": True, "deduped": True, "record": current,
                        "ref": f"records://{record['receipt_id']}"}
            conn.execute(
                "INSERT INTO record(id,owner_ref,at,kind,target_ref,outcome,doc)"
                " VALUES (?,?,?,?,?,?,?)",
                (record["receipt_id"], _owner_ref(), record["timestamp"], record["type"],
                 targets[0] if targets else None, record["outcome"], encoded))
    return {"ok": True, "deduped": False, "record": record,
            "ref": f"records://{record['receipt_id']}"}


def _drop_empty_payload_values(value):
    if isinstance(value, dict):
        out = {}
        keys = list(value)
        if any(not isinstance(key, str) or not key.strip() for key in keys):
            raise Rejected("draft_payload keys must be non-empty strings")
        for key in sorted(keys):
            item = _drop_empty_payload_values(value[key])
            if item is not None:
                out[key] = item
        return out or None
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            normalized = _drop_empty_payload_values(item)
            if normalized is not None:
                out.append(normalized)
        return out or None
    if value is None:
        return None
    if isinstance(value, str):
        return value if value.strip() else None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise Rejected("draft_payload numbers must be finite")
        return value
    raise Rejected("draft_payload must be JSON-compatible")


def _draft_hash12(draft_payload):
    if not isinstance(draft_payload, dict):
        raise Rejected("draft_payload must be an object")
    normalized = _drop_empty_payload_values(draft_payload)
    if not normalized:
        raise Rejected("draft_payload must contain at least one non-empty field")
    encoded = json.dumps(normalized, ensure_ascii=False, separators=(",", ":"),
                         sort_keys=True, allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:12]


def _confirmation_id(prefix, draft_hash):
    candidate = f"{prefix}-{draft_hash}"
    if _CONFIRMATION_ID.fullmatch(candidate):
        return candidate
    keep = 64 - len(draft_hash) - 1
    shortened = str(prefix)[:keep].rstrip("._:-")
    candidate = f"{shortened}-{draft_hash}"
    if not _CONFIRMATION_ID.fullmatch(candidate):
        raise Rejected("confirmation_prefix is too long or invalid")
    return candidate


def _source_receipt_segment(source):
    if source.startswith("command:/"):
        return "command", source.split(":/", 1)[1]
    if source.startswith("cockpit:"):
        return "cockpit", source.split(":", 1)[1]
    raise Rejected("source must be command:/<name> or cockpit:<name>")


def _existing_record(receipt_id):
    with _conn() as conn:
        row = conn.execute("SELECT id,doc FROM record WHERE id=? AND owner_ref=?",
                           (receipt_id, _owner_ref())).fetchone()
    if row is None:
        return None
    return _decode_row(row)


def approval_prepare(source, confirmation_id=None, target_refs=None, evidence_refs=None,
                     confirmation_prefix=None, draft_payload=None):
    """Create a narrow metadata-only approval receipt for command-confirmed writes."""
    src = str(source or "").strip()
    if not _APPROVAL_SOURCE.fullmatch(src):
        raise Rejected("source must be command:/<name> or cockpit:<name>")
    if confirmation_id and (confirmation_prefix or draft_payload is not None):
        raise Rejected("use either confirmation_id or confirmation_prefix+draft_payload")
    draft_hash = None
    if confirmation_id:
        cid = str(confirmation_id or "").strip()
    else:
        prefix = str(confirmation_prefix or "").strip()
        if not prefix or draft_payload is None:
            raise Rejected("confirmation_id or confirmation_prefix+draft_payload is required")
        if not _CONFIRMATION_PREFIX.fullmatch(prefix):
            raise Rejected("confirmation_prefix must be stable and machine-readable")
        draft_hash = _draft_hash12(draft_payload)
        cid = _confirmation_id(prefix, draft_hash)
    if not _CONFIRMATION_ID.fullmatch(cid):
        raise Rejected("confirmation_id must be stable and machine-readable")
    source_kind, source_name = _source_receipt_segment(src)
    receipt_id = f"approval:{source_kind}:{source_name}:{cid}"
    targets = target_refs if target_refs else [f"cockpit://approval/{receipt_id}"]
    evidence = evidence_refs if evidence_refs else [f"brain-mcp://approval/{receipt_id}"]
    who = _caller()
    actor = f"principal://{who}" if who else "principal://anonymous"
    existing = _existing_record(receipt_id)
    if existing is not None:
        comparable = {k: existing[k] for k in (
            "schema_version", "receipt_id", "type", "actor", "target_refs",
            "outcome", "evidence_refs") if k in existing}
        expected = {
            "schema_version": SCHEMA_VERSION,
            "receipt_id": receipt_id,
            "type": "answer",
            "actor": actor,
            "target_refs": _refs(targets, "target_refs", _TARGET_SCHEMES),
            "outcome": "answered",
            "evidence_refs": _refs(evidence, "evidence_refs", _EVIDENCE_SCHEMES),
        }
        if comparable != expected:
            raise Rejected("confirmation_id already exists with different approval context")
        response = {
            "ok": True,
            "approval_ref": f"records://{receipt_id}",
            "approval_choice": "once",
            "approval_source": src,
            "confirmation_id": cid,
            "record": existing,
            "deduped": True,
        }
        if draft_hash is not None:
            response["draft_hash12"] = draft_hash
        return response
    result = append(
        receipt_id, "answer",
        datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
        actor, targets, "answered", evidence)
    response = {
        "ok": True,
        "approval_ref": result["ref"],
        "approval_choice": "once",
        "approval_source": src,
        "confirmation_id": cid,
        "record": result["record"],
        "deduped": result.get("deduped") is True,
    }
    if draft_hash is not None:
        response["draft_hash12"] = draft_hash
    return response


def _binding_digest(value):
    """Canonical, body-free binding digest for an approval command."""
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"),
                         sort_keys=True, allow_nan=False)
    return "sha256:" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def approval_binding_prepare(mutation, command, target_refs, source, *, ttl_seconds=900):
    """Create one principal-scoped approval binding for one canonical command.

    This is deliberately separate from ``approval_prepare``: old receipts stay
    wire-compatible, while new writers can require a digest-bound, expiring,
    single-use grant without recording their command body in Records.
    """
    name = str(mutation or "").strip()
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,79}", name):
        raise Rejected("mutation must be a stable name")
    src = str(source or "").strip()
    if not _APPROVAL_SOURCE.fullmatch(src):
        raise Rejected("source must be command:/<name> or cockpit:<name>")
    if not isinstance(command, dict) or not command:
        raise Rejected("command must be a non-empty object")
    targets = _refs(target_refs, "target_refs", _TARGET_SCHEMES)
    try:
        ttl = int(ttl_seconds)
    except (TypeError, ValueError) as exc:
        raise Rejected("ttl_seconds must be an integer") from exc
    if ttl < 30 or ttl > 3600:
        raise Rejected("ttl_seconds must be between 30 and 3600")
    digest = _binding_digest(command)
    target_digest = _binding_digest(targets)
    prefix = "approval-" + name.replace("_", "-")
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    expires = now + datetime.timedelta(seconds=ttl)

    # The outstanding-grant lookup, append-only receipt, and grant insertion
    # share one IMMEDIATE transaction.  A lookup on a separate connection lets
    # two simultaneous retries both observe no grant and each mint a valid
    # confirmation; that violates the one-confirmation/one-live-grant contract.
    with _conn() as conn:
        with oc_store.txn(conn):
            owner = _owner_ref()
            existing = conn.execute(
                "SELECT binding_id,receipt_id,expires_at FROM approval_binding "
                "WHERE owner_ref=? AND mutation=? AND command_digest=? AND target_digest=? "
                "AND source=? AND consumed_at IS NULL AND expires_at>? "
                "ORDER BY created_at DESC LIMIT 1",
                (owner, name, digest, target_digest, src, now.isoformat())).fetchone()
            if existing is not None:
                receipt_row = conn.execute(
                    "SELECT id,doc FROM record WHERE id=? AND owner_ref=?",
                    (str(existing["receipt_id"]), owner)).fetchone()
                if receipt_row is None:
                    raise Corrupt("live approval binding has no receipt")
                record = _decode_row(receipt_row)
                confirmation = str(existing["receipt_id"]).rsplit(":", 1)[-1]
                response = {
                    "ok": True, "approval_ref": f"records://{record['receipt_id']}",
                    "approval_choice": "once", "approval_source": src,
                    "confirmation_id": confirmation, "record": record,
                    "deduped": True, "approval_binding": str(existing["binding_id"]),
                    "command_digest": digest, "expires_at": str(existing["expires_at"]),
                }
            else:
                # A new round gets a fresh receipt and opaque grant.  A consumed
                # identifier is never resurrected by a later confirmation.
                confirmation = _confirmation_id(
                    prefix, digest.split(":", 1)[1][:12] + "-" + secrets.token_hex(8))
                receipt_id = "approval:%s:%s:%s" % (*_source_receipt_segment(src), confirmation)
                actor = "principal://%s" % _caller() if _caller() else "principal://anonymous"
                record = _record(receipt_id, "answer", now.isoformat(), actor, targets,
                                 "answered", ["brain-mcp://approval/" + confirmation])
                encoded = json.dumps(record, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
                conn.execute(
                    "INSERT INTO record(id,owner_ref,at,kind,target_ref,outcome,doc) VALUES (?,?,?,?,?,?,?)",
                    (record["receipt_id"], owner, record["timestamp"], record["type"],
                     record["target_refs"][0] if record["target_refs"] else None,
                     record["outcome"], encoded))
                binding_id = "approval-binding:" + secrets.token_hex(16)
                conn.execute(
                    "INSERT INTO approval_binding(binding_id,owner_ref,mutation,command_digest,target_digest,source,receipt_id,created_at,expires_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (binding_id, owner, name, digest, target_digest, src,
                     record["receipt_id"], now.isoformat(), expires.isoformat()))
                response = {
                    "ok": True, "approval_ref": f"records://{record['receipt_id']}",
                    "approval_choice": "once", "approval_source": src,
                    "confirmation_id": confirmation, "record": record,
                    "deduped": False, "approval_binding": binding_id,
                    "command_digest": digest, "expires_at": expires.isoformat(),
                }
    return response


def consume_approval_binding(binding_id, mutation, command, target_refs):
    """Verify and atomically consume one binding; return only safe evidence."""
    ident = str(binding_id or "").strip()
    if not re.fullmatch(r"approval-binding:[0-9a-f]{32}", ident):
        raise Rejected("approval binding is invalid")
    digest = _binding_digest(command)
    target_digest = _binding_digest(_refs(target_refs, "target_refs", _TARGET_SCHEMES))
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    with _conn() as conn:
        with oc_store.txn(conn):
            row = conn.execute("SELECT * FROM approval_binding WHERE binding_id=?", (ident,)).fetchone()
            if row is None or str(row["owner_ref"]) != _owner_ref():
                raise Rejected("approval binding is unavailable")
            if (str(row["mutation"]) != str(mutation) or
                    str(row["command_digest"]) != digest or
                    str(row["target_digest"]) != target_digest):
                raise Rejected("approval binding does not match mutation")
            if str(row["expires_at"]) <= now or row["consumed_at"] is not None:
                raise Rejected("approval binding is expired or consumed")
            conn.execute("UPDATE approval_binding SET consumed_at=? WHERE binding_id=? AND consumed_at IS NULL",
                         (now, ident))
    return {"binding_id": ident, "receipt_id": str(row["receipt_id"]), "consumed_at": now}


def list_(limit=200):
    """Return newest receipts first, **scoped to the caller**.

    Only validates **the returned page**, not the whole ledger; see the
    module docstring. `count` is the total **within what this principal
    can see** (not skewed by pagination, and never leaks another
    principal's count).

    ## Ownership scoping

    This function previously **did not filter at all**, while
    `records_api`'s gate was `is_orchestrator()` -- so with no ownership
    anywhere in the stack, any authenticated user could read every
    user's receipts. P13 fresh-cut ended that compatibility behavior:
    central rows always carry one canonical `owner_ref`, and every read
    returns exactly that caller's rows. An anonymous caller is an explicit
    `principal://anonymous` scope, never a wildcard or founder fallback.
    """
    try:
        maximum = int(limit)
    except (TypeError, ValueError) as exc:
        raise Rejected("limit must be an integer") from exc
    if maximum < 1 or maximum > 500:
        raise Rejected("limit must be between 1 and 500")
    where = "WHERE owner_ref = ?"
    params = (_owner_ref(),)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, doc FROM record %s ORDER BY seq DESC LIMIT ?" % where,
            params + (maximum,)).fetchall()
        total = int(conn.execute(
            "SELECT count(*) FROM record %s" % where, params).fetchone()[0])
    return {"records": [_decode_row(row) for row in rows], "count": total}
