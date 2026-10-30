"""Provider-neutral result of evaluating one Plan capability."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class PlanDecision:
    allowed: bool
    capability: str
    plan_id: str
    state: str
    reason: str
    expires_at: str | None = None
    offline_grace_until: str | None = None

    def view(self) -> dict[str, Any]:
        return asdict(self)


__all__ = ["PlanDecision"]
