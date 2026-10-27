from datetime import datetime
import re


class ReceiptRejected(ValueError):
    pass


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$")
_REF = re.compile(r"^([a-z][a-z0-9+.-]*)://[A-Za-z0-9][A-Za-z0-9._~:/#@+%=-]{0,497}$")
_OUTCOMES = {
    "answer": frozenset(("answered", "degraded", "failed")),
    "change": frozenset(("applied", "failed")),
    "distribution": frozenset(("prepared", "applied", "verified", "rolled_back", "failed")),
}
_TARGET_SCHEMES = frozenset(("cockpit", "project", "workspace", "team", "infra", "message", "kanban", "project-intent", "distribution", "automation", "session", "desk", "resident-automation", "resident-run", "resident-connection"))
_EVIDENCE_SCHEMES = frozenset(("snapshot", "profile", "intent", "kanban", "repo", "work", "oc-app", "project", "runlog", "records", "artifact", "semantic", "https"))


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
    result = []
    for raw in value:
        ref = str(raw or "").strip()
        if ref.startswith("desk://") and "desk" in schemes:
            # Desk paths are percent-encoded (including Unicode and spaces).
            # Validate with its own strict semantic parser, not a relaxed regex.
            from storage.desk_contract import parse_desk_ref, desk_ref
            try:
                principal, path = parse_desk_ref(ref)
                if desk_ref(principal, path) != ref:
                    raise ValueError("noncanonical desk ref")
            except ValueError as error:
                raise ReceiptRejected(f"{field} contains an invalid Desk ref") from error
            if ref not in result:
                result.append(ref)
            continue
        match = _REF.fullmatch(ref)
        if not match or match.group(1) not in schemes:
            raise ReceiptRejected(f"{field} contains an invalid semantic ref")
        if ref not in result:
            result.append(ref)
    return result


def receipt_document(payload: dict) -> dict:
    receipt_id = str(payload.get("receipt_id") or "").strip()
    kind = str(payload.get("type") or "").strip()
    outcome = str(payload.get("outcome") or "").strip()
    actor = str(payload.get("actor") or "").strip()
    if not _ID.fullmatch(receipt_id):
        raise ReceiptRejected("receipt_id must be a stable 1-128 character id")
    if kind not in _OUTCOMES or outcome not in _OUTCOMES[kind]:
        raise ReceiptRejected("invalid receipt type or outcome")
    if not _ACTOR.fullmatch(actor):
        raise ReceiptRejected("actor must be a stable machine-readable identity")
    record = {
        "schema_version": 1, "receipt_id": receipt_id, "type": kind,
        "timestamp": _timestamp(payload.get("timestamp")), "actor": actor,
        "target_refs": _refs(payload.get("target_refs"), "target_refs", _TARGET_SCHEMES),
        "outcome": outcome,
        "evidence_refs": _refs(payload.get("evidence_refs"), "evidence_refs", _EVIDENCE_SCHEMES),
    }
    if payload.get("resource_ref") is not None:
        record["resource_ref"] = _refs(
            [payload["resource_ref"]], "resource_ref", frozenset(("project",)),
        )[0]
    return record


__all__ = ["ReceiptRejected", "receipt_document"]
