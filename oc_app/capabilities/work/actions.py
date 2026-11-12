"""What a person can ask an Agent to do with Work."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="work", name="plan", title="规划",
        description="Turn one thing the person wants done into a small set of Tasks they approve.",
        sentence="请用 OC 的 work/plan 帮我把一件事拆成任务。",
        uses=("work/planning/plan-work",),
    ),
    Action(
        module="work", name="next", title="等我处理的",
        description="Tell the person which Tasks are waiting for them right now, and why.",
        sentence="请用 OC 的 work/next 告诉我现在有哪些事在等我处理。",
        uses=("work/list-tasks", "work/ready-tasks", "work/task-lease", "work/list-comments"),
    ),
    Action(
        module="work", name="explain", title="讲讲结果", target="task",
        description="Explain one Task's outcome to the person in plain words, from its record.",
        sentence="请用 OC 的 work/explain 给我讲讲任务「{target}」的结果。",
        uses=("work/get-task", "work/task-lease", "work/list-comments", "work/task-graph"),
    ),
    Action(
        module="work", name="tidy", title="整理",
        description="Tidy the Task list: finished, stale and duplicate Tasks, and dependencies that no longer hold.",
        sentence="请用 OC 的 work/tidy 整理我的任务。",
        uses=("work/list-tasks", "work/task-graph", "work/get-task", "work/update-task",
              "work/move-task", "work/archive-task", "work/remove-dependency", "work/add-comment"),
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
