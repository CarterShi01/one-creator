"""Automation owner module public composition surface."""

from .adapters import SqlAutomationRepository, schema_contributions
from .api import (
    AutomationAPI, AutomationActor, AutomationConflict, AutomationModule, MessageConflict,
    MessageSink,
)
from .application import AutomationApplication, RouterWakeGate

__all__ = [
    "AutomationAPI", "AutomationActor", "AutomationApplication", "AutomationConflict",
    "AutomationModule", "MessageConflict", "MessageSink", "RouterWakeGate",
    "SqlAutomationRepository", "schema_contributions",
]
