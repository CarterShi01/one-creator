"""Deprecated import path for operator-installed Agent notification plugins.

The code moved to ``oc_app.modules.automation.delivery`` (module consolidation,
2026-11). A plugin loaded through ``OC_AGENT_NOTIFICATION_PLUGIN`` may still
``import oc_app.modules.notifications``; a failed import would stop the service
from starting, so the four plugin contract types stay reachable here.

This is a single file, not a module package (check_domain_layout ignores it).
Delete it once the test machine confirms no installed plugin still imports
this path; new code imports ``oc_app.modules.automation.delivery.api``.
"""

from oc_app.modules.automation.delivery.api import (
    AgentDeliveryReceipt, AgentNotificationEvent, AgentNotificationPublisher,
    AgentNotificationRoute,
)

__all__ = [
    "AgentDeliveryReceipt", "AgentNotificationEvent", "AgentNotificationPublisher",
    "AgentNotificationRoute",
]
