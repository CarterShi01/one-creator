"""Goal's long-lived progressive-disclosure Context Role."""

from oc_app.capabilities.context import ContextRole


class GoalContextRole(ContextRole):
    def __init__(self) -> None:
        super().__init__(
            channel="goal_api",
            description="Maintain long-lived knowledge that coordinates one Goal across projects.",
            instructions=(
                "Use this Role for durable Goal summaries, journal entries, decisions, evidence, "
                "open questions, and stable links. List metadata first and read only the selected "
                "documents. Do not copy structured Goal fields or project implementation detail. "
                "A terminal Goal's context is read-only."
            ),
        )


__all__ = ["GoalContextRole"]
