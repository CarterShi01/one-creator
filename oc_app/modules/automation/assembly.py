"""Build Automation's components and wire them to each other.

The composition root passes only cross-module ports (Account, Audit, the
change publisher, the storage factory, the clock and the caller); the lines
between Automation's own components are drawn here: the Inbox's publish
observer is Delivery's fanout (browser push, then the Agent notification
publisher behind the Router's wake gate), and Sources leaves one Message per
received event through an ordinary producer sink. Reports checks a run's
result refs through a closure drawn here (Sources' events, the Project read
gate), so Reports itself depends on no other component.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import sqlite3
from typing import Literal

from oc_app.modules.audit.api import ReceiptWriter
from oc_app.platform.resource_changes import ChangePublisher

from .api.producer import MessageSink
from .delivery.adapters import ObjectDbNotificationRepository, PyWebPushProvider
from .delivery.adapters.agent_plugins import configured_agent_notification_publisher
from .delivery.api import AgentNotificationPublisher
from .delivery.application import (
    NotificationActor, NotificationApplication, NotificationFanout, NotificationPublisher,
    PushProvider,
)
from .inbox.adapters import (
    AgentChangeNotices, BoundMessageSink, MessageReceipts, ObjectDbMessageRepository,
    configured_recipient_ref,
)
from .inbox.api import MessageActor
from .inbox.application import MessageApplication
from .inbox.domain import is_external, module_of
from .reports.adapters import (
    SqlResidentReportRepository, reported_provider_configurations,
    reported_provider_declarations,
)
from .reports.application import ResidentApplication, ResultRefCheck
from .router.adapters import SqlAutomationRepository
from .sources.adapters import (
    InformationConnectionCatalog, LazySqliteOutboxStore, ObjectDbInformationRepository,
)
from .sources.adapters.outbox import SqliteInformationUnitOfWork
from .sources.api import InformationActor
from .sources.application import (
    EVENT_NOTICE_PRODUCER, ContentOutgressApplication, EventNotice, InformationApplication,
)
from .router.api import AutomationActor
from .schedules.adapters import SqlScheduleRepository
from .schedules.application import PRODUCER_ID as SCHEDULES_PRODUCER, ScheduleApplication
from .router.application import (
    AutomationApplication, LeaseReader, RouterConnections, RouterPushGate, RouterWakeGate,
    WorkWriter,
)


@dataclass(slots=True)
class Automation:
    """The assembled module; implements ``api.facade.AutomationModule``."""

    inbox: MessageApplication
    router_repository: SqlAutomationRepository
    clock: Callable[[], str]
    #: Browser-push subscriptions (``DeliveryAPI``).
    delivery: NotificationApplication
    #: Every new Message goes out through this: push, then the gated Agent wake.
    fanout: NotificationFanout
    #: External events (``SourcesAPI``).
    sources: InformationApplication
    #: Set by :meth:`attach_router` once Work exists (Work needs the Inbox first).
    router: AutomationApplication | None = None
    #: Set by :meth:`attach_reports` (``ReportsAPI``).
    reports: ResidentApplication | None = None
    #: The person's schedules; built with the Router, which settles them.
    schedule_repository: SqlScheduleRepository | None = None
    schedules: ScheduleApplication | None = None
    #: Browser pushes held while a router is on duty (``release_deferred_push``).
    push_gate: RouterPushGate | None = None
    message_repository: ObjectDbMessageRepository | None = None

    def release_deferred_push(self) -> int:
        """Run by the serving process's dispatch sweeper; never by a request."""

        if self.push_gate is None or self.message_repository is None:
            return 0
        messages, router = self.message_repository, self.router_repository

        def still_waiting(message: dict) -> bool:
            current = messages.get(str(message.get("message_id") or ""))
            if current is None or current.get("state") != "open":
                return False
            recipient = str(current.get("recipient_ref") or "")
            disposition = messages.disposition(current["message_id"], recipient) or {}
            if disposition.get("state") == "acknowledged":
                return False
            decided = router.decisions_for_messages(recipient, [current["ref"]])
            return not decided.get(current["ref"])

        return self.push_gate.release_due(still_waiting)

    def message_sink(self, producer_id: str,
                     recipient: Literal["caller"] | None = None) -> MessageSink:
        return _bound_sink(self.inbox, producer_id, recipient, self.clock)

    def is_router_connection(self, principal_ref: str, client_id: str) -> bool:
        return _is_router(RouterConnections(self.router_repository), principal_ref, client_id)

    def attach_reports(self, *, relational, reporter: Callable[[], str],
                       project_read: Callable[[str], object],
                       changes: ChangePublisher | None = None) -> ResidentApplication:
        """Build Reports over the providers the deployment declares.

        ``reporter`` is the calling principal id; ``project_read`` is the
        Project owner's read gate for ``project://`` result refs.
        """
        declarations = reported_provider_declarations()
        bindings = tuple(
            (f"resident-provider://{item.provider_id}", principal_id)
            for item in declarations
            for principal_id in item.reporter_principal_ids
        )
        repository = SqlResidentReportRepository(
            factory=relational, configured_bindings=bindings,
        )
        # Rebuild the cold descriptors with the repository that will retain
        # their reports.  Configuration parsing itself performs no database I/O.
        reported = reported_provider_configurations(
            repository, clock=self.clock, declarations=declarations,
        )
        self.reports = ResidentApplication(
            [item.registration for item in reported], clock=self.clock, reports=repository,
            changes=changes, reporter=reporter,
            result_ref_authorize=_result_ref_check(self.sources, project_read),
        )
        return self.reports

    def attach_router(self, *, work: WorkWriter, leases: LeaseReader,
                      actor: Callable[[], AutomationActor],
                      readers: Mapping[str, Callable[[str, int], dict]],
                      connections: Callable[[], list[dict]],
                      changes: ChangePublisher | None = None,
                      directory: Callable[[], list[dict]] = lambda: [],
                      ) -> AutomationApplication:
        """Build the Router over this Inbox; it reads Messages only through it.

        Schedules are built here too: they make Tasks through the same Work
        port and are settled by the Router's check-in and the person's reads.
        """
        from oc_app.platform.change_emission import emit_change
        from .router.domain import principal_ref

        def author() -> dict:
            who = actor()
            return ({"kind": "router" if who.kind == "agent" else "person",
                     "label": who.label or ""})

        if self.schedule_repository is not None:
            self.schedules = ScheduleApplication(
                repository=self.schedule_repository, work=work,
                sink=lambda: self.message_sink(SCHEDULES_PRODUCER, "caller"),
                principal=lambda: principal_ref(actor().principal_id),
                author=author, clock=self.clock,
                changed=lambda outcome: emit_change(
                    changes, "automation", principal_ref(actor().principal_id), outcome=outcome),
            )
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
            schedules=self.schedules,
            directory=directory,
        )
        return self.router


