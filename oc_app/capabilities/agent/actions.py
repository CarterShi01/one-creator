"""What a person can ask an Agent to do about the Agents connected to OC."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="agent", name="inventory", title="盘点",
        description="Have this Agent state what it is, what it can do and what it runs on a schedule, and record it in OC.",
        sentence="请用 OC 的 agent/inventory 盘点你自己：你会什么、连着什么、有哪些定时任务，并记到 OC。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
