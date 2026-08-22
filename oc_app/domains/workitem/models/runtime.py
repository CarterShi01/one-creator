"""Execution binding facts, distinct from WorkItem business status."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, model_validator


_SLUG = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
_UNIT = r"wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*"
_BOARD = re.compile(rf"^kanban://{_SLUG}/{_UNIT}$")
_CARD = re.compile(rf"^kanban://{_SLUG}/{_UNIT}/[A-Za-z0-9][A-Za-z0-9._~-]{{0,127}}$")


class RuntimeBinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    board_ref: str
    root_card_ref: str | None = None
    binding_state: str
    last_error: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def valid_binding(self) -> "RuntimeBinding":
        if not _BOARD.fullmatch(self.board_ref):
            raise ValueError("invalid WorkItem board_ref")
        if self.root_card_ref is not None and not _CARD.fullmatch(self.root_card_ref):
            raise ValueError("invalid WorkItem root_card_ref")
        if self.binding_state not in {"pending", "bound", "failed"}:
            raise ValueError("invalid WorkItem binding_state")
        if self.binding_state == "pending" and self.root_card_ref is not None:
            raise ValueError("pending WorkItem runtime cannot have root_card_ref")
        if self.binding_state == "bound" and self.root_card_ref is None:
            raise ValueError("bound WorkItem runtime requires root_card_ref")
        if self.binding_state == "bound" and self.last_error is not None:
            raise ValueError("bound WorkItem runtime cannot retain last_error")
        if self.binding_state == "failed" and self.last_error is None:
            raise ValueError("failed WorkItem runtime requires last_error")
        return self


__all__ = ["RuntimeBinding"]
