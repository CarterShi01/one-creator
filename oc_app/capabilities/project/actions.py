"""What a person can ask an Agent to do to a Project and its resources."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="project", name="save", title="记下对话", target="project",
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
    Action(
        # A declaration sits on one place, so the sub-Project button on a
        # selected Project is its own action with the parent fixed.
        module="project", name="create-sub", title="新建子项目", target="project",
        group="new", order=15,
        hint="让 Agent 在这个项目下面新建一个子项目。它会先和你确认名称和目的。",
        description="Create a Project under one existing Project after the person confirms its name and purpose.",
        sentence="请用 OC 的 project/create-sub 在项目「{target}」下新建一个子项目。",
        uses=("project/get-project", "project/list-projects", "project/types/resolve",
              "project/create-project"),
    ),
    Action(
        module="project", name="use", title="带上开工", target="project",
        group="use", order=10,
        hint="让 Agent 开始干活前先读入这个项目的总览和关键资料，按项目已有的内容来做。",
        description="Read one Project's overview and key pages and keep them as working context; writes nothing.",
        sentence="请用 OC 的 project/use 读入项目「{target}」，带上它开始干活。",
        uses=("project/get-project", "project/list-projects", "project/resource/list",
              "project/resource/read", "project/resource/search"),
    ),
    Action(
        # Tasks belong to Work: the procedure hands over to work/planning by name.
        module="project", name="plan", title="拆成任务", target="project",
        group="use", order=20,
        hint="让 Agent 把这个项目要做的一件事拆成几个任务，挂在这个项目下。任务要你同意后才建。",
        description="Turn one thing to be done in one Project into a small set of Tasks of that Project, after approval.",
        sentence="请用 OC 的 project/plan 把项目「{target}」要做的事拆成任务。",
        uses=("project/get-project", "project/resource/list", "project/resource/read"),
    ),
    Action(
        module="project", name="organize-all", title="整理全部",
        group="organize", order=10,
        hint="让 Agent 把全部项目过一遍：目的不清、挂错位置、已经结束的，再由你挑出要细整理的。",
        description="Review all Projects as a tree, fix descriptions and parents, and tidy the ones the person picks.",
        sentence="请用 OC 的 project/organize-all 整理我的全部项目。",
        uses=("project/list-projects", "project/get-project", "project/update-project",
              "project/resource/list", "project/organize"),
    ),
    Action(
        # Work is another module: the procedure opens work/list-tasks by name.
        module="project", name="review-portfolio", title="组合审查",
        group="review", order=10,
        hint="让 Agent 看一遍全部项目，提出哪些该继续、暂停、拆分或合并。只提建议，不改项目。",
        description=(
            "Review the whole Project tree and suggest which Projects to continue, pause, split, merge "
            "or redescribe; read only, changes nothing."
        ),
        sentence="请用 OC 的 project/review-portfolio 帮我审查全部项目。",
        uses=("project/list-projects", "project/get-project"),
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
        hint="回收当前这一页或目录：它记进项目的历史，可以从历史恢复。",
    ),
    Action(
        # The page calls POST /v1/projects/pause; resume and archive sit beside it.
        module="project", name="pause", title="暂停", target="project", kind="direct",
        command="project.pause", group="organize", order=64,
        hint="暂停这个项目：它不再算作进行中，资料照常可读写，随时可以继续。",
    ),
    Action(
        module="project", name="resume", title="继续", target="project", kind="direct",
        command="project.resume", group="organize", order=66,
        hint="让暂停的项目回到进行中。",
    ),
    Action(
        module="project", name="archive", title="归档", target="project", kind="direct",
        command="project.archive", group="organize", order=70,
        hint="把这个项目归档：不能撤回，资料变为只读，它不再出现在进行中的项目里。",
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
