"""Which runtimes a business identity can be placed on.

Here a Hand is a runtime *type* from the shared adapter catalog. Host/Harness/Session
instances are managed by Omnigent and are not duplicated as static Infra seats.

A Hand is a value, not a node: nothing in the disclosure tree is a Hand, and a
profile names one the way it names its division.  Runtime paths, installation
policy and per-target capability negotiation belong to
``distribution/targets/<hand>.yaml`` and are deliberately absent here — Team
owns Hand *identity* and business applicability, nothing else.

Translated from the retired static runtime catalog.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hands.adapters import adapters


@dataclass(frozen=True, slots=True)
class Hand:
    """One runtime, named by the profiles that run on it."""

    name: str
    display: str
    #: What this runtime is reached for, in one line. Read by `team/ops/inspect/list-hands`.
    when_to_use: str
    #: Which kinds of equipment the seat can carry.
    supports: frozenset[str] = field(default_factory=frozenset)
    #: Omnigent harness ids that can faithfully execute this runtime type.
    #: This is identity compatibility only; live Agent/Host readiness remains
    #: owned by Omnigent.
    harnesses: frozenset[str] = field(default_factory=frozenset)

    def __str__(self) -> str:                      # so an f-string yields the wire name
        return self.name


HANDS = tuple(Hand(
    name=row.id, display=row.label, when_to_use=row.description,
    supports=frozenset(row.supports), harnesses=frozenset(row.harnesses),
) for row in adapters())
BY_NAME = {hand.name: hand for hand in HANDS}
EXTERNAL_AGENT = Hand(
    name="external-agent", display="External Agent",
    when_to_use="Provider-neutral business identity; bind an ordinary external MCP Agent explicitly.",
)
CLAUDE_CODE, CODEX, COPILOT, PI = (
    BY_NAME[name] for name in ("claude-code", "codex", "copilot", "pi")
)

__all__ = ["CLAUDE_CODE", "CODEX", "COPILOT", "PI", "EXTERNAL_AGENT", "HANDS", "BY_NAME", "Hand"]
