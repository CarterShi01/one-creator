"""Which runtimes a business identity can be placed on.

⚠️ Infra also has a `Hand` and it is not this one.  Here a Hand is a runtime
*type* — three of them.  In `oc_app/domains/infra` a Hand is a *seat*: one
runtime installed on one machine, five of them, and its `engine` field is what
points back at these names.  The collision is registered, not resolved; see the
Infra migration plan's §2.2.

A Hand is a value, not a node: nothing in the disclosure tree is a Hand, and a
profile names one the way it names its division.  Runtime paths, installation
policy and per-target capability negotiation belong to
``distribution/targets/<hand>.yaml`` and are deliberately absent here — Team
owns Hand *identity* and business applicability, nothing else.

Translated from the retired ``declaration_data/core/hands.yaml``.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Hand:
    """One runtime, named by the profiles that run on it."""

    name: str
    display: str
    #: What this runtime is reached for, in one line. Read by `team/ops/list-hands`.
    when_to_use: str
    #: Which kinds of equipment the seat can carry.
    supports: frozenset[str] = field(default_factory=frozenset)

    def __str__(self) -> str:                      # so an f-string yields the wire name
        return self.name


CLAUDE_CODE = Hand(
    name="claude-code",
    display="Claude Code",
    when_to_use="复杂 / 多文件 / 架构判断 / 测试 / repo 操作，或需要 hook 与最小权限 subagent。",
    supports=frozenset({"skill", "mcp", "plugin", "subagent", "hook"}),
)

CODEX = Hand(
    name="codex",
    display="Codex CLI",
    when_to_use="targeted 小改 / 快速原型 / 第二意见评审 / macOS 本机操作。",
    supports=frozenset({"skill", "mcp", "rules"}),
)

HERMES = Hand(
    name="hermes",
    display="Hermes Hand (resident-capable)",
    when_to_use="外部交互、定时触发，或需要常驻会话的任务。",
    supports=frozenset({"skill", "mcp"}),
)

HANDS = (CLAUDE_CODE, CODEX, HERMES)
BY_NAME = {hand.name: hand for hand in HANDS}

__all__ = ["CLAUDE_CODE", "CODEX", "HERMES", "HANDS", "BY_NAME", "Hand"]
