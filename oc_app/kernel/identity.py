"""Stable primitive value types; business meaning remains module-owned."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, order=True)
class Identifier:
    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip()
        if not normalized:
            raise ValueError("identifier cannot be empty")
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True, order=True)
class Revision:
    value: int

    def __post_init__(self) -> None:
        if self.value < 0:
            raise ValueError("revision cannot be negative")


__all__ = ["Identifier", "Revision"]
