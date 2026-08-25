"""Public read contract for the temporary as-code Goal declaration view."""

from __future__ import annotations

from typing import Protocol


class GoalDeclarationView(Protocol):
    def load_areas(self) -> list[dict] | None: ...

    def load_goals(self) -> list[dict] | None: ...


__all__ = ["GoalDeclarationView"]
