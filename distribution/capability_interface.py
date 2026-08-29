"""Agent capability interface owned by OC distribution."""

from contexture import Role


class ReleaseDelivery(Role):
    def __init__(self) -> None:
        super().__init__(
            name="release-delivery",
            description="Resolve and deliver pinned OC App bootstrap releases.",
            instructions="Deliver immutable manifests and artifacts; do not duplicate live agent capabilities.",
            uses=("audit",),
        )


class HostBootstrap(Role):
    def __init__(self) -> None:
        super().__init__(
            name="host-bootstrap",
            description="Connect Claude Code, Codex, and Hermes hosts to the live OC App endpoint.",
            instructions="Install only the native registration and lifecycle bootstrap each host cannot fetch live.",
            uses=("account",),
        )


class InstallationLifecycle(Role):
    def __init__(self) -> None:
        super().__init__(
            name="installation-lifecycle",
            description="Apply, reconcile, roll back, and remove distribution-owned host files.",
            instructions="Use owned-file transactions and leave user-owned files untouched.",
            uses=("audit",),
        )


class DistributionRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="distribution",
            description="Own release delivery and the reversible bootstrap that connects hosts to OC App.",
            instructions="Distribution transports bootstrap material; it is not a second capability registry.",
            children=[ReleaseDelivery(), HostBootstrap(), InstallationLifecycle()],
        )


__all__ = ["DistributionRole"]
