"""One HTTP operation executor; managed Hosts explicitly own thread transfer."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from contexture.core.principal import Principal, bound


@dataclass
class _OperationScope:
    principal: Principal
    execute: Callable[[Callable[[], object]], Awaitable[object]]
    task: asyncio.Task | None
    active: bool = True


_scope: ContextVar[_OperationScope | None] = ContextVar("oc-http-operation", default=None)


@contextmanager
def operation_scope(
    principal: Principal,
    execute: Callable[[Callable[[], object]], Awaitable[object]],
) -> Iterator[None]:
    scope = _OperationScope(principal, execute, asyncio.current_task())
    token = _scope.set(scope)
    try:
        yield
    finally:
        scope.active = False
        _scope.reset(token)


async def execute_operation(
    principal: Principal, call: Callable[[], object], *, threaded: bool = True,
) -> Any:
    scope = _scope.get()
    if scope is not None and (
        not scope.active or scope.task is not asyncio.current_task()
        or scope.principal != principal
    ):
        raise PermissionError("HTTP operation identity or request scope changed")
    with bound(principal):
        if scope is not None:
            value = await scope.execute(call)
        elif threaded:
            value = await asyncio.to_thread(call)
        else:
            value = call()
        if inspect.isawaitable(value):
            value = await value
    return value


__all__ = ["execute_operation", "operation_scope"]
