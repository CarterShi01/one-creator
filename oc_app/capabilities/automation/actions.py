"""What a person can ask an Agent to do with what is waiting for them."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="automation", name="review", title="审阅",
        icon="circle-check",
        description="Walk the person through what is waiting for them, one item at a time, and record what they decide.",
        sentence="请用 OC 的 automation/review 带我过一遍等我处理的事。",
        uses=("automation/inbox/list-messages", "automation/inbox/get-message",
              "automation/inbox/mark-message-read", "automation/inbox/acknowledge-message",
              "automation/inbox/snooze-message"),
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
