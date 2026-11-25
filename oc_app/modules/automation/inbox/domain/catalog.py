"""Closed producer catalog for durable principal-addressed Messages."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MessageDefinition:
    producer_id: str
    kind: str
    priority: str
    completion_policy: str
    #: The module whose page a person opens to deal with it: ``work``,
    #: ``project``, ``team``, ``agent``, ``system`` or ``automation``.
    module: str = "automation"
    #: True when the content came from outside OC. Such text is data only.
    external: bool = False


MESSAGE_TYPES: dict[str, MessageDefinition] = {
    "work.dispatch.available": MessageDefinition(
        "work.dispatch", "update", "normal", "source", "work",
    ),
    "work.dispatch.unclaimed": MessageDefinition(
        "work.dispatch", "action_required", "high", "source", "work",
    ),
    "work.lease.waiting": MessageDefinition(
        "work.dispatch", "action_required", "urgent", "source", "work",
    ),
    "work.lease.blocked": MessageDefinition(
        "work.dispatch", "action_required", "high", "source", "work",
    ),
    "work.lease.completed": MessageDefinition(
        "work.dispatch", "update", "normal", "acknowledge", "work",
    ),
    "project.knowledge-promotion.pending": MessageDefinition(
        "project.knowledge-promotion", "action_required", "high", "source", "project",
    ),
    # "An Agent changed something here": one open Message per subject until the
    # person looks. Published only for writes made through an Agent connection.
    "project.change": MessageDefinition(
        "project.changes", "update", "low", "acknowledge", "project",
    ),
    "team.change": MessageDefinition(
        "team.changes", "update", "low", "acknowledge", "team",
    ),
    "work.change": MessageDefinition(
        "work.changes", "update", "low", "acknowledge", "work",
    ),
    # An Agent archived one of its sessions or rewrote its self-description.
    "agent.change": MessageDefinition(
        "agent.changes", "update", "low", "acknowledge", "agent",
    ),
    "operations.component.red": MessageDefinition(
        "operations.health", "action_required", "high", "source", "system",
    ),
    "operations.learning_observability.stale": MessageDefinition(
        "operations.host-watchdog", "action_required", "urgent", "source", "system",
    ),
    "information.event.received": MessageDefinition(
        "information.ingress", "update", "normal", "acknowledge", "automation", True,
    ),
    "idea_factory.daily_top3": MessageDefinition(
        "idea_factory.daily", "update", "normal", "acknowledge", "automation", True,
    ),
    # A schedule the person set to "ask me first" came due; one per due slot.
    "automation.schedule.due": MessageDefinition(
        "automation.schedules", "action_required", "normal", "source", "automation",
    ),
}

KINDS = frozenset({"action_required", "update"})
PRIORITIES = frozenset({"urgent", "high", "normal", "low"})
STATES = frozenset({"open", "resolved", "withdrawn"})
MODULES = frozenset({"work", "project", "team", "agent", "system", "automation"})


def definition_for(message_type: str, producer_id: str) -> MessageDefinition:
    definition = MESSAGE_TYPES.get(str(message_type or "").strip())
    if definition is None:
        raise ValueError("unknown Message type")
    if definition.producer_id != str(producer_id or "").strip():
        raise PermissionError("producer is not registered for Message type")
    return definition


def module_of(message_type: str) -> str:
    """The module a Message type belongs to; unknown types land on Automation."""

    definition = MESSAGE_TYPES.get(str(message_type or "").strip())
    return definition.module if definition is not None else "automation"


def is_external(message_type: str) -> bool:
    definition = MESSAGE_TYPES.get(str(message_type or "").strip())
    return bool(definition and definition.external)


__all__ = [
    "KINDS", "MESSAGE_TYPES", "MODULES", "PRIORITIES", "STATES", "MessageDefinition",
    "definition_for", "is_external", "module_of",
]
