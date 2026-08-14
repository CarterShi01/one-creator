"""Public construction boundary for the first-class Memory authority."""

from __future__ import annotations

from storage.api import StorageCatalog

from .adapters.markdown import MarkdownMemoryRepository
from .manager import MemoryManager


def manager(*, catalog=None) -> MemoryManager:
    selected = catalog or StorageCatalog()
    return MemoryManager(MarkdownMemoryRepository(selected))
