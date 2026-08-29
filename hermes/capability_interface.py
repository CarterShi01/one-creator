"""Agent capability interface owned by the Hermes subsystem."""

from contexture import Role, Tool

from oc_app.capabilities.system_status import ManagedUnitStatus


class ProviderContract(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="contract",
            description="Read the Hermes provider authority boundary.",
            read_only=True,
        )

    async def invoke(self):
        return {
            "provider": "hermes",
            "identities": ["hand", "resident-agent-provider"],
            "responsibilities": [
                "external-interaction", "scheduled-trigger", "resident-agent-runs",
            ],
            "state_store": "provider.hermes.home",
            "business_write_via": "oc-app",
            "forbidden_authorities": [
                "brain", "business-orchestrator", "workitem", "backlog-card-dag",
                "oc-memory", "storage",
            ],
        }


class Scheduling(Role):
    def __init__(self) -> None:
        super().__init__(
            name="scheduling",
            description="Provide the resident execution and delivery mechanism for scheduled work.",
            instructions="OC Schedule owns job semantics; Hermes owns the resident provider mechanism.",
            uses=("schedule",),
            tools=[ManagedUnitStatus("hermes/scheduling")],
        )


class ExternalMessaging(Role):
    def __init__(self) -> None:
        super().__init__(
            name="external-messaging",
            description="Receive and deliver messages through resident external connectors.",
            instructions="Treat connector events as inputs; all OC business reads and writes return through OC App.",
            uses=("conversation", "external/connectors"),
        )


class ResidentRuntime(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resident-runtime",
            description="Keep the Hermes provider available for unattended and interactive agent sessions.",
            instructions="Hermes is a peer provider, not a master agent or task authority.",
            uses=("runtime", "external/inference"),
            tools=[ProviderContract(), ManagedUnitStatus("hermes/resident-runtime")],
        )


class OperatorInterface(Role):
    def __init__(self) -> None:
        super().__init__(
            name="operator-interface",
            description="Expose optional Hermes operator and interactive interfaces.",
            instructions="These interfaces operate the Hermes provider; they are not OC business authority.",
            tools=[ManagedUnitStatus("hermes/operator-interface")],
        )


class HermesRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="hermes",
            description="Own the resident Agent provider, scheduling, and external interaction mechanisms.",
            instructions="Choose the concrete Hermes subsystem; domain truth remains in the OC responsibilities it uses.",
            uses=("infra",),
            children=[Scheduling(), ExternalMessaging(), ResidentRuntime(), OperatorInterface()],
        )


__all__ = ["HermesRole"]
