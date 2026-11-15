from contexture import Role

from .actions import action_skills
from .inbox import (
    AcknowledgeMessage, GetMessage, ListMessages, MarkMessageRead, SnoozeMessage,
)
from .router import RouterRole


class AutomationRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="automation",
            description="What waits for this person, and the router that keeps watch for them.",
            instructions=(
                "A message is something this person should know or act on; it is not a "
                "conversation turn. Get the message first, then open the task or project it "
                "points to. Do not infer what happened from the summary, and do not treat "
                "read, snooze or a Tool succeeding as the matter being done: the matter is "
                "settled in the module that owns it. Never list messages merely to complete "
                "an unrelated request. If this person named you their router, enter `router`; "
                "its Tools refuse every other connection."
            ),
            tools=[
                ListMessages(), GetMessage(), MarkMessageRead(), SnoozeMessage(),
                AcknowledgeMessage(),
            ],
            children=[RouterRole()],
            skills=action_skills(),
        )


__all__ = ["AutomationRole"]
