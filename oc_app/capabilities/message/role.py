from contexture import Role

from .actions import action_skills
from .tools import (
    AcknowledgeMessage, GetMessage, ListMessages, MarkMessageRead, SnoozeMessage,
)


class MessageRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="message",
            description="Read and disposition this principal's durable Inbox.",
            instructions=(
                "Message is durable attention addressed to the current principal, not a Session turn. "
                "Handle it in the current Session: get the Message first, then open its typed owner refs. "
                "Do not infer source truth from the summary, and do not treat read, snooze, or tool success "
                "as source completion. Re-read the owner fact and Message after writes. Never enumerate the "
                "Inbox merely to complete an unrelated request, and never create or wake another Session."
            ),
            tools=[
                ListMessages(), GetMessage(), MarkMessageRead(), SnoozeMessage(),
                AcknowledgeMessage(),
            ],
            skills=action_skills(),
        )


__all__ = ["MessageRole"]
