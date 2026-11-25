"""Wake a hosting computer when there is something for it to fetch (ADR 0173).

A hosting computer keeps one connection open that it started itself. Work decides
which committed changes concern that computer and names the reason; the computer
then fetches through the ordinary lease Tools, as before. Nothing here carries
business content, starts work or keeps time.

Reasons:

- ``work``: an unattended Task this computer may run was created or came back
  to the board (in a Project it serves, or without a Project).
- ``dispatch``: handing out Tasks was resumed where it serves.
- ``lease``: a person changed what one of its leases should do, or answered it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from oc_app.platform.resource_changes import ResourceChange

from .hosting_connections import HostingConnections
from .leases import WorkLeaseApplication

_LEASE_CHANGES = frozenset({"control", "answer"})


@dataclass(frozen=True, slots=True)
class WakeTarget:
    """One connected hosting computer, as Work knows it when the connection opens."""

    principal: str
    client_id: str
    machine: str
    #: The Projects it serves; ``None`` means every Project it may write to.
    served: frozenset[str] | None

    def serves(self, project: object) -> bool:
        slug = str(project or "")
        return not slug or self.served is None or slug in self.served


def wake_reason(change: ResourceChange, target: WakeTarget) -> tuple[str, str] | None:
    """Why *change* should wake *target*, as ``(reason, id)``; pure and in-memory."""

    scope = change.scope
    if change.resource != "work" or not isinstance(scope, Mapping):
        return None
    origin = scope.get("origin")
    if origin == "task":
        if scope.get("unattended") is not True:
            return None
        if str(scope.get("machine") or "") not in ("", target.machine):
            return None
        return ("work", change.resource_id) if target.serves(scope.get("project")) else None
    if origin == "dispatch":
        if scope.get("paused") is not False or not target.serves(scope.get("project")):
            return None
        return "dispatch", change.resource_id
    if origin == "lease":
        if scope.get("change") not in _LEASE_CHANGES:
            return None
        if (scope.get("client_id"), scope.get("machine")) != (target.client_id, target.machine):
            return None
        return "lease", change.resource_id
    return None


@dataclass(slots=True)
class HostingWake:
    """Work's side of a wake connection: who may hold one, and what it is told."""

    leases: WorkLeaseApplication
    connections: HostingConnections

    def open(self, machine: str) -> WakeTarget:
        """Admit the calling hosting computer and mark it connected.

        Runs inside the caller's operation scope. Refuses a credential that has not
        registered *machine* as a hosting computer.
        """

        target = self.target(machine)
        if self.connections.opened(target.principal, target.client_id, target.machine):
            self.leases.wake_connection_changed(target.machine)
        return target

    def target(self, machine: str) -> WakeTarget:
        """The calling computer's current wake target; re-read on every heartbeat."""

        principal, client_id, where, served = self.leases.hosting_identity(machine)
        return WakeTarget(principal, client_id, where, served)

    def close(self, target: WakeTarget) -> None:
        """The connection ended; the computer goes offline when it was its last."""

        if self.connections.closed(target.principal, target.client_id, target.machine):
            self.leases.wake_connection_changed(target.machine, principal=target.principal,
                                                client_id=target.client_id)

    @staticmethod
    def reason(change: ResourceChange, target: WakeTarget) -> tuple[str, str] | None:
        return wake_reason(change, target)

    @staticmethod
    def accepts(current: Callable[[], WakeTarget]) -> Callable[[ResourceChange], bool]:
        """The bus filter for one connection; *current* returns its latest target."""

        return lambda change: wake_reason(change, current()) is not None


__all__ = ["HostingWake", "WakeTarget", "wake_reason"]
