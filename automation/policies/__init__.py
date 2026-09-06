"""Adjustable automatic execution policies."""

from .execution import AUTOMATION_EXECUTION_POLICY, recovery_message, session_signal
from .dispatch import (
    AUTOMATION_DISPATCH_POLICY, dispatch_decision, placement_identity,
    require_dispatchable,
)

__all__ = [
    "AUTOMATION_DISPATCH_POLICY", "AUTOMATION_EXECUTION_POLICY",
    "dispatch_decision", "placement_identity", "recovery_message",
    "require_dispatchable", "session_signal",
]
