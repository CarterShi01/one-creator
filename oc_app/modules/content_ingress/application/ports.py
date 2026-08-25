"""Outbound ports for policy declarations and material extraction."""

from typing import Protocol


class PolicyRepository(Protocol):
    def current(self) -> dict[str, object]: ...


class MaterialExtractor(Protocol):
    def enrich(self, item: dict[str, object], inbox_dir: str) -> dict[str, str]: ...


__all__ = ["MaterialExtractor", "PolicyRepository"]
