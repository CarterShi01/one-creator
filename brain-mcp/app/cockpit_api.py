"""brain-mcp · cockpit_api — 原始工具(L2,docs/design/5-surfaces/cockpit.md §9)。

从手面**移出**的写/家务原语,保留旧名。绝大多数**只 cockpit(orchestrator)注册**
(server.py 条件注册 + 此处 call-time 兜底);它们是 founder 控制台的手动兜底。
happy-path 下 Hand 经 `work_signal` 由 Brain Execution 更新 Backlog/lease；家务也只能
经声明过的 Brain 意图执行，不存在 Hermes Kanban/bridge 回退路径。

★ **两个例外**:`kanban_cancel` 已进手面(非顺利路径 W1),`kanban_unblock` 也进手面
(ADR 0094 HITL resolved 后解阻)。前者判据是**创建/作废对称**(你能创建的就该能
作废,否则是把人锁在自己造的错误里);后者判据是 `/next` 与 cockpit 回答同一
pending HITL 后必须能恢复同一张卡。
这些工具体里**刻意没有**额外 persona 早退;边界由 server.py 的注册闸 +
`tools=` 交集守。别顺手把早退加回来 —— 那会让面开了而工具仍然拒。

注:底层 helper(K.complete/block/cancel)在 kanban_tools 里**始终导出**,
plan_tools 直调它们(不经 MCP)——本模块只是把其中一部分包成 MCP 工具,
移除 wrapper 不影响那些原生路径。Memory 的两件 Cockpit 写工具则经
oc_app_bridge 进入新领域用例，仍由本模块持有审批与项目解析协议。
"""
import hashlib

import kanban_tools as K
import card_mailbox as MAILBOX
import mutation_contract as MUTATION
import oc_app_bridge
import persona as PERSONA
import principal_ctx as PC
import project_scope as P
from mcp_compat import Context


