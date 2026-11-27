"""What a person can ask an Agent to do to a Project and its resources."""
from ..actions import Action, skills

ACTIONS = (
    Action(
        module="project", name="save", title="记下对话", target="project",
        icon="message-square-plus", prominent=True,
        group="new", order=10,
        hint="把这次对话里值得留的内容存进这个项目。Agent 先把要写的全文列给你，同意后才写。",
        description=(
            "Save what is worth keeping from the current conversation into one Project, after the "
            "person sees the full text; then record the session."
        ),
        sentence="请用 OC 的 project/save，把这次对话里值得留下的内容存进项目「{target}」。",
        uses=("project/get-project", "project/list-projects", "project/resource/list",
              "project/resource/search", "project/resource/read",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="organize", title="整理", target="project",
        icon="layers", prominent=True,
        group="organize", order=10,
        hint="让 Agent 理顺这个项目的资料：标出过时的、列出重复的、补一页总览。改动先给你看。",
        description=(
            "Tidy one Project's resources: mark stale pages, list duplicates, add an overview page; "
            "moves and recycling stay with the person."
        ),
        sentence="请用 OC 的 project/organize 整理项目「{target}」的资料。",
        uses=("project/get-project", "project/resource/list", "project/resource/read",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="merge", title="合并", target="project",
        icon="merge",
        group="organize", order=20,
        hint="让 Agent 把讲同一件事的几页并成一页。互相矛盾的地方它会停下来问你。",
        description=(
            "Merge pages of one Project that say the same thing into one current page; contradictions "
            "go to the person."
        ),
        sentence="请用 OC 的 project/merge 合并项目「{target}」里重复的资料。",
        uses=("project/resource/list", "project/resource/read", "project/resource/search",
              "project/resource/write", "project/resource/append"),
    ),
    Action(
        module="project", name="distill", title="提炼", target="project",
        icon="funnel",
        group="organize", order=30,
        hint="让 Agent 从这个项目的资料和做完的任务里挑出下次还能照着做的经验，由你选哪些留下。",
        description=(
            "Draw reusable lessons, each with its source, from one Project's resources and finished "
            "Tasks; the person picks which to keep."
        ),
        sentence="请用 OC 的 project/distill，从项目「{target}」里提炼可以复用的经验。",
        uses=("project/resource/list", "project/resource/read", "project/resource/write",
              "project/resource/append"),
    ),
    Action(
        module="project", name="create", title="新建项目",
        icon="folder-plus", prominent=True,
        group="new", order=10,
        hint="让 Agent 帮你新建一个项目。它带着建议问清目的、名称和放在哪，你点头后才建。",
        description=(
            "Create a Project after the person confirms its purpose, name and place in the tree."
        ),
        sentence="请用 OC 的 project/create 帮我新建一个项目。",
        uses=("project/list-projects", "project/types/resolve", "project/create-project"),
    ),
    Action(
        # A declaration sits on one place, so the sub-Project button on a
        # selected Project is its own action with the parent fixed.
        module="project", name="create-sub", title="新建子项目", target="project",
        icon="folder-plus",
        group="new", order=15,
        hint="让 Agent 在这个项目下面建一个子项目。它带着建议问清目的和名称，你点头后才建。",
        description=(
            "Create a Project under one named Project after the person confirms its purpose and name."
        ),
        sentence="请用 OC 的 project/create-sub 在项目「{target}」下新建一个子项目。",
        uses=("project/get-project", "project/list-projects", "project/types/resolve",
              "project/create-project"),
    ),
    Action(
        module="project", name="use", title="带上开工", target="project",
        icon="briefcase", prominent=True,
        group="use", order=10,
        hint="让 Agent 开工前先读这个项目的总览、决定和没做完的任务，再告诉你它读到了什么。只读。",
        description=(
            "Read one Project's overview, decisions and open Tasks and keep them as working context; "
            "read only."
        ),
        sentence="请用 OC 的 project/use 读入项目「{target}」，带上它开始干活。",
        uses=("project/get-project", "project/list-projects", "project/resource/list",
              "project/resource/read", "project/resource/search"),
    ),
    Action(
        # Tasks belong to Work: the procedure hands over to work/planning by name.
        module="project", name="plan", title="拆成任务", target="project",
        icon="list-tree", prominent=True,
        group="use", order=20,
        hint="让 Agent 把这个项目要做的一件事拆成几个任务，挂在这个项目下。你同意预览后才建。",
        description=(
            "Settle which one thing of one Project to plan, then hand over to work/plan so its Tasks "
            "belong to that Project."
        ),
        sentence="请用 OC 的 project/plan 把项目「{target}」要做的事拆成任务。",
        uses=("project/get-project", "project/resource/list", "project/resource/read"),
    ),
    Action(
        module="project", name="organize-all", title="整理全部",
        icon="layers", prominent=True,
        group="organize", order=10,
        hint="让 Agent 把全部项目过一遍，指出描述不清、位置不对、像是结束了的，再由你挑要细整理的。",
        description=(
            "Review all Projects as a tree, fix descriptions and parents the person agrees to, and "
            "tidy the Projects they pick."
        ),
        sentence="请用 OC 的 project/organize-all 整理我的全部项目。",
        uses=("project/list-projects", "project/get-project", "project/update-project",
              "project/resource/list", "project/organize"),
    ),
    Action(
        # Work is another module: the procedure opens work/list-tasks by name.
        module="project", name="review-portfolio", title="组合审查",
        icon="search", prominent=True,
        group="review", order=10,
        hint="让 Agent 看一遍全部项目，建议哪些该继续、暂停、拆分或合并。只提建议，不改项目。",
        description=(
            "Review the whole Project tree and suggest which Projects to continue, pause, split, "
            "merge or redescribe; read only."
        ),
        sentence="请用 OC 的 project/review-portfolio 帮我审查全部项目。",
        uses=("project/list-projects", "project/get-project"),
    ),
    # What the page does itself: no sentence, no Skill, no MCP node. The client
    # carries out ``command``; a command it does not know is not shown.
    Action(
        module="project", name="new-page", title="新建一页", target="project", kind="direct",
        icon="file-plus",
        command="project.new-page", group="new", order=20,
        hint="在这个项目的资料里新建一页，直接写正文。",
    ),
    Action(
        module="project", name="upload", title="上传", target="project", kind="direct",
        icon="upload",
        command="project.upload", group="new", order=30,
        hint="把电脑上的文件上传到这个项目的资料里。",
    ),
    Action(
        module="project", name="share-draft", title="生成分享草稿", target="project", kind="direct",
        icon="send", command="project.share-draft", group="use", order=35,
        hint="在本实例固定项目附件快照，到发件箱核对；不上传、不发送。",
    ),
    Action(
        module="project", name="edit", title="编辑", target="project", kind="direct",
        icon="pencil", requires=("project.page-selected",),
        command="project.edit", group="organize", order=40,
        hint="就地修改当前打开的这一页。",
    ),
    Action(
        module="project", name="move", title="移动", target="project", kind="direct",
        icon="folder-input", requires=("project.page-selected",),
        command="project.move", group="organize", order=50,
        hint="把当前这一页或目录移到项目里的另一个位置。",
    ),
    Action(
        module="project", name="trash", title="回收", target="project", kind="direct",
        icon="trash-2", requires=("project.item-selected",), danger=True,
        command="project.trash", group="organize", order=60,
        hint="回收当前这一页或目录：它记进项目的历史，可以从历史恢复。",
    ),
    Action(
        # The page calls POST /v1/projects/pause; resume and archive sit beside it.
        module="project", name="pause", title="暂停", target="project", kind="direct",
        icon="pause", requires=("project.active",),
        command="project.pause", group="organize", order=64,
        hint="暂停这个项目：它不再算作进行中，资料照常可读写，随时可以继续。",
    ),
    Action(
        module="project", name="resume", title="继续", target="project", kind="direct",
        icon="play", requires=("project.paused",),
        command="project.resume", group="organize", order=66,
        hint="让暂停的项目回到进行中。",
    ),
    Action(
        module="project", name="archive", title="归档", target="project", kind="direct",
        icon="archive", requires=("project.open",), danger=True,
        command="project.archive", group="organize", order=70,
        hint="把这个项目归档：不能撤回，资料变为只读，它不再出现在进行中的项目里。",
    ),
    Action(
        module="project", name="history", title="历史", target="project", kind="direct",
        icon="history",
        command="project.history", group="review", order=10,
        hint="查看这个项目资料的每一次改动，需要时恢复到早先的版本。",
    ),
)


def action_skills():
    return skills(ACTIONS, __file__)


__all__ = ["ACTIONS", "action_skills"]
