"""brain-mcp · work_api — EXECUTE 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

外部手干活的意图:领卡(work_next)→ 读上下文(work_context)→ 自陈(work_signal)→
存活轮询(work_alive)→ 上报(work_report)。每个意图薄包装原生适配层 kanban_tools(L3),
**不自己碰 hermes_cli**。hand + cockpit 两面都注册(执行能力两面都要)。

手不直接改 board 控制态(complete/block 归 bridge 原生做,ADR 0010)——手只 work_signal,bridge 落地。
"""
import kanban_tools as K
import project as P
import reachability as REACH
import work_lease as LEASE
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
        g = REACH.gate(sc["board"], ctx)   # 派发可达性硬门(ADR 0061 ⑨):远程手×非 t2 项目=拒派带原因
        if g:
            return g
        raw = await io(K.awaiting_hand, board=sc["board"])
        # F2 乐观租约(2026-07-14 实测:两手并发 work_next 曾各自重做同批卡):首个调用者领走,
        # 后续调用在租约期内只见 leased——除非是你自己未完成的活,别动,避免重复劳动。
        fresh, leased = LEASE.split_and_acquire(sc["board"], raw.get("awaiting") or [])
        out = {"project": sc["board"], "via": sc["via"], "board": raw.get("board"),
               "count": len(fresh), "awaiting": fresh}
        if leased:
            out["leased"] = leased
            out["leased_note"] = (f"{len(leased)} 张卡已被其他 work_next 调用领取中(租约 {LEASE.TTL//60}min,"
                                  "终态即释/超时自回)——除非确定是你自己未完成的活,否则别动。")
        return out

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
                          summary: str | None = None, reason: str | None = None,
                          project: str | None = None,
                          board: str | None = None, ctx: Context | None = None) -> dict:
        """作为外部手,SIGNAL bridge worker 你做完了**这个 run**(ADR bridge):
        sig='done'(+result+summary) / 'blocked'(+reason) / 'failed'(+reason)。bridge(持有该卡原生
        run)随后做原生 completion —— **你不自己写卡状态**。run_id 用 work_next 给的;期间
        work_alive(run_id) 轮询知道是否被取消。blocked = “我真干不下去了”(缺信息/环境不对/要创始人
        选方向),**不是风险审批**。

        ★★ `sig='done'` 时 **result 与 summary 都要带** —— 这是**卡间信息传递的唯一通道**:
          · `result`  = 一行交付结论(PR 链接 / 产出物 / 结果),给人扫看板用。
          · `summary` = **写给下游子卡的交接**。子卡 worker 读到的上游信息**只有这一段**
            (Hermes 刻意不传聊天上下文,子卡是全新 context)。所以别写“做完了”——
            写下游真正需要的:**改了什么、关键决策与理由、留下的约束/坑、下一步从哪接**。
            你不写,下游只能靠猜或重新翻代码;写空了不会有任何报错,只在下游静默失真。
        省略 summary → 回退拿 result 当交接(`handoff_summary = summary if summary is not None
        else result`);两个都省 → 下游只看到一条“未回传交接”占位符,并记一条告警事件。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        r = await io(K.signal, task_id, run_id, sig, result=result, summary=summary,
                     reason=reason, board=sc["board"])
        LEASE.release(sc["board"], task_id)   # F2:终态即时释放租约(TTL 只是兜底)
        return r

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
    async def work_report(card: str, kind: str, need: str | None = None, crosses: str | None = None,
                          suggest_role: str | None = None, target_project: str | None = None,
                          body: str | None = None, by: str = "claude-code", run_id: int | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """内环 OUTBOX 上报(ADR 0008 表 A)。你在做一张卡(内环),只写"关于这张卡自己的事实";Hermes 读
        board/events 后决定怎么编排。规则:crosses=none(本卡 scope 内)→留内环、别上报、直接做;
        crosses≥role/project→work_report kind='discovery' 带 suggest_role/target_project(供 Hermes 路由);
        done/fail/blocked=自陈事件。run_id 传 work_next 拿到的值(run-scoped, ADR 0010)。
        **内环永不改 board 结构**——只投事件。kind ∈ {status,done,fail,blocked,discovery}。"""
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
