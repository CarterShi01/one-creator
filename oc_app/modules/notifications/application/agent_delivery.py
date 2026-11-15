"""Provider-neutral delivery of durable OC Message wake-ups to external Agents.

This module owns neither supplier credentials nor Agent Sessions.  A route may
only tell an Agent that a durable Message is available; source truth and the
acknowledgement path remain the authenticated OC MCP Message capability.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
import hashlib
import re


_REF = re.compile(r"^message://[A-Za-z0-9._~:/-]{1,240}$")
_PRINCIPAL_REF = re.compile(r"^principal://[A-Za-z0-9._~:/-]{1,220}$")
_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_RANK = {"ok": 0, "info": 1, "normal": 1, "high": 2, "critical": 3, "urgent": 3}


def _bounded(value: object, *, maximum: int, label: str) -> str:
    selected = str(value or "").strip()
    if not selected or len(selected) > maximum or any(ord(character) < 32 for character in selected):
        raise ValueError(f"invalid Agent notification {label}")
    return selected


@dataclass(frozen=True, slots=True)
class AgentNotificationEvent:
    notification_id: str
    event_type: str
    message_ref: str
    priority: str
    created_at: str
    title: str = "One Creator has durable attention"
    instruction: str = (
        "Use the connected OC MCP. If this person named you their router, enter "
        "automation/router and call inbox. Otherwise open automation, get this "
        "message, verify the facts it points to, and record what was done through "
        "OC. Delivery is not completion."
    )

    def __post_init__(self) -> None:
        if not self.notification_id.startswith("ntf_") or len(self.notification_id) != 36:
            raise ValueError("invalid Agent notification id")
        _bounded(self.event_type, maximum=80, label="type")
        if not _REF.fullmatch(self.message_ref):
            raise ValueError("invalid Agent notification Message ref")
        if self.priority not in _RANK:
            raise ValueError("invalid Agent notification priority")
        _bounded(self.created_at, maximum=64, label="time")
        _bounded(self.title, maximum=120, label="title")
        _bounded(self.instruction, maximum=800, label="instruction")

    def public(self) -> dict:
        return {
            "schema": "oc.agent-notification/1",
            "notification_id": self.notification_id,
            "type": self.event_type,
            "message_ref": self.message_ref,
            "priority": self.priority,
            "created_at": self.created_at,
            "title": self.title,
            "instruction": self.instruction,
            "dedupe_key": self.notification_id,
            "reply": {
                "channel": "oc-mcp",
                "role": "automation",
                "read_tool": "automation/get-message",
                "disposition_tools": ["automation/mark-message-read", "automation/snooze-message",
                                      "automation/acknowledge-message"],
                "router_tool": "automation/router/inbox",
            },
        }


@dataclass(frozen=True, slots=True)
class AgentDeliveryReceipt:
    state: str
    provider_ref: str | None = None

    def __post_init__(self) -> None:
        if self.state not in {"provider-accepted", "queued-next-activity", "rejected", "unknown"}:
            raise ValueError("invalid Agent delivery receipt state")
        if self.provider_ref is not None:
            _bounded(self.provider_ref, maximum=240, label="provider ref")

    def public(self) -> dict:
        return {"state": self.state, "provider_ref": self.provider_ref}


@dataclass(frozen=True, slots=True)
class AgentNotificationRoute:
    route_id: str
    principal_ref: str
    provider: str
    deliver: Callable[[AgentNotificationEvent], AgentDeliveryReceipt]
    minimum_priority: str = "high"

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.route_id) or not _ID.fullmatch(self.provider):
            raise ValueError("invalid Agent notification route")
        if not _PRINCIPAL_REF.fullmatch(self.principal_ref):
            raise ValueError("invalid Agent notification principal")
        if self.minimum_priority not in _RANK:
            raise ValueError("invalid Agent notification minimum priority")
        if not callable(self.deliver):
            raise ValueError("Agent notification route needs a delivery adapter")


@dataclass(slots=True)
class AgentNotificationPublisher:
    routes: tuple[AgentNotificationRoute, ...]

    def __init__(self, routes: Iterable[AgentNotificationRoute] = ()) -> None:
        selected = tuple(routes)
        route_ids = [route.route_id for route in selected]
        if len(route_ids) != len(set(route_ids)):
            raise ValueError("duplicate Agent notification route")
        self.routes = selected

    @staticmethod
    def _event(message: dict, route: AgentNotificationRoute) -> AgentNotificationEvent:
        message_id = _bounded(message.get("message_id"), maximum=160, label="Message id")
        message_ref = str(message.get("ref") or f"message://{message_id}")
        digest = hashlib.sha256((route.route_id + "\0" + message_id).encode()).hexdigest()[:32]
        return AgentNotificationEvent(
            notification_id="ntf_" + digest,
            event_type="oc.message.available",
            message_ref=message_ref,
            priority=str(message.get("priority") or "normal"),
            created_at=_bounded(message.get("occurred_at") or message.get("created_at"), maximum=64, label="time"),
        )

    def publish(self, message: dict) -> dict:
        recipient = str(message.get("recipient_ref") or "")
        priority = str(message.get("priority") or "normal")
        attempts: list[dict] = []
        for route in self.routes:
            if route.principal_ref != recipient or _RANK.get(priority, -1) < _RANK[route.minimum_priority]:
                continue
            try:
                event = self._event(message, route)
                receipt = route.deliver(event)
                value = receipt.public()
            except Exception:
                # Delivery is an observer of the durable Message transaction.
                # A provider outage must never roll back or counterfeit source truth.
                value = {"state": "unknown", "provider_ref": None}
            attempts.append({"route_id": route.route_id, "provider": route.provider, **value})
        return {
            "attempted": len(attempts),
            "accepted": sum(item["state"] in {"provider-accepted", "queued-next-activity"} for item in attempts),
            "deliveries": attempts,
        }


@dataclass(frozen=True, slots=True)
class NotificationFanout:
    publishers: tuple[Callable[[dict], dict], ...]

    def publish(self, message: dict) -> dict:
        results = []
        for publisher in self.publishers:
            try:
                results.append(publisher(message))
            except Exception:
                results.append({"error": "notification-observer-failed"})
        return {"publishers": results}


__all__ = [
    "AgentDeliveryReceipt", "AgentNotificationEvent", "AgentNotificationPublisher",
    "AgentNotificationRoute", "NotificationFanout",
]
