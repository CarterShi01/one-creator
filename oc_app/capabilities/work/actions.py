"""What a person can ask an Agent to do with Work."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="work", name="plan", title="规划",
        group="new", order=10,
        hint="让 Agent 把你想做的一件事拆成几个任务。任务要你同意后才建。",
        description="Turn one thing the person wants done into a small set of Tasks they approve.",
        sentence="请用 OC 的 work/plan 帮我把一件事拆成任务。",
        uses=("work/planning/plan-work",),
    ),
    Action(
        module="work", name="explain", title="讲讲结果", target="task",
        group="use", order=10,
        hint="让 Agent 根据这个任务的记录，用普通话讲清楚它做成了什么、还差什么。",
        description="Explain one Task's outcome to the person in plain words, from its record.",
        sentence="请用 OC 的 work/explain 给我讲讲任务「{target}」的结果。",
        uses=("work/get-task", "work/task-lease", "work/list-comments", "work/task-graph"),
    ),
    Action(
        module="work", name="tidy", title="整理",
        group="organize", order=10,
        hint="让 Agent 清理任务列表：已完成的、过时的、重复的任务，以及不再成立的依赖。",
        description="Tidy the Task list: finished, stale and duplicate Tasks, and dependencies that no longer hold.",
        sentence="请用 OC 的 work/tidy 整理我的任务。",
        uses=("work/list-tasks", "work/task-graph", "work/get-task", "work/update-task",
              "work/move-task", "work/archive-task", "work/remove-dependency", "work/add-comment"),
    ),
    # What the page does itself: no sentence, no Skill, no MCP node.
    Action(
        module="work", name="new-task", title="新建任务", kind="direct",
        command="work.new-task", group="new", order=20,
        hint="自己填写标题、目标和完成标准，新建一个任务。",
    ),
    Action(
        module="work", name="add-note", title="补充说明", target="task", kind="direct",
        command="work.add-note", group="new", order=10,
        hint="给这个任务补一句说明。它记在任务的进展里，做这个任务的 Agent 读任务时会看到。",
    ),
    Action(
        module="work", name="change-status", title="改状态", target="task", kind="direct",
        command="work.change-status", group="organize", order=10,
        hint="把这个任务改成待办、进行中、阻塞或完成。",
    ),
    Action(
        module="work", name="pause", title="暂停", target="task", kind="direct",
        command="work.pause", group="organize", order=20,
        hint="让正在做这个任务的 Agent 先停下，之后可以继续。",
    ),
    Action(
        module="work", name="stop", title="停止", target="task", kind="direct",
        command="work.stop", group="organize", order=30,
        hint="结束 Agent 对这个任务的这次执行，任务转为阻塞。",
    ),
    Action(
        module="work", name="archive", title="归档", target="task", kind="direct",
        command="work.archive", group="organize", order=40,
        hint="把这个任务收起来，不再出现在看板上。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
