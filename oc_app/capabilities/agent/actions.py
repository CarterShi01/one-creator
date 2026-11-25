"""What a person can ask an Agent to do about the Agents connected to OC."""
from ..actions import Action, skills

ACTIONS = (
    # Each sentence is said to the Agent it names: the actions act on that
    # Agent's own sessions and self-description, which are this module's Tools.
    # Project pages and Tasks belong to project and work, so the procedures open
    # those modules by name instead of binding their Tools here.
    Action(
        module="agent", name="archive-session", title="归档这次会话", target="agent",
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
        module="agent", name="organize-sessions", title="整理会话", target="agent",
        icon="layers", prominent=True,
        group="organize", order=10,
        hint="填上项目和时间段再发给这个 Agent：它只整理这个范围里的旧会话，每一份都等你在 OC 批准。",
        description=(
            "Submit this Agent's past sessions within the Project and period the person names, one "
            "archive plan per session for the person to approve in OC; never all history."
        ),
        uses=("agent/list-session-targets", "agent/list-sessions", "agent/submit-session"),
        sentence="请用 OC 的 agent/organize-sessions 整理你（{target}）的会话。项目：＿，时间：＿。",
    ),
    # What the page does itself: no sentence, no Skill, no MCP node.
    Action(
        module="agent", name="connect", title="接入 Agent", kind="direct",
        icon="plug", prominent=True,
        command="agent.connect", group="new", order=10,
        hint="打开「接入新 Agent」，按步骤把你的 Agent 连到 OC。",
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
