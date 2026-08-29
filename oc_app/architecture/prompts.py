"""Human-selected entrances into architecture decision work."""

from contexture import Prompt


class BrainPrompt(Prompt):
    def __init__(self) -> None:
        super().__init__(
            opens="one-creator-system/brain",
            name="brain",
            description="Analyze an architecture decision from the independent read-only view.",
            model_may_open=True,
        )


__all__ = ["BrainPrompt"]
