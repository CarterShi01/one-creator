"""Closed V1 catalog for deterministic reports to the Founder."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SignalDefinition:
    producer_id: str
    mode: str
    blocking: bool
    group: str
    severity: str
    resolution: str


SIGNAL_TYPES: dict[str, SignalDefinition] = {
    "automation.hitl.waiting": SignalDefinition(
        "automation.prefect", "action_required", True, "workflow", "critical", "source",
    ),
    "automation.attempt.blocked": SignalDefinition(
        "automation.prefect", "action_required", False, "workflow", "high", "source",
    ),
    "automation.attempt.completed": SignalDefinition(
        "automation.prefect", "update", False, "workflow", "info", "acknowledge",
    ),
    "automation.dispatch.unroutable": SignalDefinition(
        "automation.prefect", "action_required", False, "workflow", "high", "source",
    ),
    "project.knowledge-promotion.pending": SignalDefinition(
        "project.knowledge-promotion", "action_required", False,
        "decision", "high", "source",
    ),
    "operations.component.red": SignalDefinition(
        "operations.health", "action_required", False, "infra", "high", "source",
    ),
    "operations.learning_observability.stale": SignalDefinition(
        "operations.host-watchdog", "action_required", False, "infra", "critical", "source",
    ),
    "notebook.inbox.backlog": SignalDefinition(
        "notebook.metadata", "action_required", False, "digest", "info", "source",
    ),
    "idea_factory.daily_top3": SignalDefinition(
        "idea_factory.daily", "update", False, "digest", "info", "acknowledge",
    ),
}

GROUPS = frozenset(("decision", "workflow", "digest", "external", "cost", "infra"))
SEVERITIES = frozenset(("critical", "high", "info", "ok"))
STATES = frozenset(("open", "resolved"))


def definition_for(signal_type: str, producer_id: str) -> SignalDefinition:
    definition = SIGNAL_TYPES.get(str(signal_type or "").strip())
    if definition is None:
        raise ValueError("unknown FounderSignal type")
    if definition.producer_id != str(producer_id or "").strip():
        raise PermissionError("producer is not registered for FounderSignal type")
    return definition


__all__ = [
    "GROUPS", "SEVERITIES", "SIGNAL_TYPES", "STATES", "SignalDefinition",
    "definition_for",
]