def _override_trace(board, task_id, reason, outcome="canceled"):
    """覆写留痕(非顺利路径 W3):理由落**卡**,索引落 **Records**。

    ## 为什么要有

    健康的逃生口和坏掉的系统,区别就在于**偏离有没有被记录**。经典对照是 Airflow 的
    "Mark Success":你在对 DAG 撒谎说任务成功了,但 UI 永远显示这是**人工标记**的。
    覆写能力如果不留痕,结构就退化成装饰。

    ## 为什么理由不写进 Records 的 `evidence_refs`

    Records 是 **metadata-only 的回执索引**,`_EVIDENCE_SCHEMES` 是个闭集,只收 `scheme://` 形的
    **引用**,不收正文。理由是正文。所以分两处放,各归其位:

      · **理由 → 卡的 `FINDING`** —— 它是四条边中明确给人看的 append-only 边;
      · **索引 → Records**(`type=run` / `outcome=canceled`,target 是那张卡的 `kanban://` ref)。

    ## 为什么留痕失败不回滚动作

    走到这里 Backlog 卡已经作废。留痕写不进去就**如实报一句**,
    不能反过来让一次成功的作废看起来失败 —— 与 `workitem_service._write_receipt` 同一条纪律。
    """
    note = (reason or "").strip()
    trace = {}
    body = note or "(未填 —— 三个月后没人知道这张卡为什么没做)"
    try:
        project, unit = board.split("/", 1)
        finding = MAILBOX.append_override_finding(project, unit, task_id,
                                                   PC.current_or(None) or "override", body)
        trace["reason_on_card"] = bool(finding.get("ok"))
        if not finding.get("ok"):
            trace["reason_error"] = finding.get("error") or "写 FINDING 失败"
    except Exception as error:  # noqa: BLE001
        trace["reason_on_card"] = False
        trace["reason_error"] = "%s: %s" % (type(error).__name__, str(error)[:120])
    try:
        import records_tools
        who = str(PC.current_or(None) or PERSONA.persona() or "unknown")
        # board 是 `<project>/<unit>`，斜杠不在 Records receipt_id 闭集里。用内容哈希
        # 既保住重试稳定性，也避免把存储路径语法硬塞进另一个域的主键。
        receipt_id = "override-" + hashlib.sha256(
            (str(board) + "\0" + str(task_id)).encode("utf-8")).hexdigest()[:32]
        records_tools.append(
            receipt_id, "run", _utc_now(), who,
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
                              expected_run_id: str | None = None,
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
    async def kanban_block(task_id: str, reason: str, expected_run_id: str | None = None,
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

    # 删于 2026-08-11:`kanban_claim`(ADR 0112)。`kanban_tools.claim` 随 Hermes kanban 一起退。
    #
    # ⚠️ 它在删除前是**跨后端串写**的:默认后端已经是 backlog,而 `claim` 没有 Backlog 实现,
    #    `import *` 覆盖不到它 —— 于是这个工具按下去会把 ready→running 写进 **Hermes 的
    #    kanban.db**,而板上的卡在 Backlog 里。不报错,只是写去了没人读的地方。
    #
    # 新执行面里没有这个动作可做:「在飞」是**租约**的事,卡状态不变(ADR 0110 §⑨),
    # 领卡走 `work_lease.pull_next`(`/work` 面),不存在一个原子的 ready→running 跃迁。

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

        `reason` 会 ① 作为一条 FINDING 落在**卡上**(人看得见的地方)② 在 Records 里留一条索引。
        **手请务必填** —— 三个月后只有它解释得了这张卡为什么没做。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        r = await io(K.cancel, task_id, board=sc["board"])
        if isinstance(r, dict) and r.get("error"):
            return r
        trace = await io(_override_trace, sc["board"], task_id, reason)
        return {**(r if isinstance(r, dict) else {"result": r}), "override_trace": trace}

    # 删于 2026-08-11:`kanban_sweep`(ADR 0112)。它是 `housekeeping.sweep` 的座舱口,
    # 而那趟 sweep 的两件事在新执行面上都没有了对应动作:reclaim 由租约 TTL 在事务内
    # 自动淘汰,promote 则**根本不存在** —— `ready` 是 DAG 现算的派生量,不是存出来的状态。
    # 留一个按下去什么都不做的按钮比没有按钮更坏。

    # ── 创始人放行面(补 ADR 0083 P3)──────────────────────────────────────────
    # 0083 §3 把这三件记为「Brain 侧当前确实没有对应工具」→ P3 不做。那是**功能缺口不是
    # 安全裁决**(引擎侧 `kb.unblock_task` 一直在),按 ADR 0071「功能限制 → 删掉」补上。
    # 与 claim/sweep/改依赖边的区别很清楚:那三件 0083 是**逐条判过不放行**的,这三件不是。
    @expose("kanban_unblock")
    async def kanban_unblock(task_id: str, reason: str | None = None,
                             expected_run_id: str | None = None,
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
                              expected_run_id: str | None = None,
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

    # 删于 2026-08-11:`kanban_priority`(ADR 0112)。卡级 priority 整个退役 ——
    # 判据见 `persona.py::BOARD_WRITES` 上方那四条。一句话:写了没人读,
    # 而真正在排序的那根轴在上一层(`workItemPriority(labels)`,座舱按它排)。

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
        # ★ run_id 的源换了(ADR 0112),语义没换:它仍然是「写动作要原样回传的守卫句柄」。
        #
        # 改造前这里从 `raw` 上读 Hermes 的 `current_run_id` 列 —— 而卡这一层
        # 在新后端里**没有也不该有** run 字段(运行期事实写进 markdown 会与 `oc.db` 打架)。
        # 于是它恒取到 None,`kanban_complete/block` 拿不到句柄 ⇒ **run-id 守卫恒空转**,
        # 而守卫空转是静默的:迟到的完成会被照常写进去。
        #
        # 新的权威是**租约**(`work_lease`),`card_observation` 就是读它的那一口。
        # ⚠️ 不再做 `isinstance(int)` 收窄:`work_lease.verify` 是按 `str()` 比的,
        #    run_id 对它是不透明句柄;按 int 过滤会把合法的字符串 run 打成 None。
        obs = await io(K.card_observation, task_id, board=sc["board"])
        run_id = ((obs.get("card") or {}).get("run_id")
                  if isinstance(obs, dict) and not obs.get("error") else None)
        return {
            "id": str(raw.get("id")),
            "title": raw.get("title") or "",
            "status": raw.get("status"),
            "assignee": raw.get("assignee"),
            "run_id": run_id,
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
                           approval_ref: str | None = None,
                           approval_choice: str | None = None,
                           approval_source: str | None = None,
                           approval_binding: str | None = None,
                           ctx: Context | None = None) -> dict:
        """(座舱)SAVE a note to personal memory。scope: project(默认,本项目命名空间)/ global(跨项目)。
        NEVER 写策展的 MEMORY.md/USER.md(上浮那步留人工)。手回流走 learn_deposit(经每周 reflect 把关)。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("memory_write")

        # Match JSON/MCP omission semantics exactly: a Panel `undefined` key is
        # absent on the wire, while Python receives its default `None`.  Binding
        # the latter would reject a confirmation for the former despite an
        # identical user-visible command.
        command = {key: value for key, value in {
            "content": content, "scope": scope, "title": title,
            "project": project, "board": board,
        }.items() if value is not None}

        async def _write():
            if scope == "global":
                MUTATION.consume_explicit_approval("memory_write", command, ["memory://global"])
                return await io(oc_app_bridge.memory_append, content, scope="global",
                                slug=None, title=title)
            sc = await P.resolve(ctx, project=project, board=board)
            if "error" in sc:
                return sc
            MUTATION.consume_explicit_approval("memory_write", command,
                                               [f"project://{sc['board']}"])
            return await io(oc_app_bridge.memory_append, content, scope="project",
                            slug=sc["board"], title=title)

        with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source,
                                                approval_binding):
            return await MUTATION.execute_async("memory_write", _write)

    @expose("memory_ingest_adr")
    async def memory_ingest_adr(markdown: str, project: str | None = None,
                                board: str | None = None,
                                approval_ref: str | None = None,
                                approval_choice: str | None = None,
                                approval_source: str | None = None,
                                approval_binding: str | None = None,
                                ctx: Context | None = None) -> dict:
        """(座舱)Ingest ONE ADR's markdown into THIS project's memory(附一段紧凑摘要,即使没 checkout
        repo 也能召回该决策 — ADR 0005 多源吸收)。读一个 docs/adr/*.md 内容传进来,每 ADR 调一次。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("memory_ingest_adr")

        command = {key: value for key, value in {
            "markdown": markdown, "project": project, "board": board,
        }.items() if value is not None}

        async def _ingest():
            sc = await P.resolve(ctx, project=project, board=board)
            if "error" in sc:
                return sc
            MUTATION.consume_explicit_approval("memory_ingest_adr", command,
                                               [f"project://{sc['board']}"])
            return await io(oc_app_bridge.memory_ingest_adr, markdown, slug=sc["board"])

        with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source,
                                                approval_binding):
            return await MUTATION.execute_async("memory_ingest_adr", _ingest)
