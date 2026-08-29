"""Agent capability interface owned by the Cockpit human interface."""

from contexture import Role


class HumanOperations(Role):
    def __init__(self) -> None:
        super().__init__(
            name="human-operations",
            description="Project OC business and operational facts into human-facing views.",
            instructions="Cockpit is a projection and action adapter, never a second business authority.",
            uses=("goal", "project", "workitem", "infra", "architecture"),
        )


class RuntimeWorkbench(Role):
    def __init__(self) -> None:
        super().__init__(
            name="runtime-workbench",
            description="Provide the human workbench for peer Agent sessions and conversations.",
            instructions="Reach Runtime and Conversation owners through their public interfaces.",
            uses=("runtime", "conversation"),
        )


class CockpitRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="cockpit",
            description="Own OC's human-facing interface and operational projections.",
            instructions="Choose the human operations area or the Agent runtime workbench.",
            children=[HumanOperations(), RuntimeWorkbench()],
        )


__all__ = ["CockpitRole"]
