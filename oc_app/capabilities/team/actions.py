"""What a person can ask an Agent to do with the Team."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="team", name="consult", title="问问谁合适",
        group="use", order=10,
        hint="让 Agent 帮你看看一件事适合交给团队里的哪个成员，还缺什么。",
        description="Help the person decide who in the Team suits a piece of work and what is missing.",
        sentence="请用 OC 的 team/consult 帮我看看这件事适合由谁来做。",
        uses=("team/ops/inspect/list-roster", "team/ops/inspect/scope-roster",
              "team/ops/inspect/get-role", "team/ops/inspect/list-resources",
              "team/ops/inspect/list-hands"),
    ),
    Action(
        module="team", name="capture", title="沉淀能力",
        group="new", order=10,
        hint="让 Agent 把这次证明好用的方法写成团队能力的草案，由你决定是否采纳。",
        description="Propose turning a method that proved useful into a Team ability, as a draft the person decides on.",
        sentence="请用 OC 的 team/capture，把这次用到的方法沉淀成团队能力。",
        uses=("team/ops/inspect/list-roster", "team/ops/inspect/list-resources",
              "team/ops/govern/list-drafts", "team/ops/govern/create-draft"),
    ),
    # What the page does itself: no sentence, no Skill, no MCP node.
    Action(
        module="team", name="edit", title="编辑", target="member", kind="direct",
        command="team.edit", group="organize", order=10,
        hint="修改这个成员的说明。改动先成为草案，你确认后才生效。",
    ),
    Action(
        module="team", name="history", title="历史版本", target="member", kind="direct",
        command="team.history", group="organize", order=20,
        hint="查看团队的历次版本和这个成员改过什么，需要时退回早先的版本。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
