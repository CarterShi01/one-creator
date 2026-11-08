"""External desktop-Agent notification adapters for the OC plugin boundary."""

from .providers import (
    DuMateSessionEventAdapter, GrokStandardWebhookAdapter,
    QwenWorkHookAdapter, WorkBuddyLocalAssistantAdapter,
)
from .routes import routes_from_file

__all__ = [
    "DuMateSessionEventAdapter", "GrokStandardWebhookAdapter", "QwenWorkHookAdapter",
    "WorkBuddyLocalAssistantAdapter", "routes_from_file",
]
