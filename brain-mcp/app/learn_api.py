"""brain-mcp · learn_api — LEARN 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

嘴在手上时把学习闭合回脑(可移植),不锁进 CC 本地。learn_deposit 薄包装 reflux(L3,ADR 0021)。
hand + cockpit 两面都注册(任何会话都该能回流)。
"""
from mcp.server.fastmcp import Context

import mutation_contract as MUTATION


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def learn_deposit(content: str, role: str | None = None, title: str | None = None,
                            project: str | None = None, board: str | None = None,
                            destination: str | None = None, path: str | None = None,
                            domain: str | None = None,
                            ctx: Context | None = None) -> dict:
        """把一条高价值学习**回流回脑**(ADR 0021)。

        默认 destination=project-memory:写进 `hermes-home/memory/<slug>/memory.md`,并排进每周
        reflect 队列,保持旧 hook/Line-B 行为不变。

        可显式分流:
        - project-doc / project-note / project-resource → `projects/<slug>/{docs,notes,resources}/`
        - resource / common-resource → `hermes-home/resources/<domain>/`
        - global-note → `memory/_global/global-notes.md`(不是 curated MEMORY.md/USER.md)

        正文只落在核心机 hermes-home,由 hermes-home 自己 git 备份;不在项目 repo 里造第二套 memory。
        `role` = 这条学习归属的职责/座位(= 你正在干的卡的 assignee,如 'dev')——每周 reflect 据此把可复用
        做法沉淀进**该职责自己的 skill**。非 project-memory 目的地不进 reflect 队列。"""
        import deposit_learning
        return await MUTATION.execute_async(
            "learn_deposit", deposit_learning.run, io, content, role=role, title=title,
            project=project, board=board, destination=destination, path=path, domain=domain,
            ctx=ctx)
