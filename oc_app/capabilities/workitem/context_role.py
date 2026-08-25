"""WorkItem progressive-disclosure `context` child Role.

A WorkItem's context is seeded at creation and edited through Host ports (see the
retire_context port), so this child Role exposes the read side only: it compiles
the bounded pack for a receiver and budget.
"""

from __future__ import annotations

from contexture import Role, Tool


class ReadWorkItemContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="workitem-context",
            description="Compile one WorkItem's bounded ContextPack.",
            read_only=True,
        )

    async def invoke(
        self, workitem_ref: str, receiver: str = "assistant", budget: int = 12
    ) -> dict:
        return self.channels.workitem_api.compile_context(
            workitem_ref, receiver=receiver, budget=budget
        )


class WorkItemContextRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="context",
            description="Read the bounded progressive-disclosure context for a WorkItem.",
            instructions="Context selects references; it never grants data or mutation authority.",
            tools=[ReadWorkItemContext()],
        )


__all__ = ["ReadWorkItemContext", "WorkItemContextRole"]
