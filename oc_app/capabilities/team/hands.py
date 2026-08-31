"""Which runtimes a business identity can be placed on.

Here a Hand is a runtime *type* — three of them. Runtime Host/Harness/Session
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


CLAUDE_CODE = Hand(
    name="claude-code",
    display="Claude Code",
    when_to_use="复杂 / 多文件 / 架构判断 / 测试 / repo 操作，或需要 hook 与最小权限 subagent。",
    supports=frozenset({"skill", "mcp", "plugin", "subagent", "hook"}),
    harnesses=frozenset({"claude-code", "claude"}),
)

CODEX = Hand(
    name="codex",
    display="Codex CLI",
    when_to_use="targeted 小改 / 快速原型 / 第二意见评审 / macOS 本机操作。",
    supports=frozenset({"skill", "mcp", "rules"}),
    harnesses=frozenset({"codex"}),
)

HERMES = Hand(
    name="hermes",
    display="Hermes Hand (resident-capable)",
    when_to_use="外部交互、定时触发，或需要常驻会话的任务。",
    supports=frozenset({"skill", "mcp"}),
    harnesses=frozenset({"hermes"}),
)

PI = Hand(
    name="pi",
    display="Pi Agent",
    when_to_use="Omnigent 托管的轻量自动执行、可审计 Task 消费与可替换模型网关。",
    supports=frozenset({"mcp", "rules"}),
    harnesses=frozenset({"pi"}),
)

HANDS = (CLAUDE_CODE, CODEX, HERMES, PI)
BY_NAME = {hand.name: hand for hand in HANDS}

__all__ = ["CLAUDE_CODE", "CODEX", "HERMES", "PI", "HANDS", "BY_NAME", "Hand"]
