"""Account lifecycle receipts: security evidence written by the Account owner."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import json

from oc_app.modules.audit.api import ReceiptWriter


@dataclass(frozen=True, slots=True)
class AccountLifecycleReceipts:
    """``AccountApplication.audit``: one receipt per lifecycle change.

    The event names its ``owner_ref`` when the change is not the caller's own;
    otherwise the receipt belongs to the caller.
    """

    writer: ReceiptWriter
    caller_ref: Callable[[], str]
    clock: Callable[[], str]

    def __call__(self, event: dict) -> object:
        observed = {**event, "timestamp": self.clock()}
        canonical = json.dumps(observed, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "account:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        payload = {
            "receipt_id": receipt_id,
            "type": "change",
            "timestamp": observed["timestamp"],
            "actor": event["actor"],
            "target_refs": [f"cockpit://account/{event['target']}"],
            "outcome": "applied",
            "evidence_refs": [
                f"oc-app://account-lifecycle/{event['action']}/{event['revision']}"
            ],
        }
        owner_ref = event.get("owner_ref")
        return self.writer.record(
            str(owner_ref) if owner_ref is not None else self.caller_ref(), payload,
        )


__all__ = ["AccountLifecycleReceipts"]
