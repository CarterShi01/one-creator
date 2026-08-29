"""Agent capability interface owned by Storage custody."""

from contexture import Role

from oc_app.capabilities.system_status import ManagedUnitStatus


class ObjectPersistence(Role):
    def __init__(self) -> None:
        super().__init__(
            name="object-persistence",
            description="Custody OC business records in the shared object database.",
            instructions="Storage owns durability and recovery; each owner Module retains business authority.",
        )


class DurableWorkspaces(Role):
    def __init__(self) -> None:
        super().__init__(
            name="durable-workspaces",
            description="Custody project context, work units, memory, notebook, and durable documents.",
            instructions="Resolve logical store identities through the Storage Catalog.",
            uses=("desk", "memory", "notebook"),
            tools=[ManagedUnitStatus("storage/durable-workspaces")],
        )


class ProviderState(Role):
    def __init__(self) -> None:
        super().__init__(
            name="provider-state",
            description="Custody provider-native homes and their backup boundaries.",
            instructions="Provider state is not OC business authority.",
            uses=("runtime", "hermes"),
        )


class StorageRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="storage",
            description="Own physical custody, logical addressing, durability, and recovery boundaries.",
            instructions="Choose object persistence, durable workspaces, or provider state.",
            uses=("infra",),
            children=[ObjectPersistence(), DurableWorkspaces(), ProviderState()],
            tools=[ManagedUnitStatus("storage")],
        )


__all__ = ["StorageRole"]
