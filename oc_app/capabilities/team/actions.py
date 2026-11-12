"""What a person can ask an Agent to do with the Team."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="team", name="consult", title="问问团队",
        description="Help the person decide who in the Team suits a piece of work and what is missing.",
        sentence="请用 OC 的 team/consult 帮我看看这件事适合由谁来做。",
        uses=("team/ops/inspect/list-roster", "team/ops/inspect/scope-roster",
              "team/ops/inspect/get-role", "team/ops/inspect/list-resources",
              "team/ops/inspect/list-hands"),
    ),
    Action(
        module="team", name="capture", title="沉淀能力",
        description="Propose turning a method that proved useful into a Team ability, as a draft the person decides on.",
        sentence="请用 OC 的 team/capture，把这次用到的方法沉淀成团队能力。",
        uses=("team/ops/inspect/list-roster", "team/ops/inspect/list-resources",
              "team/ops/govern/list-drafts", "team/ops/govern/create-draft"),
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
