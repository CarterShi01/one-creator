"""brain-mcp · learn_api — LEARN 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

嘴在手上时把学习闭合回脑(可移植),不锁进 CC 本地。learn_deposit 薄包装 reflux(L3,ADR 0021)。
hand + cockpit 两面都注册(任何会话都该能回流)。
"""
import scope as SCOPE
import project as P
import reflux as REFLUX
from mcp.server.fastmcp import Context


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def learn_deposit(content: str, role: str | None = None, title: str | None = None,
                            project: str | None = None, board: str | None = None,
                            ctx: Context | None = None) -> dict:
        """把一条「会改变未来跨任务决策」的高价值学习**回流回脑**(ADR 0021):写进**可移植**的项目记忆
        (`hermes-home/projects/<slug>/memory.md`,git 备份)并排进每周回放摘要。**会话末用它**——别让你这段
        交互学到的东西锁死在 CC 本地 `~/.claude`(=撞使命「不锁死」)。只上浮结论,细节留原处(联邦记忆)。
        `role` = 这条学习归属的职责/座位(= 你正在干的卡的 assignee,如 'dev')——每周 reflect 据此把可复用
        做法沉淀进**该职责自己的 skill**(skill 按职责私有,不互通)。不传则归 'general'(通用)。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        # 学习回流是**写**:往一个项目的记忆里落东西。不判可见性的话,
        # 知道项目 slug 就能往别人的项目记忆里写 —— 而记忆是会被后续会话读进提示的,
        # 那是一条从"写"到"影响别人的 agent"的路。
        err = await SCOPE.check(io, sc["board"], "learn_deposit")
        if err:
            return err
        return {"project": sc["board"],
                **(await io(REFLUX.deposit, content, slug=sc["board"], role=role, title=title))}
