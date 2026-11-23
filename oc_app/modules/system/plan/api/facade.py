"""Application-facing Plan capability contract."""

from __future__ import annotations

from typing import Any, Protocol


class PlanAPI(Protocol):
    """Read the verified local Plan projection without contacting Home."""

    def decision(self, capability: str) -> dict[str, Any]: ...

    def status(self) -> dict[str, Any]: ...


__all__ = ["PlanAPI"]
