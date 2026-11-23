from collections.abc import Callable
from dataclasses import dataclass

from ..api import AuditActor
from ..domain import receipt_document
from oc_app.kernel.permissions import require_permission
from .ports import ReceiptRepository


@dataclass(slots=True)
class AuditApplication:
    repository: ReceiptRepository
    actor: Callable[[], AuditActor]
    read_authorize: Callable[[str], None] | None = None

    def append_owned(self, owner_ref: str, payload: dict) -> dict:
        if not str(owner_ref).startswith("principal://"):
            raise PermissionError("audit owner must be a principal ref")
        return self.repository.append(owner_ref, receipt_document(payload))

    def record(self, owner_ref: str, payload: dict) -> dict:
        """``ReceiptWriter``: the internal port owners write their receipts through."""
        return self.append_owned(owner_ref, payload)

    def list_receipts(self, limit: int = 200) -> dict:
        """Return shared-team business receipts without Account security events."""
        if self.read_authorize is not None:
            self.read_authorize("read")
        bounded = max(1, min(int(limit), 500))
        return {"records": self.repository.list_team(bounded)}

    def list_security_receipts(self, limit: int = 200) -> dict:
        """Return Account lifecycle evidence only to account.manage."""
        if self.read_authorize is not None:
            self.read_authorize("export")
        require_permission(self.actor().permissions, "account.manage")
        bounded = max(1, min(int(limit), 500))
        return {"records": self.repository.list_security(bounded)}


__all__ = ["AuditApplication"]
