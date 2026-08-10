"""brain-mcp · cockpit_api — 原始工具(L2,docs/design/interaction-alignment.md §9)。

从手面**移出**的写/家务原语,保留旧名。绝大多数**只 cockpit(orchestrator)注册**
(server.py 条件注册 + 此处 call-time 兜底);它们是 founder 控制台的手动兜底:
happy-path 下 board 控制态由 bridge 原生改(complete/block,ADR 0010)、家务由 Hermes/cron 跑。

★ **三个例外**:`kanban_cancel` / `kanban_comment` 已进手面(非顺利路径 W1),
`kanban_unblock` 也进手面(ADR 0094 HITL resolved 后解阻)。
前两者判据是**创建/撤销对称**(你能创建的就该能作废,否则是把人锁在自己造的错误里);
第三者判据是 `/next` 与 cockpit 回答同一 pending HITL 后必须能恢复同一张卡。
这些工具体里**刻意没有**额外 persona 早退;边界由 server.py 的注册闸 +
`tools=` 交集守。别顺手把早退加回来 —— 那会让面开了而工具仍然拒。

注:底层 helper(K.complete/block/claim/comment/cancel、HK.sweep、M.write/ingest_adr)在 kanban_tools/
housekeeping/memory_tools 里**始终导出**,bridge/housekeeping/plan_tools 直调它们(不经 MCP)——本模块只是
把其中一部分包成 MCP 工具,移除 wrapper 不影响那些原生路径。
"""
import housekeeping as HK
import kanban_tools as K
import memory_tools as M
import mutation_contract as MUTATION
import persona as PERSONA
import principal_ctx as PC
import project_scope as P
from mcp.server.fastmcp import Context


def _override_trace(board, task_id, reason, outcome="canceled"):
    """覆写留痕(非顺利路径 W3):理由落**卡**,索引落 **Records**。

    ## 为什么要有

    健康的逃生口和坏掉的系统,区别就在于**偏离有没有被记录**。经典对照是 Airflow 的
    "Mark Success":你在对 DAG 撒谎说任务成功了,但 UI 永远显示这是**人工标记**的。
    覆写能力如果不留痕,结构就退化成装饰。

    ## 为什么理由不写进 Records 的 `evidence_refs`

    Records 是 **metadata-only 的回执索引**,`_EVIDENCE_SCHEMES` 是个闭集,只收 `scheme://` 形的
    **引用**,不收正文。理由是正文。所以分两处放,各归其位:

      · **理由 → 卡的 comment**(`kanban_comment`)—— 它就在人看得见的地方,
        这也正是 `kanban_comment` 与 `kanban_cancel` 同一批开放的原因;
      · **索引 → Records**(`type=run` / `outcome=canceled`,target 是那张卡的 `kanban://` ref)。

    ## 为什么留痕失败不回滚动作

    走到这里卡已经作废了(Hermes 侧已提交)。留痕写不进去就**如实报一句**,
    不能反过来让一次成功的作废看起来失败 —— 与 `workitem_service._write_receipt` 同一条纪律。
    """
    note = (reason or "").strip()
    trace = {}
    body = "【作废】理由:%s" % (note or "(未填 —— 三个月后没人知道这张卡为什么没做)")
    try:
        K.comment(task_id, body, board=board, author="override")
        trace["reason_on_card"] = True
    except Exception as error:  # noqa: BLE001
        trace["reason_on_card"] = False
        trace["reason_error"] = "%s: %s" % (type(error).__name__, str(error)[:120])
    try:
        import records_tools
        who = str(PC.current_or(None) or PERSONA.persona() or "unknown")
        records_tools.append(
            "override:%s:%s" % (board, task_id), "run", _utc_now(), who,
            ["kanban://%s/%s" % (board, task_id)], outcome,
            ["kanban://%s/%s" % (board, task_id)])
        trace["receipt"] = True
    except Exception as error:  # noqa: BLE001
        trace["receipt"] = False
        trace["receipt_error"] = "%s: %s" % (type(error).__name__, str(error)[:120])
    return trace


