"""Outbound port for deterministic material extraction."""

from typing import Protocol


class MaterialExtractor(Protocol):
    def enrich(self, item: dict[str, object]) -> dict[str, str]: ...


__all__ = ["MaterialExtractor"]
