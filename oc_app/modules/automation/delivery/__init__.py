"""Delivery component of Automation: browser push and Agent wake-ups.

It only sends Messages that already exist; it never produces one.
"""

from .adapters import ObjectDbNotificationRepository, PyWebPushProvider
from .api import (
    AgentDeliveryReceipt, AgentNotificationEvent, AgentNotificationPublisher,
    AgentNotificationRoute, DeliveryAPI, WakeGate,
)
from .application import (
    NotificationActor, NotificationApplication, NotificationFanout, NotificationPublisher,
    PushDeliveryError,
)

__all__ = [
    "AgentDeliveryReceipt", "AgentNotificationEvent", "AgentNotificationPublisher",
    "AgentNotificationRoute", "DeliveryAPI", "NotificationActor", "NotificationApplication",
    "NotificationFanout", "NotificationPublisher", "ObjectDbNotificationRepository",
    "PushDeliveryError", "PyWebPushProvider", "WakeGate",
]
