"""An explicit, invocation-local Operation binding, never an authorization token."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Iterator


@dataclass(frozen=True, slots=True)
class OperationContext:
    journal: Any
    operation_id: str
    intent: str
    scope: tuple[str, ...]
    started_at: str
    call_key: str = ""


_CURRENT: ContextVar[OperationContext | None] = ContextVar("oc_change_operation", default=None)


def current_operation() -> OperationContext | None:
    return _CURRENT.get()


@contextmanager
def bind_operation(context: OperationContext) -> Iterator[OperationContext]:
    token = _CURRENT.set(context)
    try:
        yield context
    finally:
        _CURRENT.reset(token)


__all__ = ["OperationContext", "bind_operation", "current_operation"]
