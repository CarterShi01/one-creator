"""What a person can ask an Agent to do about the Agents connected to OC."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="agent", name="inventory", title="盘点",
        description="Have this Agent state what it is, what it can do and what it runs on a schedule, and record it in OC.",
        sentence="请用 OC 的 agent/inventory 盘点你自己：你会什么、连着什么、有哪些定时任务，并记到 OC。",
    ),
    Action(
        module="agent", name="overview", title="看全部",
        description="Tell the person which Agents are connected to OC, what each is doing and what each runs.",
        sentence="请用 OC 的 agent/overview 告诉我现在有哪些 Agent 连着 OC、各自在做什么。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
