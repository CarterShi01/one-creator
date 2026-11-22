"""What a person can ask an Agent to do to a Project and its resources."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="project", name="save", title="存入", target="project",
        group="new", order=10,
        hint="让你的 Agent 把这次对话里值得留下的内容存进这个项目。写入前它会先列给你看。",
        description="Save what is worth keeping from the current conversation into one Project.",
        sentence="请用 OC 的 project/save，把这次对话里值得留下的内容存进项目「{target}」。",
        uses=("project/get-project", "project/resource/list", "project/resource/read",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="organize", title="整理", target="project",
        group="organize", order=10,
        hint="让 Agent 理顺这个项目的资料：结构清楚、内容是最新的，并有一页人能读懂的索引。",
        description="Tidy one Project's resources: clear structure, current pages, an index a person can read.",
        sentence="请用 OC 的 project/organize 整理项目「{target}」的资料。",
        uses=("project/get-project", "project/resource/list", "project/resource/read",
              "project/resource/search", "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="merge", title="合并", target="project",
        group="organize", order=20,
        hint="让 Agent 把这个项目里重复或互相矛盾的几页合成一页最新的。",
        description="Merge pages of one Project that repeat or contradict each other into one current page.",
        sentence="请用 OC 的 project/merge 合并项目「{target}」里重复的资料。",
        uses=("project/resource/list", "project/resource/read", "project/resource/search",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="distill", title="提炼", target="project",
        group="organize", order=30,
        hint="让 Agent 从这个项目的资料和做完的工作里总结出可以复用的经验和方法。",
        description="Abstract reusable lessons and methods from one Project's resources and finished work.",
        sentence="请用 OC 的 project/distill，从项目「{target}」里提炼可以复用的经验。",
        uses=("project/resource/list", "project/resource/read", "project/resource/search",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="create", title="新建项目",
        group="new", order=10,
        hint="让 Agent 帮你新建一个项目。它会先和你确认名称、目的和放在哪个上级项目下。",
        description="Create a Project after the person confirms its name, purpose and place in the tree.",
        sentence="请用 OC 的 project/create 帮我新建一个项目。",
        uses=("project/list-projects", "project/types/resolve", "project/create-project"),
    ),
    # What the page does itself: no sentence, no Skill, no MCP node. The client
    # carries out ``command``; a command it does not know is not shown.
    Action(
        module="project", name="new-page", title="新建一页", target="project", kind="direct",
        command="project.new-page", group="new", order=20,
        hint="在这个项目的资料里新建一页，直接写正文。",
    ),
    Action(
        module="project", name="upload", title="上传", target="project", kind="direct",
        command="project.upload", group="new", order=30,
        hint="把电脑上的文件上传到这个项目的资料里。",
    ),
    Action(
        module="project", name="edit", title="编辑", target="project", kind="direct",
        command="project.edit", group="organize", order=40,
        hint="就地修改当前打开的这一页。",
    ),
    Action(
        module="project", name="move", title="移动", target="project", kind="direct",
        command="project.move", group="organize", order=50,
        hint="把当前这一页或目录移到项目里的另一个位置。",
    ),
    Action(
        module="project", name="trash", title="回收", target="project", kind="direct",
        command="project.trash", group="organize", order=60,
        hint="把当前这一页或目录移进回收站，随后可以恢复。",
    ),
    Action(
        # The page-callable archive arrives in S3; until then the client has no handler.
        module="project", name="archive", title="归档", target="project", kind="direct",
        command="project.archive", group="organize", order=70,
        hint="把这个项目归档：它不再出现在进行中的项目里，资料保持不变。",
    ),
    Action(
        module="project", name="history", title="历史", target="project", kind="direct",
        command="project.history", group="review", order=10,
        hint="查看这个项目资料的每一次改动，需要时恢复到早先的版本。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
