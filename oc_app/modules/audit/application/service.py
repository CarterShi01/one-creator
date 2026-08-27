from collections.abc import Callable
from dataclasses import dataclass

from ..api import AuditActor
from ..domain import receipt_document
from .ports import ReceiptRepository


@dataclass(slots=True)
class AuditApplication:
    repository: ReceiptRepository
    actor: Callable[[], AuditActor]

    def append(self, payload: dict) -> dict:
        return self.append_owned(self.actor().owner_ref, payload)

    def append_owned(self, owner_ref: str, payload: dict) -> dict:
        if not str(owner_ref).startswith("principal://"):
            raise PermissionError("audit owner must be a principal ref")
        return self.repository.append(owner_ref, receipt_document(payload))

    def list_receipts(self, limit: int = 200) -> dict:
        """Return a principal-scoped, metadata-only receipt index."""
        bounded = max(1, min(int(limit), 500))
        return {"records": self.repository.list(self.actor().owner_ref, bounded)}


__all__ = ["AuditApplication"]
