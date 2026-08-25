"""Storage-owned principal Desk adapter."""

from pathlib import Path
from typing import Callable

from storage.api import StorageCatalog
from storage.desk import Desk


class DeskFactory:
    def __init__(self, root: str | Path | StorageCatalog,
                 *, audit: Callable[[dict], None] | None = None) -> None:
        self.root, self.audit = root, audit

    def for_principal(self, principal: str) -> Desk:
        root = (self.root.location("desk.files", principal=principal).path
                if isinstance(self.root, StorageCatalog) else self.root)
        return Desk(root, principal, audit=self.audit)


__all__ = ["DeskFactory"]
