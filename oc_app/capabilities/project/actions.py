"""What a person can ask an Agent to do to a Project and its resources."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="project", name="save", title="存入", target="project",
        description="Save what is worth keeping from the current conversation into one Project.",
        sentence="请用 OC 的 project/save，把这次对话里值得留下的内容存进项目「{target}」。",
        uses=("project/get-project", "project/resource/list", "project/resource/read",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="organize", title="整理", target="project",
        description="Tidy one Project's resources: clear structure, current pages, an index a person can read.",
        sentence="请用 OC 的 project/organize 整理项目「{target}」的资料。",
        uses=("project/get-project", "project/resource/list", "project/resource/read",
              "project/resource/search", "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="merge", title="合并", target="project",
        description="Merge pages of one Project that repeat or contradict each other into one current page.",
        sentence="请用 OC 的 project/merge 合并项目「{target}」里重复的资料。",
        uses=("project/resource/list", "project/resource/read", "project/resource/search",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="distill", title="提炼", target="project",
        description="Abstract reusable lessons and methods from one Project's resources and finished work.",
        sentence="请用 OC 的 project/distill，从项目「{target}」里提炼可以复用的经验。",
        uses=("project/resource/list", "project/resource/read", "project/resource/search",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="create", title="新建项目",
        description="Create a Project after the person confirms its name, purpose and place in the tree.",
        sentence="请用 OC 的 project/create 帮我新建一个项目。",
        uses=("project/list-projects", "project/types/resolve", "project/create-project"),
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
