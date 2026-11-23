"""Read-only preflight for the one-way historical inbox to Message cutover."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sqlite3

from ..domain.catalog import definition_for


_LEGACY_ID = re.compile(r"^fs_[0-9a-f]{24}$")
_SAFE_SCHEMES = frozenset({
    "automation", "cockpit", "information", "kanban", "notebook", "oc-app",
    "operations", "principal", "project", "project-knowledge", "repo", "session",
    "task", "workbench",
})


def _safe_ref(value: object) -> bool:
    rendered = str(value or "").strip()
    scheme, separator, location = rendered.partition("://")
    return bool(separator and location and scheme.lower() in _SAFE_SCHEMES)


def inspect_predecessor(path: str | Path, *, recipient_ref: str | None = None) -> dict:
    target = Path(path).expanduser().resolve(strict=True)
    connection = sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        tables = {str(row[0]) for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type='table'"
        )}
        if "message" in tables and "founder_signal" not in tables:
            return {"schema": "oc.message-cutover-report/1", "state": "current",
                    "ready": True, "message_count": int(connection.execute(
                        "SELECT count(*) FROM message"
                    ).fetchone()[0]), "problems": []}
        if "founder_signal" not in tables:
            return {"schema": "oc.message-cutover-report/1", "state": "unknown",
                    "ready": False, "problems": ["predecessor table is absent"]}

        rows = connection.execute(
            "SELECT signal_id,producer_id,signal_type,state,payload_digest,doc "
            "FROM founder_signal ORDER BY signal_id"
        ).fetchall()
        owners = connection.execute(
            "SELECT id FROM oc_account_user WHERE role='owner' AND status='active' ORDER BY id"
        ).fetchall() if "oc_account_user" in tables else []
        marks = 0
        linked_marks = 0
        if "oc_account_user" in tables:
            for row in connection.execute("SELECT preferences FROM oc_account_user"):
                preferences = json.loads(row[0] or "{}")
                values = ((preferences.get("cockpit_triage") or {}).get("marks") or {})
                if isinstance(values, dict):
                    marks += len(values)
                    known = {item["signal_id"] for item in rows}
                    linked_marks += sum(1 for identity in values if identity in known)
        owner_ids = [str(row["id"]) for row in owners]
        selected_recipient = str(recipient_ref or "").strip()
        problems = []
        if rows and not selected_recipient:
            problems.append("predecessor rows require an explicit recipient_ref")
        elif rows and (
            not selected_recipient.startswith("principal://")
            or selected_recipient.removeprefix("principal://") not in owner_ids
        ):
            problems.append("recipient_ref must identify an active Account owner")
        invalid_ids = [str(row["signal_id"]) for row in rows
                       if not _LEGACY_ID.fullmatch(str(row["signal_id"]))]
        if invalid_ids:
            problems.append(f"{len(invalid_ids)} predecessor ids cannot map to canonical Message ids")
        invalid_rows = 0
        invalid_refs = 0
        rewritten_evidence_refs = 0
        for row in rows:
            try:
                definition_for(str(row["signal_type"]), str(row["producer_id"]))
                document = json.loads(row["doc"])
                if row["state"] not in {"open", "resolved"} or not isinstance(document, dict):
                    raise ValueError("invalid predecessor state or document")
                refs = document.get("subject_refs") or []
                evidence = (document.get("evidence_ref") or {}).get("href")
                if (not isinstance(refs, list)
                        or any(not _safe_ref(value) for value in refs)
                        or (not _safe_ref(evidence) and not refs)):
                    invalid_refs += 1
                elif not _safe_ref(evidence):
                    # Historical UI/external hrefs are not Message evidence.
                    # A typed subject ref is promoted deterministically instead.
                    rewritten_evidence_refs += 1
            except (TypeError, ValueError, PermissionError, json.JSONDecodeError):
                invalid_rows += 1
        if invalid_rows:
            problems.append(f"{invalid_rows} predecessor rows violate the closed Message catalog")
        if invalid_refs:
            problems.append(f"{invalid_refs} predecessor rows contain unconvertible typed refs")
        digest = hashlib.sha256("\n".join(
            f"{row['signal_id']}\0{row['payload_digest']}" for row in rows
        ).encode()).hexdigest()
        grouped: dict[str, int] = {}
        for row in rows:
            key = f"{row['producer_id']}|{row['signal_type']}|{row['state']}"
            grouped[key] = grouped.get(key, 0) + 1
        return {
            "schema": "oc.message-cutover-report/1", "state": "predecessor",
            "ready": not problems, "message_count": len(rows),
            "active_owner_ids": owner_ids,
            "recipient_ref": selected_recipient or None,
            "rewritten_evidence_refs": rewritten_evidence_refs,
            "disposition_marks": marks, "linked_disposition_marks": linked_marks,
            "grouped_counts": grouped, "identity_digest": digest, "problems": problems,
        }
    finally:
        connection.close()


__all__ = ["inspect_predecessor"]
