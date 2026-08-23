"""Crafts for turning a goal into work other people can pick up."""
from __future__ import annotations

from contexture import Skill

from .. import bodies


class KanbanOrchestrator(Skill):
    """Holding this is what makes a profile able to decompose a goal.

    The retired roster carried the same fact as a derived boolean
    (`is_orchestrator = "kanban-orchestrator" in skills`); it stays a skill so
    that the capability and the procedure remain one declaration.
    """

    def __init__(self) -> None:
        super().__init__(
            name="kanban-orchestrator",
            description="把一个目标拆成别人能领走执行的任务图：粒度、标题、依赖纪律，以及按能力派活。",
            instructions=bodies.skill("kanban-orchestrator"),
        )


__all__ = ["KanbanOrchestrator"]
