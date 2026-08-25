from typing import Protocol


class ReceiptRepository(Protocol):
    def append(self, owner_ref: str, record: dict) -> dict: ...
