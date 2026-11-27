"""What a person can ask an Agent to do with the Team."""
from ..actions import Action, Variant, skills

ACTIONS = (
    Action(
        module="team", name="consult", title="问问谁合适",
        icon="message-circle-question-mark", prominent=True,
        group="use", order=10,
        hint="让 Agent 查找适用的职责与做法；不要求创建任务或分配执行者。只读。",
        description=(
            "Say which Team member suits a piece of work and what the Team lacks for it; read only."
        ),
        sentence="请用 OC 的 team/consult 帮我看看这件事适合由谁来做。",
        uses=("team/list-roster", "team/scope-roster", "team/get-role", "team/list-resources",
              "team/list-hands"),
    ),
    Action(
        module="team", name="discuss", title="组织讨论",
        icon="messages-square", prominent=True,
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
        icon="lightbulb", prominent=True,
        group="new", order=20,
        hint="让 Agent 把证明好用的方法写成职责 / 做法草案，不必先选执行 Agent。你采纳后才生效。",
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
        icon="lightbulb", prominent=True, requires=("member.accepted",),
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
        icon="user-plus", prominent=True,
        group="new", order=10,
        hint="让 Agent 查重后拟一份职责与方法草案；通用职责不要求执行 Hand。决定前显示为「培养中」。",
        description=(
            "Propose a reusable business Role, optionally with Skills, using one bounded "
            "oc.team-graph-draft/2 intent at the accepted base_revision. Do not invent a Hand; "
            "legacy execution-specific add_profile drafts remain supported."
        ),
        sentence="请用 OC 的 team/hire 帮我给团队招一个新成员。",
        uses=("team/list-roster", "team/scope-roster", "team/get-role", "team/list-resources",
              "team/list-hands", "team/list-drafts", "team/create-draft"),
    ),
    Action(
        module="team", name="assign", title="借用它的做法", target="member",
        icon="send", prominent=True, requires=("member.accepted",),
        group="use", order=10,
        hint="把这个职责的方法交给你的 Agent 使用；复制不等于执行，不创建或分配工作。",
        description=(
            "Read the accepted native capability_ref and use that Role's methods with the person's "
            "Agent; no Work allocation is required. Generic business Roles are not assignable Profiles."
        ),
        sentence="请用 OC 的 team/assign，读取团队职责「{target}」的当前方法并用于这件事，不要因此创建或分配任务。",
        uses=("team/get-role", "team/list-roster"),
    ),
    Action(
        module="team", name="organize", title="整理团队",
        icon="layers", prominent=True,
        group="organize", order=10,
        hint="让 Agent 理顺团队：职责重叠、说明不清、过时的能力。每项改动都是草案，你采纳后才生效。",
        description=(
            "Tidy the Team: overlapping members, unclear or stale instructions, each change as a "
            "draft the person decides on; removals are suggestions only."
        ),
        sentence="请用 OC 的 team/organize 整理我的团队。",
        variants=(
            Variant(name="all", title="全面整理", hint="重叠、说不清、过时、没人用的，都看一遍。",
                    sentence="请用 OC 的 team/organize 整理我的团队。"),
            Variant(name="overlap", title="只查重叠", hint="只找职责重叠的成员和写重复的能力。",
                    sentence="请用 OC 的 team/organize 整理我的团队，只看职责重叠的成员和能力。"),
            Variant(name="stale", title="只查过时", hint="只找过时或没人用的能力。",
                    sentence="请用 OC 的 team/organize 整理我的团队，只看过时或没人用的能力。"),
        ),
        uses=("team/list-roster", "team/get-role", "team/list-resources", "team/list-drafts",
              "team/create-draft"),
    ),
    Action(
        module="team", name="gaps", title="盘点缺什么",
        icon="clipboard", prominent=True,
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
        module="team", name="share-draft", title="生成分享草稿", target="member", kind="direct",
        icon="send", requires=("member.accepted",),
        command="team.share-draft", group="use", order=35,
        hint="在本实例固定所选已接纳成员及允许的定义闭包，到发件箱核对；不上传、不发送。",
    ),
    Action(
        module="team", name="edit", title="编辑", target="member", kind="direct",
        icon="pencil", requires=("member.accepted",),
        command="team.edit", group="organize", order=10,
        hint="修改这个成员的说明。改动先成为草案，你确认后才生效。",
    ),
    Action(
        module="team", name="history", title="历史版本", target="member", kind="direct",
        icon="history", requires=("member.accepted",),
        command="team.history", group="review", order=10,
        hint="查看团队的历次版本和这个成员改过什么，需要时退回早先的版本。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