def _utc_now():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.DEMOTED)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    @expose("kanban_complete")
    async def kanban_complete(task_id: str, result: str, summary: str | None = None,
                              expected_run_id: int | None = None,
                              project: str | None = None, board: str | None = None,
                              ctx: Context | None = None) -> dict:
        """(座舱手动)Finish a card (->done) and record the result. Pass expected_run_id so a superseded
        run's completion is atomically rejected (ADR 0010)。Happy-path 由 bridge 原生做;此为创始人兜底。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_complete")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.complete, task_id, result, summary=summary,
                        expected_run_id=expected_run_id, board=sc["board"])

    @expose("kanban_block")
    async def kanban_block(task_id: str, reason: str, expected_run_id: int | None = None,
                           project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """(座舱手动)Block a card (->blocked) at a 人工评审 / 不可逆动作 / 不确定。Pass expected_run_id so a
        superseded run's block is atomically rejected (ADR 0010) —— 与 kanban_complete 同一把守卫。
        Happy-path 手用 work_signal(sig='blocked');此为创始人兜底。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_block")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.block, task_id, reason, expected_run_id=expected_run_id, board=sc["board"])

    @expose("kanban_claim")
    async def kanban_claim(task_id: str, project: str | None = None,
                           board: str | None = None, claimer: str = "claude-code",
                           ctx: Context | None = None) -> dict:
        """(座舱手动)Atomically take a READY card (ready->running)。返回 run_id。Happy-path 由 bridge
        代持认领(手经 work_next 拿已代持卡);此为创始人/调试兜底。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_claim")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.claim, task_id, board=sc["board"], claimer=claimer)

    @expose("kanban_comment")
    async def kanban_comment(task_id: str, body: str, project: str | None = None,
                             board: str | None = None, author: str = "claude-code",
                             ctx: Context | None = None) -> dict:
        """给一张卡追加进度 / 决策留痕(audit trail)。手内环的常规上报走 work_report;
        本工具是**覆写留痕**的最低成本载体 —— 零结构风险,只往卡上加一段文字。

        ★ 手面也有(非顺利路径 W1)。**刻意没有 `is_orchestrator` 早退** ——
        留痕如果只有座舱做得了,"偏离要被记录"这条纪律就只对不偏离的人生效了。
        边界由注册闸 + `tools=` 交集守,不由工具体守。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.comment, task_id, body, board=sc["board"], author=author)

    @expose("kanban_cancel")
    async def kanban_cancel(task_id: str, reason: str | None = None,
                            project: str | None = None,
                            board: str | None = None, ctx: Context | None = None) -> dict:
        """**作废**一张卡(-> archived)—— BOARD 侧 async-hand cancel 通道(ADR 0010)。
        关其 run,在飞的手迟到的 completion 被 run-id 守卫弹回;依赖重算。
        不杀远程进程(手自己 work_alive 轮询后停手)。

        ★ 手面也有(非顺利路径 W1),判据是**对称性**:手经 ADR 0089 能落卡,就该能作废
        自己落的卡 —— 否则是把人锁在自己刚犯的错里。**刻意没有 `is_orchestrator` 早退。**

        ⚠️ 语义是**作废,不是撤销/回滚**:`archived` 是退场态、不是删除,历史可查,
        但**没有取消归档的回路**。别在文案里写"撤销",用户会期待一个不存在的 undo。
        下游不会因此死锁 —— `kanban_db` 明写「archived 父卡不再阻塞子卡,与 done 同等」。

        `reason` 会 ① 作为一条 comment 落在**卡上**(人看得见的地方)② 在 Records 里留一条索引。
        **手请务必填** —— 三个月后只有它解释得了这张卡为什么没做。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        r = await io(K.cancel, task_id, board=sc["board"])
        if isinstance(r, dict) and r.get("error"):
            return r
        trace = await io(_override_trace, sc["board"], task_id, reason)
        return {**(r if isinstance(r, dict) else {"result": r}), "override_trace": trace}

    @expose("kanban_sweep")
    async def kanban_sweep(project: str | None = None, board: str | None = None,
                           ctx: Context | None = None) -> dict:
        """(座舱/家务)确定性 housekeeping(ADR 0009):reclaim 崩溃/超时 running + promote 依赖就绪 todo。
        **零编排零 spawn**。可由 Hermes 或 cron 在 idle 跑;普通完成链已自动 promote。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_sweep")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return {"project": sc["board"], "via": sc["via"], **(await io(HK.sweep, board=sc["board"]))}

    # ── 创始人放行面(补 ADR 0083 P3)──────────────────────────────────────────
    # 0083 §3 把这三件记为「Brain 侧当前确实没有对应工具」→ P3 不做。那是**功能缺口不是
    # 安全裁决**(引擎侧 `kb.unblock_task` 一直在),按 ADR 0071「功能限制 → 删掉」补上。
    # 与 claim/sweep/改依赖边的区别很清楚:那三件 0083 是**逐条判过不放行**的,这三件不是。
    @expose("kanban_unblock")
    async def kanban_unblock(task_id: str, reason: str | None = None,
                             expected_run_id: int | None = None,
                             project: str | None = None, board: str | None = None,
                             ctx: Context | None = None) -> dict:
        """(座舱/Bot)Release a blocked card so its DAG can move again。

        「等你 YES」队列(`egress.decision_queue`)里每一条都是 blocked 卡 —— 这就是那条队列
        对应的动作。放行后由 `recompute_ready` 按依赖决定进 ready 还是继续等父卡;
        返回的 `status` 说明它落在哪一格,**不假装按完就有手接**。
        收到 `stale: true` 禁止自动重试(ADR 0083 §4),刷新后由人重判。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.unblock, task_id, reason=reason,
                        expected_run_id=expected_run_id, board=sc["board"])

    @expose("kanban_reassign")
    async def kanban_reassign(task_id: str, assignee: str,
                              expected_run_id: int | None = None,
                              project: str | None = None, board: str | None = None,
                              ctx: Context | None = None) -> dict:
        """(座舱/Bot)Hand a card to a different role/hand。

        **running 卡会被拒**:在飞的手仍持着那个 run,改 assignee 只改标签不改所有权。
        要换人先 `kanban_cancel` 或等它停 —— 同 ADR 0083 不放行 claim 的理由。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_reassign")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.reassign, task_id, assignee,
                        expected_run_id=expected_run_id, board=sc["board"])

    @expose("kanban_priority")
    async def kanban_priority(task_id: str, priority: int,
                              expected_run_id: int | None = None,
                              project: str | None = None, board: str | None = None,
                              ctx: Context | None = None) -> dict:
        """(座舱/Bot)Re-rank a card:1=最高 … 5=最低,0=未定级。
        超出范围**直接拒绝而不夹紧** —— 静默改成 5 会让人以为设了最高优先级。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_priority")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.set_priority, task_id, priority,
                        expected_run_id=expected_run_id, board=sc["board"])

    # ── 看板面读工具(ADR 0083 P1)────────────────────────────────────────────
    # 与上面的写原语同模块,因为守的是同一把锁(座舱/Bot 才有);但它们**只读**。
    @expose("kanban_subgraph")
    async def kanban_subgraph(task_id: str, project: str | None = None,
                              board: str | None = None, limit: int = 500,
                              ctx: Context | None = None) -> dict:
        """(座舱/Bot)Read one Card execution subgraph: the root card plus every ancestor it depends on.
        Metadata only — no body/comments。前端按返回的 `depth` 分层渲染,不需要布局算法。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_subgraph")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.subgraph, task_id, board=sc["board"], limit=limit)

    @expose("kanban_card")
    async def kanban_card(task_id: str, project: str | None = None,
                          board: str | None = None, ctx: Context | None = None) -> dict:
        """(座舱/Bot)Read ONE card's detail **on demand**, including its body and comments.

        ★ 这是正文的**唯一**出口:快照恒 metadata-only(ADR 0062),卡正文只能按需取、瞬时用。
        构造式白名单 —— `context`(worker 上下文,是给手的不是给人的)、`created_by`(saga marker)、
        `skills`(内部路由)一律不出;不 pick 就不存在。
        """
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_card")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        raw = await io(K.get, task_id, board=sc["board"])
        if not isinstance(raw, dict) or raw.get("error"):
            return raw
        run_id = raw.get("current_run_id")
        return {
            "id": str(raw.get("id")),
            "title": raw.get("title") or "",
            "status": raw.get("status"),
            "assignee": raw.get("assignee"),
            "priority": raw.get("priority"),
            # 写动作要原样回传它做 run-id 守卫(ADR 0010);拿不到是 None,不是 0。
            "run_id": run_id if isinstance(run_id, int) and not isinstance(run_id, bool) else None,
            "body": raw.get("body"),
            "result": raw.get("result"),
            "parents": [{"id": str(p.get("id")), "result": p.get("result")}
                        for p in (raw.get("parents") or [])],
            "comments": [{"author": c.get("author"), "body": c.get("body")}
                         for c in (raw.get("comments") or [])],
            "attachments": [{"filename": a.get("filename"), "content_type": a.get("content_type"),
                             "size": a.get("size")} for a in (raw.get("attachments") or [])],
        }

    @expose("memory_write")
    async def memory_write(content: str, scope: str = "project", title: str | None = None,
                           project: str | None = None, board: str | None = None,
                           ctx: Context | None = None) -> dict:
        """(座舱)SAVE a note to personal memory。scope: project(默认,本项目命名空间)/ global(跨项目)。
        NEVER 写策展的 MEMORY.md/USER.md(上浮那步留人工)。手回流走 learn_deposit(经每周 reflect 把关)。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("memory_write")

        async def _write():
            if scope == "global":
                return await io(M.write, content, scope="global", title=title)
            sc = await P.resolve(ctx, project=project, board=board)
            if "error" in sc:
                return sc
            return await io(M.write, content, scope="project", slug=sc["board"], title=title)

        return await MUTATION.execute_async("memory_write", _write)

    @expose("memory_ingest_adr")
    async def memory_ingest_adr(markdown: str, project: str | None = None,
                                board: str | None = None, ctx: Context | None = None) -> dict:
        """(座舱)Ingest ONE ADR's markdown into THIS project's memory(附一段紧凑摘要,即使没 checkout
        repo 也能召回该决策 — ADR 0005 多源吸收)。读一个 docs/adr/*.md 内容传进来,每 ADR 调一次。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("memory_ingest_adr")

        async def _ingest():
            sc = await P.resolve(ctx, project=project, board=board)
            if "error" in sc:
                return sc
            return await io(M.ingest_adr, markdown, slug=sc["board"])

        return await MUTATION.execute_async("memory_ingest_adr", _ingest)
