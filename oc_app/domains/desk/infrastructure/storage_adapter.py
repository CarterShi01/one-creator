"""Adapter to Storage-owned principal-scoped Desk authority."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from storage.desk import Desk


class DeskFactory:
    """Creates a Desk only after the host resolved an authenticated principal."""

    def __init__(self, root: str | Path, *, audit: Callable[[dict], None] | None = None) -> None:
        self.root, self.audit = root, audit

    def for_principal(self, principal: str) -> Desk:
        return Desk(self.root, principal, audit=self.audit)
