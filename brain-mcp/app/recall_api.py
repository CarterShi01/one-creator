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
import project_scope as P
import scope as SCOPE
import team_tools as TEAM
import viewer as VIEWER
import workitem_dispatch as DISPATCH
from mcp.server.fastmcp import Context


def _project_live_boards(project_board):
    """该项目下**该被扫的板**:本项目活 WorkItem 的 `<project>/<unit>` 板。

    算不出(WorkItem store 不可达)就退回只扫项目板 —— 少给活也好过报错,
    但**不能**静默扩大到全量 `known_boards()`:那会把别的项目的卡混进来。

    ## 2026-08-11:换成 `pickup_boards`,顺带修掉一处既存越界(ADR 0112)

    改造前这里调 `live_boards(project_boards=[project_board])`。而 `live_boards`
    **根本不按项目过滤** —— `project_boards` 只是被塞进结果集合,函数体接着把
    **全部** status=active 的 WorkItem 的板无差别加进来。也就是说上面那句
    「不能把别的项目的卡混进来」,在改造前是**自己违反着自己**的。

    `pickup_boards` 是同一份数据上按项目收窄的那个(`want_project` 那一格),
    `owner=None` 时不再收窄第二层 —— 正好是这里要的语义,而且它是现成的。
    """
    try:
        from workitem_boards import pickup_boards
        scanned, _truncated, _dropped = pickup_boards(project_board)
    except Exception:  # noqa: BLE001
        return []
    return sorted(set(scanned))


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


def _not_visible(board):
    """看不见与不存在的同一个回答 —— 形状由 `kernel/boundary/scope.py` 单点定义。

    这里**只做转发**:闸只有一处实现(0091 用一条横切规则换掉 32 份清单,
    既然是一条就不能在这里再拼一份)。`selftest_scope_exhaustive` 有一条断言
    专门守着"没有第二处自己拼 board-not-found 的地方"。
    """
    return SCOPE.not_visible(board)


def _boards_for(viewer):
    """板清单按可见性过滤。

    `wi_*` 活板是**运行期**资源,一活一板 → 按归属过滤;
    项目板是**声明期**容器 → 未声明 `members` 即不分区,照出
    (判据全在 `workitem_dispatch.visible`,这里不重写一份)。

    `current` 也要跟着过:指向一块你看不见的板等于告诉你它存在。
    """
    raw = K.boards() or {}
    resolver = DISPATCH.OwnerResolver()
    def slug_of(board):
        """兼容板门面的两代返回形状。

        Hermes 时代 `boards()` 返回 `[{slug, current}, ...]`;Backlog authority
        返回 `["<project>/<unit>", ...]`。recall 是公开契约边界,这里把两者归一成
        `{slug, current}`，不能把后端的裸字符串直接漏出去，也不能再对字符串 `.get()`。
        """
        if isinstance(board, str):
            return board
        if isinstance(board, dict):
            return str(board.get("slug") or "")
        return ""

    kept = []
    current = raw.get("current")
    for board in raw.get("boards") or []:
        slug = slug_of(board)
        if slug and resolver.visible(slug, viewer):
            kept.append(dict(board) if isinstance(board, dict)
                        else {"slug": slug, "current": slug == current})
    if current and not resolver.visible(str(current), viewer):
        current = None
    return {"current": current, "boards": kept}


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
        整板视图(list/boards/digest)在手面被调 → denied(全板视野不给打工手)。

        ★ **归属行级过滤(ADR 0091)** —— 与上面那道 persona 闸是**纵深不是替代**:
          persona 管"这个**面**有没有整板视图",归属管"这些**行**是不是你的"。
          0091 之后 persona 那道会拆掉,而这一道就是接它班的那条唯一规则,
          所以先加、后拆(顺序反了会有一段两道都不在的真空期)。"""
        if view != "mine" and not PERSONA.is_orchestrator():
            return PERSONA.denied("recall_board")
        # 认不出身份 → 运行期资源一律不给。**不回落到进程级/创始人**(公网面的匿名请求会走到这)。
        who = VIEWER.resolve()
        if not who:
            return VIEWER.deny("recall_board")
        # view=boards 是【全局】操作(列所有板,= 旧 kanban_boards)——不绑 project,故在 P.resolve 之前返回;
        # 否则裸客户端(无 roots、无 project 参数)会被 resolve 拦成 error,拿不到 boards(KB01 根因)。
        if view == "boards":
            return await io(_boards_for, who)
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        # 单板视图(list/digest)在**板粒度**判可见性就够 —— 一块板只有一个归属。
        # 这么切还顺手堵住一个泄漏:`board_digest` 会把卡拼进一段可注入的 `text`,
        # 事后过滤卡列表拦不住那段文本;在进去之前就判,text 根本不会被生成。
        if view in ("list", "digest") and not await io(DISPATCH.can_see, sc["board"], who):
            return _not_visible(sc["board"])
        if view == "mine":
            roles = TEAM.roles_for_executor(executor)
            # ★ 跨板合并(ADR 0087 修订)。板粒度从"一个项目一块"变成"一个 WorkItem 一块"
            #   之后,只查 `sc["board"]` 这一块的话,打工手**一张卡都拿不到** ——
            #   活都在各自的 `wi_*` 板上。这是本次改动里最严重的功能性断点,所以这里
            #   对该项目的**活板**逐块查后合并。
            #   项目板仍在集合里:存量 WorkItem 的卡、以及不属于任何活的临时卡都在那儿。
            out = {"project": sc["board"], "executor": executor,
                   **(await io(_mine_across_boards, roles, status, sc["board"]))}
            # `mine` 跨多块板合并,所以要**逐卡**判(板粒度判不了)。
            # 复用派发闸那套 `split`:别人的卡两个列表都不进 —— 不出现即不存在。
            kept, orphan = await io(DISPATCH.resolve, out.get("cards") or [], who)
            out["cards"] = kept
            out["count"] = len(kept)
            if orphan:
                # 沿用 work_next 的体例:刺眼地说出来。静默丢弃会让人以为"没活了",
                # 而真相是"归属没回填"。
                out["unattributed"] = len(orphan)
                out["unattributed_note"] = (
                    f"{len(orphan)} 张卡判不出归属,故不出现在任何人的清单里。"
                    "多半是归属没回填:跑 `python brain-mcp/tenancy/backfill_owner.py --owner <id>`。")
            return out
        if view == "digest":
            return {"project": sc["board"], "via": sc["via"],
                    **(await io(K.board_digest, board=sc["board"], since_event_id=since_event_id))}
        # view == 'list' (or any whole-board status filter)
        st = None if status in ("all", "list", "") else status
        return {"project": sc["board"], "via": sc["via"],
                **(await io(K.list_cards, status=st, board=sc["board"]))}
