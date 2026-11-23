"""The caller's own messages: read them and record what the person did with each."""

from contexture import Role, Tool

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


class InboxRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="inbox",
            description="The messages addressed to this person: read them and record what they did with each.",
            instructions=(
                "A message is something this person should know or act on; it is not a "
                "conversation turn. Get the message first, then open the task or project it "
                "points to. Do not infer what happened from the summary, and do not treat "
                "read, snooze or a Tool succeeding as the matter being done: the matter is "
                "settled in the module that owns it. Never list messages merely to complete "
                "an unrelated request."
            ),
            tools=[
                ListMessages(), GetMessage(), MarkMessageRead(), SnoozeMessage(),
                AcknowledgeMessage(),
            ],
        )


__all__ = [
    "AcknowledgeMessage", "GetMessage", "InboxRole", "ListMessages", "MarkMessageRead",
    "SnoozeMessage",
]
