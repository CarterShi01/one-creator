"""The Automation module facade: what the composition root holds of it.

A leaf like ``producer.py``: Protocols only, nothing under ``oc_app.modules``.
The components' own APIs (``inbox.api.InboxAPI``, ``router.api.RouterAPI``,
``delivery.api.DeliveryAPI``, ``sources.api.SourcesAPI``,
``reports.api.ReportsAPI``) serve their HTTP and MCP adapters.
"""

from __future__ import annotations

from typing import Literal, Protocol

from .producer import MessageSink


class AutomationModule(Protocol):
    """Built by ``automation.assembly.assemble_automation``."""

    #: The Inbox component (``InboxAPI``).
    inbox: object
    #: The Router component (``RouterAPI``), once attached.
    router: object
    #: The Delivery component (``DeliveryAPI``): browser-push subscriptions.
    delivery: object
    #: The Sources component (``SourcesAPI``): events received from outside.
    sources: object
    #: The Reports component (``ReportsAPI``), once attached.
    reports: object

    def message_sink(self, producer_id: str,
                     recipient: Literal["caller"] | None = None) -> MessageSink:
        """A sink bound to one producer.

        ``recipient=None`` addresses the deployment-configured recipient
        (``OC_MESSAGE_RECIPIENT_REF``); ``"caller"`` addresses whoever is making
        the current request.
        """
        ...

    def is_router_connection(self, principal_ref: str, client_id: str) -> bool:
        """True when this Agent connection holds its owner's router seat."""
        ...


__all__ = ["AutomationModule"]
