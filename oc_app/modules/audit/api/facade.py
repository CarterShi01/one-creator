from typing import Protocol


class AuditAPI(Protocol):
    """Read side of receipts. Receipts are written only through ``ReceiptWriter``."""

    def list_receipts(self, limit: int = 200) -> dict: ...
    def list_security_receipts(self, limit: int = 200) -> dict: ...


class ReceiptWriter(Protocol):
    """Internal write port: the module that changed data records its own receipt.

    ``owner_ref`` is a ``principal://`` ref chosen by the owner's use case;
    nobody (person or Agent) can append a receipt from outside.
    """

    def record(self, owner_ref: str, payload: dict) -> dict: ...


__all__ = ["AuditAPI", "ReceiptWriter"]
