from typing import Protocol


class AuditAPI(Protocol):
    def append(self, payload: dict) -> dict: ...
    def append_owned(self, owner_ref: str, payload: dict) -> dict: ...


__all__ = ["AuditAPI"]
