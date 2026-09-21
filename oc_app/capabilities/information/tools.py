"""Contexture projection of InformationAPI for InfoInteractionOfficer."""

from contexture import Tool

from oc_app.capabilities.access import services


class ListInformationEvents(Tool):
    def __init__(self):
        super().__init__(name="list-events", description="List external information events and their Officer-owned pipeline state.", read_only=True)

    async def invoke(self, status: str = "", limit: int = 100):
        return services(self).information_api.overview(status, limit)


class GetInformationEvent(Tool):
    def __init__(self):
        super().__init__(name="get-event", description="Read one canonical external information event with its evidence and transition history.", read_only=True)

    async def invoke(self, event_id: str):
        return services(self).information_api.get_event(event_id)


class IngestInformationEvent(Tool):
    def __init__(self):
        super().__init__(name="ingest-event", description="Record one connector event idempotently before InfoInteractionOfficer evaluates it.")

    async def invoke(self, source: str, source_event_id: str, payload: dict,
                     kind: str = "message", occurred_at: str = "",
                     thread_ref: str = "", priority: str = "p2"):
        return services(self).information_api.ingest(
            source=source, source_event_id=source_event_id, payload=payload, kind=kind,
            occurred_at=occurred_at, thread_ref=thread_ref, priority=priority,
        )


class EnrichInformationEvent(Tool):
    def __init__(self):
        super().__init__(name="enrich-event", description="Run Information's enrichment stage to extract usable text and source evidence.")

    async def invoke(self, event_id: str):
        return services(self).information_api.enrich(event_id)


class TriageInformationEvent(Tool):
    def __init__(self):
        super().__init__(name="triage-event", description="Record InfoInteractionOfficer's value, priority and action decision for one event.")

    async def invoke(self, event_id: str, decision: str, summary: str = "",
                     priority: str = "", action_ref: str = ""):
        return services(self).information_api.record_triage(
            event_id=event_id, decision=decision, summary=summary,
            priority=priority, action_ref=action_ref,
        )


class QueueInformationDelivery(Tool):
    def __init__(self):
        super().__init__(name="queue-delivery", description="Queue an Officer-approved reply in the Information Outbox for reliable delivery.")

    async def invoke(self, event_id: str, channel: str, target: str, body: str,
                     thread_ref: str = "", delivery_id: str = ""):
        return services(self).information_api.queue_delivery(
            event_id=event_id, channel=channel, target=target, body=body,
            thread_ref=thread_ref, delivery_id=delivery_id,
        )


__all__ = [
    "EnrichInformationEvent", "GetInformationEvent", "IngestInformationEvent",
    "ListInformationEvents", "QueueInformationDelivery", "TriageInformationEvent",
]
