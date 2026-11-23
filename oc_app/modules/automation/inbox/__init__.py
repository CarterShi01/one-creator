"""Inbox component of Automation: durable, principal-addressed Messages."""

from .adapters import BoundMessageSink, ObjectDbMessageRepository
from .api import InboxAPI, MessageActor, MessageConflict, MessageSink
from .application import MessageApplication

__all__ = [
    "BoundMessageSink", "InboxAPI", "MessageActor", "MessageApplication",
    "MessageConflict", "MessageSink", "ObjectDbMessageRepository",
]
