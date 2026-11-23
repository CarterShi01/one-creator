"""Message disposition receipts: the Message owner records each applied command."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json

from oc_app.modules.audit.api import ReceiptWriter


@dataclass(frozen=True, slots=True)
class MessageReceipts:
    """``MessageApplication.audit``: one change receipt per disposition, owned by its actor."""

    writer: ReceiptWriter

    def __call__(self, event: dict) -> object:
        canonical = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "message:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        return self.writer.record(str(event["actor"]), {
            "receipt_id": receipt_id,
            "type": "change",
            "timestamp": event["timestamp"],
            "actor": event["actor"],
            "target_refs": [event["message_ref"]],
            "outcome": event["outcome"],
            "evidence_refs": [event["receipt_ref"]],
        })


__all__ = ["MessageReceipts"]
