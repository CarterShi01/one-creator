"""brain-mcp · learn_api — LEARN 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

嘴在手上时把学习闭合回脑(可移植),不锁进 CC 本地。learn_deposit 薄包装 reflux(L3,ADR 0021)。
hand + cockpit 两面都注册(任何会话都该能回流)。
"""
import scope as SCOPE
import project as P
import reflux as REFLUX
import memory_tools as MEMORY
import resource_tools as RESOURCES
from mcp.server.fastmcp import Context


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def learn_deposit(content: str, role: str | None = None, title: str | None = None,
                            project: str | None = None, board: str | None = None,
                            destination: str | None = None, path: str | None = None,
                            domain: str | None = None,
                            ctx: Context | None = None) -> dict:
        """把一条高价值学习**回流回脑**(ADR 0021)。

        默认 destination=project-memory:写进 `hermes-home/projects/<slug>/memory.md`,并排进每周
        reflect 队列,保持旧 hook/Line-B 行为不变。

        可显式分流:
        - project-doc / project-note / project-resource → `projects/<slug>/{docs,notes,resources}/`
        - resource / common-resource → `hermes-home/resources/<domain>/`
        - global-note → `memories/global-notes.md`(不是 curated MEMORY.md/USER.md)

        正文只落在核心机 hermes-home,由 hermes-home 自己 git 备份;不在项目 repo 里造第二套 memory。
        `role` = 这条学习归属的职责/座位(= 你正在干的卡的 assignee,如 'dev')——每周 reflect 据此把可复用
        做法沉淀进**该职责自己的 skill**。非 project-memory 目的地不进 reflect 队列。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        # 学习回流是**写**:往一个项目的记忆里落东西。不判可见性的话,
        # 知道项目 slug 就能往别人的项目记忆里写 —— 而记忆是会被后续会话读进提示的,
        # 那是一条从"写"到"影响别人的 agent"的路。
        err = await SCOPE.check(io, sc["board"], "learn_deposit")
        if err:
            return err
        dest = (destination or "project-memory").strip().lower().replace("_", "-")
        slug = sc["board"]
        if dest in ("project-memory", "memory"):
            result = await io(REFLUX.deposit, content, slug=slug, role=role, title=title)
        elif dest in ("project-doc", "project-docs"):
            result = await io(RESOURCES.write_project, slug, content, kind="docs",
                              path=path, title=title, source="learn_deposit")
        elif dest in ("project-note", "project-notes"):
            result = await io(RESOURCES.write_project, slug, content, kind="notes",
                              path=path, title=title, source="learn_deposit")
        elif dest in ("project-resource", "project-resources"):
            result = await io(RESOURCES.write_project, slug, content, kind="resources",
                              path=path, title=title, source="learn_deposit")
        elif dest in ("resource", "common-resource"):
            result = await io(RESOURCES.write_common, content, domain=domain,
                              path=path, title=title, source=f"learn_deposit:{slug}")
        elif dest in ("global-note", "global-memory"):
            result = await io(MEMORY.write, content, scope="global", title=title)
        else:
            return {"error": f"unknown destination:{destination}"}
        return {"project": slug, "destination": dest, **result}
