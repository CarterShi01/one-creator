"""Work lease receipts: the lease use cases record what they changed."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import json

from oc_app.kernel.references import task_ref
from oc_app.modules.audit.api import ReceiptWriter


@dataclass(frozen=True, slots=True)
class WorkLeaseReceipts:
    """``LeaseApplication.audit``: one change receipt per lease event, owned by the caller."""

    writer: ReceiptWriter
    owner_ref: Callable[[], str]

    def __call__(self, event: dict) -> object:
        canonical = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "work-lease:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        target = task_ref(event["task_id"]) if event.get("task_id") else "work://dispatch"
        return self.writer.record(self.owner_ref(), {
            "receipt_id": receipt_id,
            "type": "change",
            "timestamp": event["occurred_at"],
            "actor": event["actor"],
            "target_refs": [target],
            "outcome": "applied",
            "evidence_refs": [f"oc-app://work-lease/{event['action']}"],
        })


__all__ = ["WorkLeaseReceipts"]
