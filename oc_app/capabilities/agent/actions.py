"""What a person can ask an Agent to do about the Agents connected to OC."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="agent", name="inventory", title="盘点",
        group="organize", order=10,
        hint="把这句话发给一个 Agent，它会说明自己会什么、连着什么，写成它在 OC 里的自述。",
        description=(
            "Have this Agent write what it can do and what it is connected to as its self-description "
            "in OC, and record its schedules under resident."
        ),
        uses=("agent/read-self-description", "agent/write-self-description"),
        sentence="请用 OC 的 agent/inventory 盘点你自己：你会什么、连着什么、有哪些定时任务，并记到 OC。",
    ),
    # What the page does itself: no sentence, no Skill, no MCP node.
    Action(
        module="agent", name="connect", title="接入 Agent", kind="direct",
        command="agent.connect", group="new", order=10,
        hint="打开「接入新 Agent」，按步骤把你的 Agent 连到 OC。",
    ),
    # Renaming or disconnecting one Agent needs connection-scope operations
    # that do not exist yet (one OAuth-connected Agent cannot be cut off on
    # its own). The buttons keep their place and stay out of the catalog.
    Action(
        module="agent", name="rename", title="改名", target="agent", kind="direct",
        command="agent.rename", group="organize", order=20, available=False,
        hint="给这个 Agent 起一个你认得出的名字。",
    ),
    Action(
        module="agent", name="disconnect", title="断开", target="agent", kind="direct",
        command="agent.disconnect", group="organize", order=30, available=False,
        hint="断开这个 Agent 与 OC 的连接，它之后不能再读写 OC。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
