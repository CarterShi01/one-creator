"""What a person can ask an Agent to do with the Team."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="team", name="consult", title="问问谁合适",
        group="use", order=10,
        hint="让 Agent 帮你看一件事适合交给哪个团队成员、还缺什么。只读。",
        description=(
            "Say which Team member suits a piece of work and what the Team lacks for it; read only."
        ),
        sentence="请用 OC 的 team/consult 帮我看看这件事适合由谁来做。",
        uses=("team/list-roster", "team/scope-roster", "team/get-role", "team/list-resources",
              "team/list-hands"),
    ),
    Action(
        module="team", name="discuss", title="组织讨论",
        group="use", order=20,
        hint="让 Agent 请几位团队成员就一个问题轮流发言，收成一份纪要：共识、分歧、建议。不派活。",
        description=(
            "Chair a discussion among a few Team members on one open question and write a memo "
            "(agreed, open, recommended); assigns no work and changes nothing."
        ),
        sentence="请用 OC 的 team/discuss 组织团队成员讨论这个问题。",
        uses=("team/list-roster", "team/get-role"),
    ),
    Action(
        module="team", name="capture", title="沉淀能力",
        group="new", order=20,
        hint="让 Agent 把这次对话里证明好用的方法写成团队能力的草案。你在团队页采纳后才生效。",
        description=(
            "Turn a method that proved useful in the current conversation into a Team ability, as a "
            "draft the person decides on; then record the session."
        ),
        sentence="请用 OC 的 team/capture，把这次用到的方法沉淀成团队能力。",
        uses=("team/list-roster", "team/list-resources", "team/get-role", "team/list-drafts",
              "team/create-draft"),
    ),
    Action(
        module="team", name="capture-member", title="给它沉淀能力", target="member",
        group="new", order=30,
        hint="让 Agent 把这次证明好用的方法写成这个成员的一项能力的草案。你采纳后才生效。",
        description=(
            "Turn a method that proved useful in the current conversation into an ability of one "
            "named Team member, as a draft the person decides on; then record the session."
        ),
        sentence="请用 OC 的 team/capture-member，把这次用到的方法沉淀成团队成员「{target}」的一项能力。",
        uses=("team/get-role", "team/list-drafts", "team/create-draft"),
    ),
    Action(
        module="team", name="hire", title="招新成员",
        group="new", order=10,
        hint="让 Agent 带着建议问清你要什么样的成员，再拟一份草案。它先显示为「培养中」，你采纳后转正。",
        description=(
            "Propose a new Team member for a need the person describes, as an add_profile draft the "
            "person decides on."
        ),
        sentence="请用 OC 的 team/hire 帮我给团队招一个新成员。",
        uses=("team/list-roster", "team/scope-roster", "team/get-role", "team/list-resources",
              "team/list-hands", "team/list-drafts", "team/create-draft"),
    ),
    Action(
        module="team", name="assign", title="让它来做", target="member",
        group="use", order=10,
        hint="让你的 Agent 以这个成员的身份、照它的说明来做你手上的事。动手前它会先说打算怎么做。",
        description=(
            "Do the person's piece of work as one named Team member, following that member's "
            "instructions; changes nothing in OC by itself."
        ),
        sentence="请用 OC 的 team/assign，让团队成员「{target}」来做这件事。",
        uses=("team/get-role", "team/list-roster"),
    ),
    Action(
        module="team", name="organize", title="整理团队",
        group="organize", order=10,
        hint="让 Agent 理顺团队：职责重叠、说明不清、过时的能力。每项改动都是草案，你采纳后才生效。",
        description=(
            "Tidy the Team: overlapping members, unclear or stale instructions, each change as a "
            "draft the person decides on; removals are suggestions only."
        ),
        sentence="请用 OC 的 team/organize 整理我的团队。",
        uses=("team/list-roster", "team/get-role", "team/list-resources", "team/list-drafts",
              "team/create-draft"),
    ),
    Action(
        module="team", name="gaps", title="盘点缺什么",
        group="organize", order=20,
        hint="让 Agent 对照你的项目和任务，看团队还缺哪些成员和能力，并说先补哪个。只读。",
        description=(
            "Compare the Team with the person's Projects and Tasks and report missing members and "
            "abilities, each with its evidence; read only."
        ),
        sentence="请用 OC 的 team/gaps 看看我的团队还缺什么。",
        uses=("team/list-roster", "team/get-role", "team/list-resources", "team/list-hands"),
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
