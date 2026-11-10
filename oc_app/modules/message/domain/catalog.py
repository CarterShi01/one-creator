"""Closed producer catalog for durable principal-addressed Messages."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MessageDefinition:
    producer_id: str
    kind: str
    priority: str
    completion_policy: str


MESSAGE_TYPES: dict[str, MessageDefinition] = {
    # ``automation.prefect`` was retired with Prefect on 2026-11-10; nothing
    # publishes these four types any more. They stay so stored Messages and the
    # legacy-inbox migration report still validate. Work leases use
    # ``work.dispatch``.
    "automation.hitl.waiting": MessageDefinition(
        "automation.prefect", "action_required", "urgent", "source",
    ),
    "automation.attempt.blocked": MessageDefinition(
        "automation.prefect", "action_required", "high", "source",
    ),
    "automation.attempt.completed": MessageDefinition(
        "automation.prefect", "update", "normal", "acknowledge",
    ),
    "automation.dispatch.unroutable": MessageDefinition(
        "automation.prefect", "action_required", "high", "source",
    ),
    "work.dispatch.available": MessageDefinition(
        "work.dispatch", "update", "normal", "source",
    ),
    "work.dispatch.unclaimed": MessageDefinition(
        "work.dispatch", "action_required", "high", "source",
    ),
    "work.lease.waiting": MessageDefinition(
        "work.dispatch", "action_required", "urgent", "source",
    ),
    "work.lease.blocked": MessageDefinition(
        "work.dispatch", "action_required", "high", "source",
    ),
    "work.lease.completed": MessageDefinition(
        "work.dispatch", "update", "normal", "acknowledge",
    ),
    "project.knowledge-promotion.pending": MessageDefinition(
        "project.knowledge-promotion", "action_required", "high", "source",
    ),
    "operations.component.red": MessageDefinition(
        "operations.health", "action_required", "high", "source",
    ),
    "operations.learning_observability.stale": MessageDefinition(
        "operations.host-watchdog", "action_required", "urgent", "source",
    ),
    "idea_factory.daily_top3": MessageDefinition(
        "idea_factory.daily", "update", "normal", "acknowledge",
    ),
}

KINDS = frozenset({"action_required", "update"})
PRIORITIES = frozenset({"urgent", "high", "normal", "low"})
STATES = frozenset({"open", "resolved", "withdrawn"})


def definition_for(message_type: str, producer_id: str) -> MessageDefinition:
    definition = MESSAGE_TYPES.get(str(message_type or "").strip())
    if definition is None:
        raise ValueError("unknown Message type")
    if definition.producer_id != str(producer_id or "").strip():
        raise PermissionError("producer is not registered for Message type")
    return definition


__all__ = [
    "KINDS", "MESSAGE_TYPES", "PRIORITIES", "STATES", "MessageDefinition",
    "definition_for",
]