def _result_ref_check(sources: InformationApplication,
                      project_read: Callable[[str], object]) -> ResultRefCheck:
    """Resolve a reported result ref through its existing owner read gate."""

    def check(ref: str) -> None:
        value = str(ref or "").strip()
        if value.startswith("project://"):
            slug = value.removeprefix("project://").split("/", 1)[0]
            project_read(slug)
            return
        if value.startswith("information://event/"):
            sources.get_event(value.removeprefix("information://event/"))
            return
        raise ValueError("Resident Run result_ref is not recognized by an OC owner")

    return check


def _bound_sink(inbox: MessageApplication, producer_id: str,
                recipient: Literal["caller"] | None, clock: Callable[[], str]) -> MessageSink:
    if recipient is None:
        resolver = configured_recipient_ref
    elif recipient == "caller":
        actor = inbox.actor
        resolver = lambda: actor().ref
    else:
        raise ValueError("recipient must be None or 'caller'")
    return BoundMessageSink(inbox, producer_id, resolver, clock)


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
                        caller_founder: Callable[[], bool],
                        caller_permissions: Callable[[], frozenset[str]],
                        principal_exists: Callable[[str], bool],
                        receipts: ReceiptWriter | None = None,
                        changes: ChangePublisher | None = None,
                        push: PushProvider | None = None,
                        agent_notifications: AgentNotificationPublisher | None = None,
                        authorize_sources: Callable[[str], None] | None = None,
                        ) -> Automation:
    """Build the Inbox, Delivery, Sources and the Router's store and wire them.

    ``push`` and ``agent_notifications`` default to what the environment
    configures (``OC_WEB_PUSH_*``, ``OC_AGENT_NOTIFICATION_PLUGIN``).
    """

    router_repository = SqlAutomationRepository(factory=relational)
    notification_repository = ObjectDbNotificationRepository(factory=relational)
    publisher = NotificationPublisher(
        notification_repository,
        PyWebPushProvider.from_environment() if push is None else push,
        clock,
    )
    agents = (configured_agent_notification_publisher(clock=clock)
              if agent_notifications is None else agent_notifications)
    push_gate = RouterPushGate(publisher.publish, router_repository, clock)
    fanout = NotificationFanout((
        # While a router is on duty it gets the first look; the push waits.
        push_gate.publish,
        # While a router is on duty it is rung once, not once per Message.
        RouterWakeGate(agents.publish, router_repository, clock).publish,
    ))
    delivery = NotificationApplication(
        notification_repository, publisher,
        actor=lambda: NotificationActor(caller_id(), caller_founder()), clock=clock,
    )
    message_repository = ObjectDbMessageRepository(factory=relational)
    inbox = MessageApplication(
        repository=message_repository,
        actor=lambda: MessageActor(principal_id=caller_id()),
        clock=clock,
        principal_exists=principal_exists,
        notification_observer=fanout.publish,
        audit=MessageReceipts(receipts) if receipts is not None else None,
        changes=changes,
    )
    if changes is not None:
        changes.observe(AgentChangeNotices(inbox, clock))
    sources = InformationApplication(
        changes=changes,
        repository=ObjectDbInformationRepository(factory=relational),
        outgress=ContentOutgressApplication(LazySqliteOutboxStore(factory=relational), clock=clock),
        actor=lambda: InformationActor(principal_id=caller_id(), permissions=caller_permissions()),
        clock=clock,
        processor=None,
        catalog=InformationConnectionCatalog(),
        uow=lambda: SqliteInformationUnitOfWork(relational, clock=clock),
        authorize=authorize_sources,
        notify=EventNotice(_bound_sink(inbox, EVENT_NOTICE_PRODUCER, "caller", clock), clock),
    )
    return Automation(
        inbox=inbox, router_repository=router_repository, clock=clock,
        delivery=delivery, fanout=fanout, sources=sources,
        schedule_repository=SqlScheduleRepository(factory=relational),
        push_gate=push_gate, message_repository=message_repository,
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
