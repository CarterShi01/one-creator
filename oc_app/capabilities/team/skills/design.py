"""Crafts for deciding a shape and making it reviewable."""
from __future__ import annotations

from contexture import Skill

from .. import bodies


class WriteADesignDoc(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="write-design-doc",
            description="把系统某一面的当前设计写进 docs/design/，带代码锚点。设计文档是现状，ADR 是当时为什么。",
            instructions=bodies.skill("write-design-doc"),
        )


class WriteAdrFromDecision(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="write-adr-from-decision",
            description="Architect 将明确决策写成待审 ADR；保留既有记录，接受需人批准，现状设计另行更新。",
            instructions=bodies.skill("write-adr-from-decision"),
            uses=("team/architect/write-design-doc",),
        )


class ThreatModeling(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="threat-modeling",
            description="Architect 在已授权材料上分析资产、信任边界、滥用场景与控制缺口；不攻击或自动批准实现。",
            instructions=bodies.skill("threat-modeling"),
            uses=("team/architect/mcp-builder",),
        )


class ReviewAnArchitecture(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="architecture-review-rubric",
            description="逐维评审一个设计/选型/契约：可逆性、降级路径、契约清晰度、最小权限、复杂度预算。",
            instructions=bodies.skill("architecture-review-rubric"),
        )


class Diagramming(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="diagramming",
            description="把一个设计画出来让它能被评审。先判值不值得画，再选图。",
            instructions=bodies.skill("diagramming"),
        )


class McpBuilder(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="mcp-builder",
            description="设计一个 MCP 服务端的工具面：workflow 还是 coverage、路由面怎么写、错误契约、用 eval 收敛。",
            instructions=bodies.skill("mcp-builder"),
        )


__all__ = [
    "Diagramming", "McpBuilder", "ReviewAnArchitecture", "ThreatModeling",
    "WriteADesignDoc", "WriteAdrFromDecision",
]
