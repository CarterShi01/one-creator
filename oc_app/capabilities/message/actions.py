"""What a person can ask an Agent to do with their Messages."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="message", name="review", title="审阅",
        description="Walk the person through their open Messages one by one and record what they decide.",
        sentence="请用 OC 的 message/review 带我过一遍还没处理的消息。",
        uses=("message/list-messages", "message/get-message", "message/mark-message-read",
              "message/acknowledge-message", "message/snooze-message"),
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
