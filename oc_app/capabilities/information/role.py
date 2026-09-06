from contexture import Role

from .tools import (
    EnrichInformationEvent, GetInformationEvent, IngestInformationEvent,
    ListInformationEvents, QueueInformationDelivery, TriageInformationEvent,
)


class InformationRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="information",
            description="Own external information intake, judgment, action and delivery.",
            instructions=(
                "This capability is operated by InfoInteractionOfficer in Information Hermes. "
                "Every transport envelope enters ingest first; Information enrichment only adds evidence; "
                "the Officer alone records triage and may then queue an Information Outbox delivery."
            ),
            tools=[
                ListInformationEvents(), GetInformationEvent(), IngestInformationEvent(),
                EnrichInformationEvent(), TriageInformationEvent(), QueueInformationDelivery(),
            ],
        )


__all__ = ["InformationRole"]
