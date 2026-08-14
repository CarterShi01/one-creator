"""Public construction boundary for an authenticated principal's Desk."""

from __future__ import annotations

from storage.api import StorageCatalog

from .manager import DeskManager
from .model import parse_desk_ref
from .service import FilesystemFileSpace


def manager(principal, *, catalog=None, audit=None) -> DeskManager:
    selected = catalog or StorageCatalog()
    location = selected.location("desk.files", principal=principal)
    return DeskManager(FilesystemFileSpace(location.path, principal, audit=audit))
