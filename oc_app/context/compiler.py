"""The one compile entry shared by every domain's context child Role.

`ContextEnvironment` carries the runtime facts of one compilation — who it is
for, how much they can take, what they may see.  It is never persisted (the
persisted half is `oc_app.models.context.ContextConfig`); it holds no bodies and
no capability handles.  The budget ceiling lives in `compile_pack` and the
host inheritance rules in `validate_host`, so this seam stays thin and is the
single place a future visibility gate would attach.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class ContextEnvironment:
    """Runtime-only compilation context.  Persisted config lives elsewhere."""

    principal_ref: str = "principal://anonymous"
    receiver: str = "assistant"
    visibility: str = "scoped"
    budget: int = 12


def compile_context(host: Any, compile_fn: Callable[..., dict], environment: ContextEnvironment) -> dict:
    """Compile one host into a bounded, receiver-shaped ContextPack.

    `compile_fn` is the domain's own projection (it declares which sources a host
    of that kind carries and calls `validate_host` + `compile_pack`).  This entry
    binds the runtime `environment` to it so every domain's read path is one call.
    """
    return compile_fn(host, receiver=environment.receiver, budget=environment.budget)


__all__ = ["ContextEnvironment", "compile_context"]
