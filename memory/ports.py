"""Narrow document repository port for the Memory authority."""

from __future__ import annotations

from typing import Protocol

from .model import MemoryRef


class DocumentRepository(Protocol):
    def list_metadata(self, *, projects=None, include_global=False) -> list[dict]: ...
    def read(self, ref: MemoryRef, *, byte_budget: int) -> dict: ...
    def append(self, ref: MemoryRef, body: str, *, title: str | None = None) -> dict: ...
