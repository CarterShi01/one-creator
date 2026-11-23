"""What a person can ask an Agent to do about the Agents connected to OC."""
from ..actions import Action, skills

ACTIONS = (
    # Each sentence is said to the Agent it names: the actions act on that
    # Agent's own sessions and self-description, which are this module's Tools.
    # Project pages and Tasks belong to project and work, so the procedures open
    # those modules by name instead of binding their Tools here.
    Action(
        module="agent", name="archive-session", title="归档这次会话", target="agent",
        group="new", order=10,
        hint="把这句话发给这个 Agent，它会把这次对话的概括和产出交给 OC，你批准后才写入项目。",
        description=(
            "Submit this conversation's summary and distilled results as a session archive plan; "
            "the person approves it in OC before anything is written."
        ),
        uses=("agent/list-session-targets", "agent/list-sessions", "agent/submit-session"),
        sentence="请用 OC 的 agent/archive-session，把你（{target}）这次的会话归档到 OC。",
    ),
    Action(
        module="agent", name="inventory", title="盘点自己", target="agent",
        group="new", order=20,
        hint="把这句话发给这个 Agent，它会说明自己会什么、连着什么，写成它在 OC 里的自述。",
        description=(
            "Have this Agent write what it can do and what it is connected to as its self-description "
            "in OC, and record its schedules under automation/reports."
        ),
        uses=("agent/read-self-description", "agent/write-self-description"),
        sentence="请用 OC 的 agent/inventory 盘点你（{target}）自己：会什么、连着什么、有哪些定时任务。",
    ),
    Action(
        module="agent", name="resume", title="接着上次干", target="agent",
        group="use", order=10,
        hint="把这句话发给这个 Agent，它会读上次会话留下的记录和资料，说清做到哪，再接着做。",
        description="Pick up from this Agent's last session record: what was done, what it produced, what is left.",
        uses=("agent/list-sessions",),
        sentence="请用 OC 的 agent/resume，接着你（{target}）上次的会话继续干。",
    ),
    Action(
        module="agent", name="organize-sessions", title="整理会话", target="agent",
        group="organize", order=10,
        hint="填上项目和时间段再发给这个 Agent，它只整理这个范围里的旧会话，逐份等你批准。",
        description=(
            "Archive this Agent's past sessions within the project and time range the person names, "
            "one plan per session; never all history."
        ),
        uses=("agent/list-session-targets", "agent/list-sessions", "agent/submit-session"),
        sentence="请用 OC 的 agent/organize-sessions 整理你（{target}）的会话。项目：＿，时间：＿。",
    ),
    # What the page does itself: no sentence, no Skill, no MCP node.
    Action(
        module="agent", name="connect", title="接入 Agent", kind="direct",
        command="agent.connect", group="new", order=10,
        hint="打开「接入新 Agent」，按步骤把你的 Agent 连到 OC。",
    ),
    # One OAuth-connected Agent, by its client: Account renames it or revokes
    # its access and refresh tokens (POST /v1/account/agents/{rename,disconnect}).
    Action(
        module="agent", name="rename", title="改名", target="agent", kind="direct",
        command="agent.rename", group="organize", order=20,
        hint="给这个 Agent 起一个你认得出的名字。",
    ),
    Action(
        module="agent", name="disconnect", title="断开", target="agent", kind="direct",
        command="agent.disconnect", group="organize", order=30,
        hint="断开这个 Agent 与 OC 的连接，它之后不能再读写 OC。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
