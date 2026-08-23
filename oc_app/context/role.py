"""The shared `context` child Role factory.

Every context-enabled domain gets a child Role named ``context`` that holds one
read tool (compile the bounded pack) and one write tool (edit the config under
the host's revision).  The shape and the read tool are unified here; each domain
supplies only its host fetch, its compile projection, and its typed write tool.
This is the OOP base the design converged on, expressed as a factory to match
Contexture's "members are built, never discovered" grain.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from contexture import Role, Tool

from .compiler import ContextEnvironment, compile_context


@dataclass(frozen=True)
class ContextSpec:
    """What one domain contributes to its context child Role."""

    domain: str
    #: (channels, key) -> the host aggregate to compile.
    fetch: Callable[[Any, str], Any]
    #: The domain's compile_*_context projection.
    compile_fn: Callable[..., dict]
    #: The domain's typed write tool class (edits ContextConfig under host CAS).
    write_tool: type[Tool] | None = None
    #: Human name of the host key, for the read tool's argument description.
    key_name: str = "slug"


def _make_read_tool(spec: ContextSpec) -> type[Tool]:
    class _ReadContext(Tool):
        def __init__(self) -> None:
            super().__init__(
                name=f"{spec.domain}-context",
                description=(f"Compile the {spec.domain}'s bounded ContextPack for a receiver "
                            f"and budget. Returns an inventory of refs, not their bodies."),
                read_only=True,
            )

        async def invoke(self, key: str, receiver: str = "assistant", budget: int = 12) -> dict:
            host = spec.fetch(self.channels, key)
            environment = ContextEnvironment(receiver=receiver, budget=budget)
            return compile_context(host, spec.compile_fn, environment)

    _ReadContext.__name__ = f"Read{spec.domain.title()}Context"
    return _ReadContext


def make_context_role(spec: ContextSpec) -> type[Role]:
    """Build the `context` child Role type for one domain."""
    read_tool = _make_read_tool(spec)

    class _ContextRole(Role):
        def __init__(self) -> None:
            tools: list[Tool] = [read_tool()]
            if spec.write_tool is not None:
                tools.append(spec.write_tool())
            super().__init__(
                name="context",
                description=(f"Manage the {spec.domain}'s context: what it reads, how much, "
                            f"and where it writes."),
                instructions=("Read the pack before acting. Edit configuration only under the host's "
                              "revision (compare-and-set); never widen visibility or budget past the "
                              "compiled pack."),
                tools=tools,
            )

    _ContextRole.__name__ = f"{spec.domain.title()}ContextRole"
    return _ContextRole


__all__ = ["ContextSpec", "make_context_role"]
