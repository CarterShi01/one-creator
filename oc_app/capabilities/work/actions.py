"""What a person can ask an Agent to do with Work."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="work", name="plan", title="规划",
        icon="target", prominent=True,
        group="new", order=10,
        hint="让 Agent 把你想做的一件事拆成几个能单独验收的任务。你同意预览后才建。",
        description=(
            "Turn one thing the person wants done into a few independently verifiable Tasks they "
            "approve as a preview; then record the session."
        ),
        sentence="请用 OC 的 work/plan 帮我把一件事拆成任务。",
        uses=("work/planning/plan-work", "work/planning/validate-plan",
              "work/planning/commit-plan"),
    ),
    Action(
        module="work", name="take", title="去领任务",
        icon="hand", prominent=True,
        group="use", order=10,
        hint="把这句话发给一个 Agent，它到 OC 领一个能做的任务，先告诉你是什么，你同意后再动手。",
        description=(
            "Claim the next Task this Agent may run, tell the person what it is, then carry it out "
            "under the lease."
        ),
        sentence="请用 OC 的 work/take 去 OC 领一个任务来做。",
        uses=("work/ready-tasks", "work/get-task", "work/claim/register-agent",
              "work/prepare-task", "work/read-inputs", "work/task-context/list-context",
              "work/task-context/read-context",
              "work/claim/next-task", "work/claim/claim-task", "work/claim/report-progress",
              "work/claim/ask-human", "work/claim/submit-task", "work/claim/release-task"),
    ),
    Action(
        module="work", name="take-task", title="领这个任务", target="task",
        icon="hand", prominent=True, requires=("task.unfinished",),
        group="use", order=10,
        hint="让 Agent 领下这个任务。它先说打算怎么做，你同意后才开始，做完先给你看再提交。",
        description=(
            "Claim one named Task for this Agent and carry it out under the lease, after the person "
            "agrees to the approach."
        ),
        sentence="请用 OC 的 work/take-task 领任务「{target}」来做。",
        uses=("work/get-task", "work/task-lease", "work/claim/register-agent",
              "work/prepare-task", "work/read-inputs", "work/task-context/list-context",
              "work/task-context/read-context",
              "work/claim/claim-task", "work/claim/report-progress", "work/claim/ask-human",
              "work/claim/submit-task", "work/claim/release-task"),
    ),
    Action(
        module="work", name="split", title="拆成子任务", target="task",
        icon="split", prominent=True, requires=("task.unfinished",),
        group="new", order=10,
        hint="让 Agent 把这个任务拆成几个小任务，原任务等它们做完再继续。你同意后才建。",
        description=(
            "Split one Task into a few smaller, independently verifiable Tasks it then waits for, "
            "after the person approves."
        ),
        sentence="请用 OC 的 work/split 把任务「{target}」拆成几个子任务。",
        uses=("work/get-task", "work/list-comments", "work/task-graph", "work/task-lease",
              "work/planning/validate-plan", "work/planning/commit-plan", "work/add-comment"),
    ),
    Action(
        module="work", name="explain", title="讲讲结果", target="task",
        icon="message-square-text", prominent=True,
        group="use", order=20,
        hint="让 Agent 照这个任务的记录，用大白话讲清它做成了什么、凭什么算做成、还差什么。只读。",
        description=(
            "Explain one Task's outcome to the person in plain words, strictly from its record; read "
            "only."
        ),
        sentence="请用 OC 的 work/explain 给我讲讲任务「{target}」的结果。",
        uses=("work/get-task", "work/task-lease", "work/list-comments", "work/task-graph",
              "work/task-context/list-context", "work/task-context/read-context"),
    ),
    Action(
        module="work", name="tidy", title="整理",
        icon="layers", prominent=True,
        group="organize", order=10,
        hint="让 Agent 清理任务列表：做完没更新的、不再成立的、重复的。每一项先给你看再动。",
        description=(
            "Tidy the Task list: finished, stale and duplicate Tasks and dependencies that no longer "
            "hold, each change shown first."
        ),
        sentence="请用 OC 的 work/tidy 整理我的任务。",
        uses=("work/list-tasks", "work/task-graph", "work/get-task", "work/task-lease",
              "work/update-task", "work/move-task", "work/archive-task",
              "work/remove-dependency", "work/add-comment"),
    ),
    # What the page does itself: no sentence, no Skill, no MCP node.
    Action(
        module="work", name="save-results", title="留下成果", target="task",
        icon="archive", group="organize", order=5,
        hint="让 Agent 从已有结果中挑出值得保留的项目资料、通用方法和后续事项；各项确认后才落地。",
        description="Retain useful results from this Task through the existing Project, Team and Work owner procedures, with explicit per-item outcomes.",
        sentence="请用 OC 的 work/save-results 帮我把任务「{target}」值得保留的成果留下来。",
        uses=("work/get-task", "work/task-graph", "work/task-context/list-context",
              "work/task-context/read-context"),
    ),
    Action(
        module="work", name="prepare", title="准备开工", target="task", kind="direct",
        icon="target", command="work.prepare", group="new", order=15,
        requires=("task.unfinished",),
        hint="补齐这件工作的完成标准与执行约定，让下一个 Agent 有据可依。",
    ),
    Action(
        module="work", name="inputs", title="选择依据", target="task", kind="direct",
        icon="layers", command="work.inputs", group="use", order=25,
        requires=("task.unfinished",),
        hint="选择这次真正需要的资料和方法，固定读取版本；不复制整个项目背景。",
    ),
    Action(
        module="work", name="new-task", title="新建任务", kind="direct",
        icon="plus", prominent=True,
        command="work.new-task", group="new", order=20,
        hint="先记下一件事；开始交给 Agent 前再补充完成标准。",
    ),
    Action(
        module="work", name="add-note", title="补充说明", target="task", kind="direct",
        icon="message-square-text",
        command="work.add-note", group="new", order=20,
        hint="给这个任务补一句说明。它记在任务的进展里，做这个任务的 Agent 读任务时会看到。",
    ),
    Action(
        module="work", name="change-status", title="改状态", target="task", kind="direct",
        icon="circle-dot", prominent=True,
        command="work.change-status", group="organize", order=10,
        hint="把这个任务改成待办、进行中、卡住或完成。",
    ),
    Action(
        module="work", name="pause", title="暂停", target="task", kind="direct",
        icon="pause", requires=("task.unfinished", "task.controllable", "task.continuing"),
        command="work.pause", group="organize", order=20,
        hint="暂停整件事的后续领取，或暂停当前步骤的执行；Agent 在下次调用时收到指令。",
    ),
    Action(
        module="work", name="resume", title="继续", target="task", kind="direct",
        icon="play", requires=("task.unfinished", "task.controllable", "task.paused"),
        command="work.resume", group="organize", order=20,
        hint="恢复整件事的领取，或让当前步骤继续；不消除业务阻塞，也不重启已结束的会话。",
    ),
    Action(
        module="work", name="stop", title="停止", target="task", kind="direct",
        icon="square", requires=("task.unfinished", "task.controllable"), danger=True,
        command="work.stop", group="organize", order=30,
        hint="停止整件事的后续领取，或结束当前步骤的执行；不保证外部操作即时停止。",
    ),
    Action(
        # POST /v1/work/tasks/upgrade-profiles; the page offers it only while the
        # Task reports upgrade_required (a pinned member changed since planning).
        module="work", name="upgrade-profiles", title="换到当前版本", target="task", kind="direct",
        icon="circle-arrow-up", requires=("task.upgrade-required",),
        command="work.upgrade-profiles", group="organize", order=35,
        hint="这个任务的成员已有新版本，派发在等你确认：把它换到成员的当前版本。",
    ),
    Action(
        module="work", name="archive", title="归档", target="task", kind="direct",
        icon="archive", danger=True,
        command="work.archive", group="organize", order=40,
        hint="把这个任务收起来，不再出现在看板上。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
