"""Build Automation's components and wire them to each other.

The composition root passes only cross-module ports (Account, Audit, the
change publisher, the storage factory, the clock and the caller); the lines
between Automation's own components are drawn here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True)
class Automation:
    """The assembled module; implements ``api.facade.AutomationModule``."""

    inbox: MessageApplication
    clock: Callable[[], str]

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


def assemble_automation(*, relational, clock: Callable[[], str],
                        caller_id: Callable[[], str],
                        principal_exists: Callable[[str], bool],
                        receipts: ReceiptWriter | None = None,
                        changes: ChangePublisher | None = None,
                        notification_observer: Callable[[dict], object] | None = None,
                        ) -> Automation:
    """Build the Inbox and subscribe its Agent-change notices."""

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
    return Automation(inbox=inbox, clock=clock)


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


__all__ = ["Automation", "assemble_automation", "standalone_sink"]
