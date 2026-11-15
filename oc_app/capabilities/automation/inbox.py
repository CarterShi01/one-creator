"""The caller's own messages: read them and record what the person did with each."""

from contexture import Tool

from oc_app.capabilities.access import services


class ListMessages(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-messages", description="List durable attention addressed to the authenticated principal.", read_only=True)

    async def invoke(self, state: str = "open", kind: str = "", priority: str = "",
                     cursor: str = "", limit: int = 100,
                     include_snoozed: bool = False) -> dict:
        return services(self).message_api.list_messages(
            state, kind, priority, cursor, limit, include_snoozed,
        )


class GetMessage(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-message", description="Read one Message addressed to the authenticated principal.", read_only=True)

    async def invoke(self, message_ref: str) -> dict:
        return services(self).message_api.get_message(message_ref)


class MarkMessageRead(Tool):
    def __init__(self) -> None:
        super().__init__(name="mark-message-read", description="Record that the authenticated principal has read a Message.")

    async def invoke(self, message_ref: str, expected_revision: int,
                     idempotency_key: str) -> dict:
        return services(self).message_api.mark_read(
            message_ref, expected_revision, idempotency_key,
        )


class SnoozeMessage(Tool):
    def __init__(self) -> None:
        super().__init__(name="snooze-message", description="Hide a Message from the default Inbox until a future timestamp.")

    async def invoke(self, message_ref: str, until: str, expected_revision: int,
                     idempotency_key: str) -> dict:
        return services(self).message_api.snooze(
            message_ref, until, expected_revision, idempotency_key,
        )


class AcknowledgeMessage(Tool):
    def __init__(self) -> None:
        super().__init__(name="acknowledge-message", description="Acknowledge an open Message whose completion policy is acknowledge.")

    async def invoke(self, message_ref: str, expected_revision: int,
                     idempotency_key: str) -> dict:
        return services(self).message_api.acknowledge(
            message_ref, expected_revision, idempotency_key,
        )


__all__ = [
    "AcknowledgeMessage", "GetMessage", "ListMessages", "MarkMessageRead",
    "SnoozeMessage",
]
