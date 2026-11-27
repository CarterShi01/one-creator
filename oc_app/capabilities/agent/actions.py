"""What a person can ask an Agent to do about the Agents connected to OC."""
from ..actions import Action, skills

ACTIONS = (
    # Each sentence is said to the Agent it names: the actions act on that
    # Agent's own sessions and self-description, which are this module's Tools.
    # Project pages and Tasks belong to project and work, so the procedures open
    # those modules by name instead of binding their Tools here.
    Action(
        module="agent", name="archive-session", title="归档当前对话", target="agent",
        icon="archive", prominent=True,
        group="organize", order=5,
        hint="发给这个 Agent：它把这次对话的产出分成项目资料、可复用的方法、要做的事，你同意后分别存好。",
        description=(
            "Sort what this conversation produced into Project material, reusable methods and things "
            "to do; after the person agrees in the conversation, write each where it belongs and "
            "record the session."
        ),
        uses=("agent/list-session-targets", "agent/record-session"),
        sentence="请用 OC 的 agent/archive-session，把你（{target}）这次的会话归档到 OC。",
    ),
    Action(
        module="agent", name="inventory", title="盘点自己", target="agent",
        icon="clipboard", prominent=True,
        group="new", order=20,
        hint="发给这个 Agent：它查清自己会什么、连着什么、跑着哪些定时任务，给你看过后记到 OC。",
        description=(
            "Have this Agent record what it can do and what it is connected to as its "
            "self-description, and its scheduled jobs under automation/reports, after the person sees "
            "the changes."
        ),
        uses=("agent/read-self-description", "agent/write-self-description"),
        sentence="请用 OC 的 agent/inventory 盘点你（{target}）自己：会什么、连着什么、有哪些定时任务。",
    ),
    Action(
        module="agent", name="resume", title="接着上次干", target="agent",
        icon="play", prominent=True,
        group="use", order=10,
        hint="发给这个 Agent：它读上次会话的记录和产出，说清做到哪、还剩什么，你确认后接着做。只读。",
        description=(
            "Pick up from this Agent's last session record: what was done, what it produced, what is "
            "left; read only."
        ),
        uses=("agent/list-sessions",),
        sentence="请用 OC 的 agent/resume，接着你（{target}）上次的会话继续干。",
    ),
    Action(
        module="agent", name="organize-sessions", title="扫描 Session", target="agent",
        icon="search", prominent=True,
        group="organize", order=10,
        hint="填上项目和时间段再发给这个 Agent：它只列出这个范围里的 Session，不会归档任何内容。",
        description=(
            "Scan this Agent's past sessions within the Project and period the person names and list "
            "bounded candidate metadata in OC; archive nothing until the person chooses one."
        ),
        uses=("agent/list-session-targets", "agent/list-sessions", "agent/report-session-scan"),
        sentence="请用 OC 的 agent/organize-sessions 扫描 {target} 会话。项目：{project}，时间：{period}；只列清单。",
    ),
    Action(
        module="agent", name="prepare-scanned-session", title="准备归档", target="session",
        icon="archive", prominent=True, group="organize", order=5,
        requires=("session.discovered",),
        hint="让所属 Agent 读取这个扫描候选，为它单独生成归档方案；不会直接写入。",
        description=(
            "Prepare one scanned Session selected by the person as its own exact reviewed archive "
            "plan, then stop without applying it."
        ),
        uses=("agent/get-session", "agent/prepare-session-archive"),
        sentence="请用 OC 的 agent/prepare-scanned-session 为{target}准备归档，停下等我批准。",
    ),
    Action(
        module="agent", name="archive-selected-sessions", title="归档所选", target="agent",
        icon="archive", prominent=True, group="organize", order=15,
        requires=("agent.session-selected",),
        hint="为勾选的每个 Session 分别生成归档方案；不会直接写入，仍需逐项批准。",
        description=(
            "Prepare every scanned Session explicitly selected by the person as a separate exact "
            "reviewed archive plan; never combine or approve the plans."
        ),
        uses=("agent/get-session", "agent/prepare-session-archive"),
        sentence="请用 OC 的 agent/archive-selected-sessions，为你（{target}）下面这些扫描 Session 分别准备归档方案，完成后停下等我逐项批准：\n{selection}",
    ),
    # What the page does itself: no sentence, no Skill, no MCP node.
    Action(
        module="agent", name="connect", title="接入 Agent", kind="direct",
        icon="plug", prominent=True,
        command="agent.connect", group="new", order=10,
        hint="打开「接入新 Agent」，按步骤把你的 Agent 连到 OC。",
    ),
    Action(
        module="agent", name="overview", title="看全部 Agent",
        icon="briefcase", prominent=True, group="use", order=10,
        hint="让当前 Agent 只读检查全部 Agent 的连接、托管和自述，汇总需要留意的异常。",
        description=(
            "Read the connected Agent registry, hosting presence and self-descriptions, then give the "
            "person a concise fleet overview and identify incomplete or inconsistent records; change nothing."
        ),
        uses=("agent/read-self-description",),
        sentence="请用 OC 的 agent/overview，检查所有 Agent 的连接、托管和自述，只读汇总异常。",
    ),
    Action(
        module="agent", name="review-sessions", title="Session 待办",
        icon="clipboard", prominent=True, group="review", order=10,
        hint="让当前 Agent 只读汇总各 Agent 已报给 OC 的 Session 待办，不扫描或归档内容。",
        description=(
            "Read the session records already reported by every connected Agent, group the items that await "
            "scanning, preparation or approval, and give the person a bounded next-step list; change nothing."
        ),
        uses=("agent/list-sessions",),
        sentence="请用 OC 的 agent/review-sessions 看全部 Session 待办，只读。",
    ),
    # One OAuth-connected Agent, by its client: Account renames it or revokes
    # its access and refresh tokens (POST /v1/account/agents/{rename,disconnect}).
    Action(
        module="agent", name="rename", title="改名", target="agent", kind="direct",
        icon="pencil", requires=("agent.mcp",),
        command="agent.rename", group="organize", order=20,
        hint="给这个 Agent 起一个你认得出的名字。",
    ),
    Action(
        module="agent", name="disconnect", title="断开", target="agent", kind="direct",
        icon="unplug", requires=("agent.mcp",), danger=True,
        command="agent.disconnect", group="organize", order=30,
        hint="断开这个 Agent 与 OC 的连接，它之后不能再读写 OC。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
