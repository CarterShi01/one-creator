"""Build Automation's components and wire them to each other.

The composition root passes only cross-module ports (Account, Audit, the
change publisher, the storage factory, the clock and the caller); the lines
between Automation's own components are drawn here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import sqlite3
from typing import Literal

from oc_app.modules.audit.api import ReceiptWriter
from oc_app.platform.resource_changes import ChangePublisher

from .api.producer import MessageSink
from .inbox.adapters import (
    AgentChangeNotices, BoundMessageSink, MessageReceipts, ObjectDbMessageRepository,
    configured_recipient_ref,
)
from .inbox.api import MessageActor
from .inbox.application import MessageApplication
from .inbox.domain import is_external, module_of
from .router.adapters import SqlAutomationRepository
from .router.api import AutomationActor
from .router.application import (
    AutomationApplication, LeaseReader, RouterConnections, RouterWakeGate, WorkWriter,
)


@dataclass(slots=True)
class Automation:
    """The assembled module; implements ``api.facade.AutomationModule``."""

    inbox: MessageApplication
    router_repository: SqlAutomationRepository
    clock: Callable[[], str]
    #: Set by :meth:`attach_router` once Work exists (Work needs the Inbox first).
    router: AutomationApplication | None = None

    def message_sink(self, producer_id: str,
                     recipient: Literal["caller"] | None = None) -> MessageSink:
        if recipient is None:
            resolver = configured_recipient_ref
        elif recipient == "caller":
            actor = self.inbox.actor
            resolver = lambda: actor().ref
        else:
            raise ValueError("recipient must be None or 'caller'")
        return BoundMessageSink(self.inbox, producer_id, resolver, self.clock)

    def is_router_connection(self, principal_ref: str, client_id: str) -> bool:
        return _is_router(RouterConnections(self.router_repository), principal_ref, client_id)

    def wake_gate(self, deliver: Callable[[dict], dict]) -> RouterWakeGate:
        """While a router is on duty it is rung once, not once per Message."""
        return RouterWakeGate(deliver, self.router_repository, self.clock)

    def attach_router(self, *, work: WorkWriter, leases: LeaseReader,
                      actor: Callable[[], AutomationActor],
                      readers: Mapping[str, Callable[[str, int], dict]],
                      connections: Callable[[], list[dict]],
                      changes: ChangePublisher | None = None) -> AutomationApplication:
        """Build the Router over this Inbox; it reads Messages only through it."""
        self.router = AutomationApplication(
            repository=self.router_repository,
            messages=self.inbox,
            work=work,
            leases=leases,
            actor=actor,
            clock=self.clock,
            module_of=module_of,
            external=is_external,
            readers=readers,
            connections=connections,
            changes=changes,
        )
        return self.router


def _is_router(connections: RouterConnections, principal_ref: str, client_id: str) -> bool:
    try:
        return connections.is_router_connection(principal_ref, client_id)
    except sqlite3.OperationalError:
        # A database older than the seat table has no router.
        return False


def router_connection_check(relational) -> Callable[[str, str], bool]:
    """``is_router_connection`` for the authentication chain, which has no services."""

    connections = RouterConnections(SqlAutomationRepository(factory=relational))
    return lambda principal_ref, client_id: _is_router(connections, principal_ref, client_id)


def assemble_automation(*, relational, clock: Callable[[], str],
                        caller_id: Callable[[], str],
                        principal_exists: Callable[[str], bool],
                        receipts: ReceiptWriter | None = None,
                        changes: ChangePublisher | None = None,
                        notification_observer: Callable[[dict], object] | None = None,
                        ) -> Automation:
    """Build the Inbox and the Router's store; subscribe the Agent-change notices."""

    inbox = MessageApplication(
        repository=ObjectDbMessageRepository(factory=relational),
        actor=lambda: MessageActor(principal_id=caller_id()),
        clock=clock,
        principal_exists=principal_exists,
        notification_observer=notification_observer,
        audit=MessageReceipts(receipts) if receipts is not None else None,
        changes=changes,
    )
    if changes is not None:
        changes.observe(AgentChangeNotices(inbox, clock))
    return Automation(
        inbox=inbox, router_repository=SqlAutomationRepository(factory=relational), clock=clock,
    )


def standalone_sink(producer_id: str, relational, clock: Callable[[], str],
                    principal_exists: Callable[[str], bool]) -> MessageSink:
    """A sink for a process outside the OC App (a host CLI or cron).

    Only the Inbox is built: no push, no router wake, no change events —
    the same as such a process always had.
    """

    inbox = MessageApplication(
        ObjectDbMessageRepository(factory=relational),
        actor=lambda: MessageActor(producer_id), clock=clock,
        principal_exists=principal_exists,
    )
    return BoundMessageSink(inbox, producer_id, configured_recipient_ref, clock)


__all__ = ["Automation", "assemble_automation", "router_connection_check", "standalone_sink"]
