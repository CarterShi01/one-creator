"""Composition seam for the explicit Message authority cutover."""

from __future__ import annotations

from pathlib import Path


def inspect_message_predecessor(
    path: str | Path, *, recipient_ref: str | None = None,
) -> dict:
    from oc_app.modules.automation.inbox.adapters.migration_report import inspect_predecessor

    return inspect_predecessor(path, recipient_ref=recipient_ref)


def commit_message_cutover(path: str | Path, *, recipient_ref: str) -> dict:
    """Atomically bind the historical inbox recipient and apply Message v1."""

    from oc_app.bootstrap.storage import storage_runtime

    before = inspect_message_predecessor(path, recipient_ref=recipient_ref)
    if before.get("state") == "current":
        return {
            "schema": "oc.message-cutover-receipt/1",
            "status": "already-current",
            "recipient_ref": recipient_ref,
            "message_count": before.get("message_count", 0),
        }
    if before.get("ready") is not True:
        raise RuntimeError("Message cutover preflight failed: " + "; ".join(before["problems"]))

    result = storage_runtime(path).upgrade(
        migration_inputs={"message.recipient_ref": recipient_ref},
    )
    after = inspect_message_predecessor(path)
    if after.get("state") != "current" or after.get("message_count") != before["message_count"]:
        raise RuntimeError("Message cutover postcondition failed")
    return {
        "schema": "oc.message-cutover-receipt/1",
        "status": "committed",
        "recipient_ref": recipient_ref,
        "message_count": after["message_count"],
        "identity_digest": before["identity_digest"],
        "grouped_counts": before["grouped_counts"],
        "rewritten_evidence_refs": before["rewritten_evidence_refs"],
        "storage_result": result,
    }


__all__ = ["commit_message_cutover", "inspect_message_predecessor"]
