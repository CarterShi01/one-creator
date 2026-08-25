"""Goal's progressive-disclosure Context child Role."""

from __future__ import annotations

from contexture import Role, Tool

from .tools.commands import UpdateGoalContext


class ReadGoalContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="goal-context",
            description=(
                "Compile the Goal's bounded ContextPack for a receiver and budget. "
                "Returns an inventory of refs, not their bodies."
            ),
            read_only=True,
        )

    async def invoke(
        self, key: str, receiver: str = "assistant", budget: int = 12
    ) -> dict:
        return self.channels.goal_api.compile_context(
            key, receiver=receiver, budget=budget
        )


class GoalContextRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="context",
            description="Manage a Goal's bounded progressive-disclosure context.",
            instructions=(
                "Read the pack before acting. Edit configuration only under the Goal's "
                "revision; context never broadens authorization."
            ),
            tools=[ReadGoalContext(), UpdateGoalContext()],
        )


__all__ = ["GoalContextRole", "ReadGoalContext"]
