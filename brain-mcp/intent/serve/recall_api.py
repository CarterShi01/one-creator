"""brain-mcp · recall_api — RECALL 横切只读(L2 意图层,docs/design/interaction-alignment.md §9)。

只读召回:记忆(recall_memory)/ 笔记本(recall_notebook)/ 看板(recall_board)。按总原则
**只读 recall 可直调**(无副作用,hook 也靠它注入)。薄包装 L3 适配层(memory_tools/notebook_tools/
kanban_tools),**不碰 hermes_cli**。hand + cockpit 两面都注册。

⚠️ recall_board 必须 **persona-aware**(守 ADR 0011 手失明):手上只回**本人卡**(view='mine',= 旧 my_work);
整板视图(view≠mine:list/boards/digest)非 orchestrator 即 denied —— 全板可见性不给打工手。
"""
import kanban_tools as K
import memory_tools as M
import notebook_tools as NB
import persona as PERSONA
import project as P
import team_tools as TEAM
from mcp.server.fastmcp import Context


def _project_live_boards(project_board):
    """该项目下**该被扫的板**:活 WorkItem 的板 + 项目板本身。

    算不出(WorkItem store 不可达)就退回只扫项目板 —— 少给活也好过报错,
    但**不能**静默扩大到全量 `known_boards()`:那会把别的项目的卡混进来。
    """
    boards = [project_board]
    try:
        from workitem_boards import live_boards
        live = live_boards(project_boards=[project_board])
    except Exception:  # noqa: BLE001
        live = None
    if not live:
        return boards
    return sorted(set(live) | {project_board})


def _mine_across_boards(roles, status, project_board, limit=50):
    """逐活板取"派给我的卡"后合并。

    每块板单独 `list_for_roles`,再按板名去重合并。`truncated` 如实上报 ——
    手看到的清单不完整却不吭声,等于让人以为自己没活了。
    """
    cards = []
    scanned = _project_live_boards(project_board)
    truncated = False
    for slug in scanned:
        got = K.list_for_roles(roles, status=status, board=slug, limit=limit)
        for card in got.get("cards") or []:
            if len(cards) >= limit:
                truncated = True
                break
            entry = dict(card)
            entry["board"] = slug          # 卡现在跨板,不带板名就定位不到它
            cards.append(entry)
        if truncated:
            break
    return {"board": project_board, "boards_scanned": scanned, "roles": sorted(set(roles or [])),
            "status": status, "count": len(cards), "cards": cards, "truncated": truncated}


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def recall_memory(query: str | None = None, scope: str = "auto", list: bool = False,
                            project: str | None = None, board: str | None = None,
                            ctx: Context | None = None) -> dict:
        """RECALL 个人记忆(只读):global(你是谁/偏好/跨项目约定)+ 本项目累积笔记。
        `query` 给 → 搜;`list=True` → 列有哪些(global 文件 + 各项目命名空间 + 当前项目);都不给 → 读全文。
        scope: auto(都看)/ global / project。project 显式传(主路径);不传则回落工作目录探测(roots,已废弃)。决策/动手前先调它。
        (写记忆不在手面:手回流走 learn_deposit;直写记忆是创始人座舱动作。)"""
        if list:
            sc = await P.resolve(ctx, project=project, board=board)
            return await io(M.list_, slug=sc.get("board"))
        slug = None
        if scope in ("auto", "project"):
            sc = await P.resolve(ctx, project=project, board=board)
            if "error" in sc and scope == "project":
                return sc
            slug = sc.get("board")
        if query:
            return await io(M.search, query, scope=scope, slug=slug)
        return await io(M.read, scope=scope, slug=slug)

    @mcp.tool()
    async def recall_notebook(query: str | None = None, path: str | None = None) -> dict:
        """RECALL OC 知识 notebook(plain-md 知识库,只读)。`query` 给 → 搜跨项目沉淀的知识/教训;
        `path` 给 → 读某一篇(从 query 命中的相对路径)。两者都不给 → 提示先 query。"""
        if path:
            return await io(NB.read, path)
        if query:
            return await io(NB.search, query)
        return {"error": "missing-arg", "hint": "传 query=… 搜,或 path=… 读某篇。"}

    @mcp.tool()
    async def recall_board(view: str = "mine", executor: str = "claude-code", status: str = "ready",
                           since_event_id: int = 0, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """RECALL 看板状态(只读,persona-aware,守 ADR 0011 失明)。
        - view='mine'(默认,**手/座舱都可**):列**派给你**的卡(assignee 角色 hand==executor)——人挑卡的
          只读查询;认领/执行走 work_next + bridge(ADR 0009/0010),不是自治拉取。
        - view='list'(**仅座舱**):整板按 status(ready/blocked/running/done/triage;空=全)列。
        - view='boards'(**仅座舱**):列所有看板(=项目)+ 当前。
        - view='digest'(**仅座舱**):每轮 board 刷新——当前态 + 自 since_event_id 的变化 + 可注入 text(ADR 0009 拉式)。
        整板视图(list/boards/digest)在手面被调 → denied(全板视野不给打工手)。"""
        if view != "mine" and not PERSONA.is_orchestrator():
            return PERSONA.denied("recall_board")
        # view=boards 是【全局】操作(列所有板,= 旧 kanban_boards)——不绑 project,故在 P.resolve 之前返回;
        # 否则裸客户端(无 roots、无 project 参数)会被 resolve 拦成 error,拿不到 boards(KB01 根因)。
        if view == "boards":
            return await io(K.boards)
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        if view == "mine":
            roles = TEAM.roles_for_executor(executor)
            # ★ 跨板合并(ADR 0087 修订)。板粒度从"一个项目一块"变成"一个 WorkItem 一块"
            #   之后,只查 `sc["board"]` 这一块的话,打工手**一张卡都拿不到** ——
            #   活都在各自的 `wi_*` 板上。这是本次改动里最严重的功能性断点,所以这里
            #   对该项目的**活板**逐块查后合并。
            #   项目板仍在集合里:存量 WorkItem 的卡、以及不属于任何活的临时卡都在那儿。
            return {"project": sc["board"], "executor": executor,
                    **(await io(_mine_across_boards, roles, status, sc["board"]))}
        if view == "digest":
            return {"project": sc["board"], "via": sc["via"],
                    **(await io(K.board_digest, board=sc["board"], since_event_id=since_event_id))}
        # view == 'list' (or any whole-board status filter)
        st = None if status in ("all", "list", "") else status
        return {"project": sc["board"], "via": sc["via"],
                **(await io(K.list_cards, status=st, board=sc["board"]))}
