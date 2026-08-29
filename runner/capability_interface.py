"""Agent capability interface owned by the automated Runner."""

from contexture import Role, Tool


class RunnerStatus(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="status",
            description="Read deployed-unit status owned by runner.",
            read_only=True,
        )

    async def invoke(self):
        return self.channels.operations_api.status("runner")


class WorkAcquisition(Role):
    def __init__(self) -> None:
        super().__init__(
            name="work-acquisition",
            description="Acquire authorized ready Cards and preserve execution fencing.",
            instructions="The Runner consumes work; WorkExecution remains the task authority.",
            uses=("work-execution",),
        )


class DurableFlow(Role):
    def __init__(self) -> None:
        super().__init__(
            name="durable-flow",
            description="Maintain retries and resumable automated execution through the flow provider.",
            instructions="Flow state does not replace Card or WorkItem business state.",
            uses=("external/execution/prefect",),
        )


class ExecutionHands(Role):
    def __init__(self) -> None:
        super().__init__(
            name="execution-hands",
            description="Drive authorized peer Agent runtimes for automated Card execution.",
            instructions="Hands are replaceable executors; the Runner is not a master Agent.",
            uses=("runtime", "team"),
        )


class RunnerRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="runner",
            description="Own outbound-only automated execution supervision.",
            instructions="Choose acquisition, durable flow, or execution Hand responsibility.",
            uses=("infra",),
            children=[WorkAcquisition(), DurableFlow(), ExecutionHands()],
            tools=[RunnerStatus()],
        )


__all__ = ["RunnerRole"]
