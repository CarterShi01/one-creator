"""Agent capability interface owned by operations assembly."""

from contexture import Role, Tool, current_graph, current_telemetry

from oc_app.capabilities.system_status import ManagedUnitStatus


class ValidateRegistry(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="validate-registry",
            description="Validate deployed-unit declarations and their Contexture owner refs.",
            read_only=True,
        )

    async def invoke(self):
        result = self.channels.operations_api.validate()
        owner_errors = []
        graph = current_graph()
        for owner_ref in self.channels.operations_api.owner_refs():
            try:
                node = graph.find(owner_ref)
                if node.kind != "role":
                    owner_errors.append(f"{owner_ref} is not a Role")
            except Exception:
                owner_errors.append(f"unknown owner Role: {owner_ref}")
        errors = [*result["errors"], *owner_errors]
        return {**result, "ok": not errors, "errors": errors}


class Deployment(Role):
    def __init__(self) -> None:
        super().__init__(
            name="deployment",
            description="Assemble and reconcile the declared OC runtime stack.",
            instructions="Deployment changes physical state but does not own business facts.",
            uses=("infra", "external", "hermes", "storage"),
            tools=[ManagedUnitStatus("operations/deployment"), ValidateRegistry()],
        )


class SystemHealth(Role):
    def __init__(self) -> None:
        super().__init__(
            name="system-health",
            description="Query concrete health evidence through the Tools owned by each system responsibility.",
            instructions="Health is domain-specific Tool output; never infer it from framework usage telemetry.",
            uses=("infra", "activity"),
            tools=[ManagedUnitStatus("operations/system-health")],
        )


class ReadNodeUsage(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="node-usage",
            description="Read framework-recorded call and error counts for one Contexture object.",
            read_only=True,
        )

    async def invoke(self, ref: str) -> dict[str, object]:
        current_graph().find(ref)
        return current_telemetry().usage(ref).as_dict()


class RuntimeTelemetry(Role):
    def __init__(self) -> None:
        super().__init__(
            name="telemetry",
            description="Read framework-owned evidence about how Contexture objects are used.",
            instructions="Telemetry describes framework calls, not business or system health.",
            tools=[ReadNodeUsage(), ManagedUnitStatus("operations/telemetry", name="collector-status")],
        )


class Recovery(Role):
    def __init__(self) -> None:
        super().__init__(
            name="recovery",
            description="Own repeatable backup, restore, and operational recovery procedures.",
            instructions="Recover through the authority and custody boundary that owns the affected state.",
            uses=("storage", "distribution"),
        )


class OperationsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="operations",
            description="Own deployment, runtime telemetry, system health, and recovery of OC.",
            instructions="This is a responsibility in OC App, not a separate oc-operations application.",
            children=[Deployment(), SystemHealth(), RuntimeTelemetry(), Recovery()],
        )


__all__ = ["OperationsRole"]
