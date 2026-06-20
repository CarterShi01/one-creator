"""brain-mcp · work_api — EXECUTE 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

外部手干活的意图:领卡(work_next)→ 读上下文(work_context)→ 自陈(work_signal)→
存活轮询(work_alive)→ 上报(work_report)。每个意图薄包装原生适配层 kanban_tools(L3),
**不自己碰 hermes_cli**。hand + cockpit 两面都注册(执行能力两面都要)。

手不直接改 board 控制态(complete/block 归 bridge 原生做,ADR 0010)——手只 work_signal,bridge 落地。
"""
import kanban_tools as K
import project as P
from mcp.server.fastmcp import Context


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def work_next(project: str | None = None, board: str | None = None,
                        ctx: Context | None = None) -> dict:
        """领活(ADR bridge handoff):列出正等外部手干的卡 + 其 run_id。这些卡已被 bridge 认领
        (status=running),所以**不在** recall_board 的 ready 队列里——取一张、在交互 ② 里做、用
        work_alive(run_id) 轮询是否被取消、做完 work_signal(run_id,'done',result)。你**不认领**
        (bridge 持有 run)。run_id 从本工具拿,贯穿 work_signal/work_alive。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return {"project": sc["board"], "via": sc["via"], **(await io(K.awaiting_hand, board=sc["board"]))}

    @mcp.tool()
    async def work_context(task_id: str, fetch: str | None = None, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """读一张卡的**完整原生 worker 上下文**(``context`` 字段 = 标题/正文/历次尝试/父卡交接/
        角色历史/评论 —— 与原生 LLM worker 拿到的一致)+ 结构化字段 + 附件清单。动手前先读。
        要取某个附件的**内容**(text→utf-8,binary→base64):传 ``fetch=<filename>``(远程手读不到
        脑主机 stored_path,brain-mcp 代读再经 MCP 流过来,2MB 上限)。project 自动探测,或显式传。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        if fetch:
            return await io(K.attachment_get, task_id, fetch, board=sc["board"])
        return await io(K.get, task_id, board=sc["board"])

    @mcp.tool()
    async def work_signal(task_id: str, run_id: int, sig: str, result: str | None = None,
                          reason: str | None = None, summary: str | None = None,
                          confidence: float | None = None,
                          evidence_refs: list[str] | None = None,
                          project: str | None = None,
                          board: str | None = None, ctx: Context | None = None) -> dict:
        """作为外部手,SIGNAL bridge worker 你做完了**这个 run**(ADR bridge):
        sig='done'(+result) / 'blocked'(+reason) / 'failed'(+reason)。bridge(持有该卡原生 run)随后做
        原生 completion —— **你不自己写卡状态**。run_id 用 work_next 给的;期间 work_alive(run_id)
        轮询知道是否被取消。撞 7 硬门 → work_signal(sig='blocked', reason=…)交回创始人,绝不自动执行。

        【Sprint 2.F+S2 指针化 handoff(命题 1)】给 sig='done' 时尽量带:
          · summary       : 一句话精简结论(给下游子卡看,缺则回退 result)
          · confidence    : 0.0–1.0 你对结论的把握(子卡按阈值决定是否 lazy-load evidence)
          · evidence_refs : 版本化引用列表,如 ``["git://repo@sha", "kanban://card-X/attachment/data.csv"]``
                            (让子卡按需 work_context(fetch=…) 拉,不胀 context)
        这样下游子卡的 build_worker_context 第 4 段自动看到 ``_metadata_: {confidence, evidence_refs}``,
        高 confidence 直接信 summary 走,低 confidence 强制按 ref lazy-load —— **不丢 trace 不胀 context**。
        researcher 角色必须带 evidence_refs(每条 claim 至少 1 URL,ADR validator 校),其余角色 best-effort。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.signal, task_id, run_id, sig, result=result, reason=reason,
                        summary=summary, confidence=confidence,
                        evidence_refs=evidence_refs, board=sc["board"])

    @mcp.tool()
    async def work_alive(task_id: str, run_id: int, project: str | None = None,
                         board: str | None = None, ctx: Context | None = None) -> dict:
        """作为干活的手,轮询你的 run 是否还活着 —— cancel 通道的手侧半边(ADR 0010)。在内环
        检查点调;alive=False ⇒ 你的 run 被取代(取消/重拆)⇒ 停手(再 work_signal 也会被弹回)。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.check_run, task_id, run_id, board=sc["board"])

    @mcp.tool()
    async def work_peek(task_id: str, since_id: int = 0, limit: int = 10,
                        project: str | None = None, board: str | None = None,
                        ctx: Context | None = None) -> dict:
        """【Sprint 3.S1 命题 1 sibling-peek】偷看 sibling 卡(同父卡)近期 outbox 事件 — curated
        public 通道,守 ADR 0011 失明(不暴露全板;payload 字段白名单,不暴露 result/reason)。

        典型用法:你在内环干活,checkpoint 时(同 work_alive 节奏)偷看 sibling 在干啥/有什么发现
        (status / done / discovery / blocked 四类事件),避免重复劳动或撞到 sibling 已踩的坑。
        近实时(延迟≈checkpoint 间隔),不严格实时(无可写共享黑板,撞反模式)。无 sibling(top-level
        root)→ 返回 events=[]。增量拉:下次传 since_id = 上次 events 最后一条 id。

        规则:
          · 只暴露同父卡(`task_links.parent_id` 相同),不暴露全板/全项目。
          · kinds∈{status,done,discovery,blocked}(不含 fail/gate/signal,免泄露 trace)。
          · payload 字段白名单(by/crosses/suggest_role/need/sig),无 result/reason。
          · run_id 不必传(本工具不写状态、不绑定 run)。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.peek_siblings, task_id, since_id=since_id, limit=limit,
                        board=sc["board"])

    @mcp.tool()
    async def work_report(card: str, kind: str, need: str | None = None, crosses: str | None = None,
                          suggest_role: str | None = None, target_project: str | None = None,
                          body: str | None = None, by: str = "claude-code", run_id: int | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """内环 OUTBOX 上报(ADR 0008 表 A)。你在做一张卡(内环),只写"关于这张卡自己的事实";Hermes 读
        board/events 后决定怎么编排。规则:撞 7 硬门→永远 HITL(work_signal sig='blocked');crosses=none
        (本卡 scope 内)→留内环、别上报、直接做;crosses≥role/project→work_report kind='discovery' 带
        suggest_role/target_project(供 Hermes 路由);done/fail/blocked=自陈事件。run_id 传 work_next 拿到的值
        (run-scoped, ADR 0010)。**内环永不改 board 结构**——只投事件。kind ∈ {status,done,fail,blocked,discovery,gate}。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        payload = {}
        if need:
            payload["need"] = need
        if body:
            payload["body"] = body
        idem = f"{card}:discovery:{(need or '')[:80]}" if kind == "discovery" else None
        return await io(K.emit_event, card, kind, payload=payload, by=by, crosses=crosses,
                        suggest_role=suggest_role, target_project=target_project,
                        idempotency_key=idem, run_id=run_id, board=sc["board"])
