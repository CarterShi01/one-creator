"""brain-mcp · work_api — EXECUTE 纵切的统一 Hand 意图面。

领卡(work_next)→读上下文(work_context)→自陈(work_signal)→存活/增量/上报。
各意图薄包装 Brain Execution 与 Storage-backed WorkItem/Backlog/lease，不碰
Hermes 原生 Kanban。CC/Codex 通常从 `/work` 进入；被明确启动的 Hermes Role
处理 OC Card 时也使用同一面。手不直写 board 控制态，`work_signal`
经租约校验后由 Brain 落地。
"""
import datetime as DT

import kanban_tools as K
import mutation_contract as MUTATION
import pending as PENDING
import principal_ctx as PC
import project_scope as P
import reachability as REACH
import scope as SCOPE
import viewer as VIEWER
import work_lease as LEASE
import workitem_boards as BOARDS
import workitem_dispatch as DISPATCH
import runner_policy as RUNNER_POLICY
import runner_execution as RUNNER_EXECUTION
import activity_runtime as ACTIVITY
import runner_node as RUNNER_NODE
from mcp.server.fastmcp import Context


# 2026-08-12 订正:原来的 `completed`/`failed`/`claimed` 三个值**从来没有任何写点产出过**——
# 那是 Hermes 时代的事件词汇,OUTBOX 的写点(`kanban_backlog_run.complete/block/cancel`)
# 从一开始就是投 `done`/`blocked`/`status`。真正的闭集是 `run_outbox.OUTBOX_KINDS`
# 再加 `signal`(`run_outbox.signal()` 走的是 `append()` 不是 `emit()`,不受那个闸管,
# 但确实是一个真实会被写出的 kind,别漏)。`note` 是新加的(见下)。
_CHANGE_EVENT_KINDS = frozenset({
    "status", "done", "fail", "blocked", "discovery", "signal", "note",
})


def _pickup_boards(project_board, viewer):
    """从 WorkItem authority 派生本 Project/owner 的 Backlog unit boards。

    Backlog 不存在单段 Project board；WorkItem/runtime store 不可读时必须
    fail-closed 回空，不伪造 fallback 地址。保留这个薄 helper 作为 usecase 注入接缝。
    """
    try:
        return BOARDS.pickup_boards(project_board, owner=viewer)
    except Exception:  # noqa: BLE001 -- address guesses are worse than a disclosed empty scan.
        return [], False, 0


def _now_iso():
    return DT.datetime.now(DT.timezone.utc).isoformat().replace("+00:00", "Z")


def _short(text, limit=180):
    msg = " ".join(str(text or "").split())
    return msg[:limit] + ("…" if len(msg) > limit else "")


def _event_summary(item):
    kind = str(item.get("kind") or "")
    payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
    if kind == "signal":
        sig = str(payload.get("sig") or "").strip()
        if sig == "done":
            return _short(payload.get("result") or "done")
        if sig in ("blocked", "failed"):
            return _short(payload.get("reason") or sig)
        return _short(sig or "signal")
    if kind == "blocked":
        return _short((payload or {}).get("reason") or "blocked")
    if kind == "discovery":
        return _short((payload or {}).get("need") or (payload or {}).get("body") or "discovery")
    if kind == "status":
        return _short((payload or {}).get("note") or "status update")
    if kind == "note":
        return _short("%s: %s" % (payload.get("edge") or "note", payload.get("preview") or ""))
    return kind


# ── 恢复层(把「事实」缝回「执行体」)──────────────────────────────────────────
#
# **恢复有两种,分开看才不会把能力当成事实:**
#
#   · 热恢复 —— live session 还在 → respond 回去,agent 从断点继续。**尽力而为,经常失败。**
#   · 冷恢复 —— session 没了 → 下次执行体领这张卡时,答复已经作为 NOTES 边进入
#     `build_worker_context`。它复用 Card mailbox，不建立 Runner 私有的答复存储。
#
# 所以热恢复失败**从来不是错误** —— 冷恢复恒定兜底。返回值只是把发生了什么如实说出来,
# 静默降级会让人以为 agent 还在跑。
#
# ★ 按 `source` 注册,不写死任何一种执行体:**加一个新执行体 = 加一个函数 + 一行注册**,
#   `work_respond` 一个字不用改。改造前这里叫 `_relay_to_acp`,名字和结构都写死了 ACP ——
#   那正是「未来可扩展性」这条上唯一没过的检验。

async def _resume_acp(io, req, option, text):
    """Hermes/ACP live run:respond 回 Gateway。"""
    out = {"attempted": True, "ok": False, "reason": None}
    resume = req.get("resume") if isinstance(req.get("resume"), dict) else {}
    run_id = str(resume.get("gateway_run_id") or "")
    target = str(resume.get("request_id") or req.get("request_id") or "")
    if not run_id or not target:
        out["reason"] = "no-resume-handle"
        return out
    try:
        import gateway_client                   # noqa: PLC0415 — 惰性:没配 Gateway 也要能跑
        run = await io(gateway_client.get_run, run_id)
        status = str((run or {}).get("status") or "").lower() if isinstance(run, dict) else ""
        if status in ("done", "failed", "canceled", "cancelled", "error", ""):
            out["reason"] = "live-run-gone:%s" % (status or "unknown")
            return out
        if req.get("kind") == "permission":
            # ACP kind → Gateway choice 的**唯一翻译点**。翻不动就明说,
            # 不悄悄降级(`allow_always` 降成 `once` = 人以为永久放行、实际只放一次)。
            choice = PENDING.to_gateway_choice((option or {}).get("kind"))
            if not choice:
                out["reason"] = "no-gateway-mapping:%s" % (option or {}).get("kind")
                return out
            with MUTATION.approval_context(
                    approval_ref="%s/%s" % (run_id, target),
                    approval_choice=choice,
                    approval_source="work-respond:acp"):
                await io(gateway_client.respond_approval, run_id, target, choice)
        else:
            await io(gateway_client.respond_clarify, run_id, target, text or "")
        out["ok"] = True
    except Exception as error:  # noqa: BLE001 —— 见上:热恢复失败不是错误
        out["reason"] = "%s: %s" % (type(error).__name__, error)
    return out


async def _resume_cold(io, req, option, text):
    """没有热通道的执行体(人驱动的 CC/Codex 手,以及所有未注册的 source)。

    **什么都不用做** —— 答复已经落进 NOTES,下一次 `work_context` 天然带上。
    显式写出来是为了让"这条路径是有意为之"可见,而不是看起来像漏了一个分支。
    """
    return {"attempted": False, "ok": True, "reason": "cold-resume-via-card-context"}


RESUME_ADAPTERS = {"acp": _resume_acp}


async def _resume(io, req, option, text):
    return await RESUME_ADAPTERS.get(str(req.get("source") or ""), _resume_cold)(
        io, req, option, text)


def is_stale_request(item, live_run):
    """这条待人项是不是**陈旧**的(属于一次已被取代的 run)?

    ## 它修的洞

    有人在 hermes-webui 里直接 unblock 一张带未答待人项的卡时,**不会**留下 RESOLVED NOTES 块
    —— 那条问题于是永远"未答"。等这张卡将来因为**别的原因**再 blocked,
    它会**诈尸重现**,让人看到一个早就过时的问题然后照着它做判断。

    ## 判据用 run_id,不新建任何状态

    换了 run = 这张卡被重新派过了 = 旧那次交互的问题已经无意义。
    `run_id` 是 Kanban 现成的原语(ADR 0010 的 run 作用域),所以这条过滤是**免费**的。

    两边任一为 None 就**不判陈旧**(判不出来时宁可多显示一条,也不要静默吞掉一条真的在等人的)。
    """
    mine, live = item.get("run_id"), live_run
    if mine is None or live is None:
        return False
    return str(mine) != str(live)


async def _visible_boards(io, boards, viewer):
    """按可见性收窄板集合。**无身份时不收窄。**

    ★ 这条与 `work_next` 的派发闸、`app/snapshot._visibility` 是**同一条规则**:
      无身份(私域本地 stdio / 未归属 token)那条路上没有第二个用户,贸然全滤
      会让单用户部署**什么都看不到**。`work_next` 的注释早就写过这个失败模式,
      而 `work_pending` / `work_changes` 刚落地时把它重演了一遍 ——
      `can_see(wi_*, None)` 恒 False,于是无身份调用**静默返回空**,
      表现成"现在没有要你处理的",而真相是"我不知道你是谁所以什么都不给你看"。
      (这个洞是旅程 e2e `x1-hitl.sh` 抓出来的:count 恒为 0。)
    """
    if not viewer:
        return list(boards)
    out = []
    for name in boards:
        if await io(DISPATCH.can_see, name, viewer):
            out.append(name)
    return out


async def scope_visible(io, ctx, project, board, tool):
    """解析 project 并**判可见性**(ADR 0091 W1-b)。返回 `(sc, error)`。

    ## 为什么这四个工具此前一道归属闸都没有

    `work_next` 早就按 owner 派卡了,于是很容易以为下游也被管住了 —— 但
    `work_context` / `work_signal` / `work_alive` / `work_report` 全是**按 task_id 直取**:
    **知道卡号就能读别人的卡正文、给别人的卡发信号**。这条路不经整板视图,
    所以 persona 的失明也挡不住它 —— 它是一个独立于 persona 的存量隔离洞。

    ## 为什么用 `visible()` 而不是直接判 owner

    写路径按 0091 §2 本该判 owner(排他),但**今天项目板判不出 owner**
    (`owner_of_board` 在成员数≠1 时刻意不猜,而实测 5 个声明项目里 0 个写了 `members`)。
    直接上 owner 会把现有流程整个锁死。

    而写路径其实还有一道**已经在的**闸:`work_signal` 要 `run_id`,而 run_id 只能从
    **已按 owner 过滤过的** `work_next` 拿到。所以这里先统一到"可见性",
    把"知道卡号就能碰"这个洞堵上;等项目声明里真写了 `members`,
    再把写路径收紧到 owner-only —— 那时收紧不会误伤任何人。
    """
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return None, sc
    # 闸只有**一处实现**(`kernel/boundary/scope.py`)—— 0091 用一条横切规则换掉了
    # 32 份面闭集,既然是一条就不能在这里再抄一份。这里只做 (sc, err) 的形状适配。
    err = await SCOPE.check(io, sc["board"], tool)
    return (None, err) if err else (sc, None)


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def work_reflux_start(run_id: str, ctx: Context | None = None) -> dict:
        """幂等启动当前 Storage pending 的每周学习回流 Workflow。

        调用者只提供稳定周期 run_id；Brain 自己读取并按 source role 分组，逐组创建固定
        mode-a Workflow。所有 WorkItem/root graph 持久化后才把 pending 移入 shipped；
        cron 进程不读 Storage、不携带自由 prompt，也不直接启动 Agent。
        """
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_reflux_start")
        import reflux_adapter
        try:
            return await io(reflux_adapter.start, run_id, VIEWER.resolve())
        except reflux_adapter.RefluxProducerError as error:
            return {"ok": False, "error": str(error), "run_id": str(run_id or "")}
        except Exception as error:  # noqa: BLE001 -- keep Storage/filesystem internals private
            return {"ok": False, "error": "reflux-runtime-unavailable",
                    "detail": type(error).__name__, "run_id": str(run_id or "")}

    @mcp.tool()
    async def work_workflow_start(name: str, run_id: str, inputs: dict | None = None,
                                  ctx: Context | None = None) -> dict:
        """幂等启动一个仓库已声明的 mode-a Workflow。

        cron/webhook/Resident sensing 只提交 ``name + stable run_id + inputs``；Brain 在
        Storage authority 内创建 WorkItem/root DAG 并 best-effort 唤醒 Runner。不能传路径、
        任意 prompt 或 board，非 mode-a/校验失败的模板一律拒绝。周期任务的 run_id 必须稳定，
        例如 ``github-trending-weekly:2026-W33``。
        """
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_workflow_start")
        import workflow_adapter
        try:
            return await io(workflow_adapter.instantiate, name, run_id, inputs, VIEWER.resolve())
        except workflow_adapter.WorkflowProducerError as error:
            return {"ok": False, "error": str(error), "workflow": str(name or "")}
        except Exception as error:  # noqa: BLE001 -- do not expose Storage/filesystem internals
            return {"ok": False, "error": "workflow-runtime-unavailable",
                    "detail": type(error).__name__, "workflow": str(name or "")}

    @mcp.tool()
    async def work_next(project: str | None = None, board: str | None = None,
                        executor: str | None = None,
                        automated: bool = False, limit: int | None = None,
                        runner_id: str | None = None, hand_ref: str | None = None,
                        claim: bool = True,
                        ctx: Context | None = None) -> dict:
        """领活:列出正等外部手干的 ready 卡，并在同一次调用里领取权威租约、返回 run_id。
        新执行面没有 bridge；“谁在飞”只由 `oc.db` 的租约表达，不把卡另写成 running。
        取一张、在交互 ② 里做，用 work_alive(run_id) 轮询是否被取消，做完
        work_signal(run_id,'done',result)。run_id 从本工具拿，贯穿 work_signal/work_alive。

        ★★ **每张卡带 `board`,后续三件必须原样传回去**(ADR 0087 一活一板之后):
        `work_context(task_id, board=<卡的 board>)` / `work_signal(..., board=…)` /
        `work_alive(..., board=…)`。卡可能在这件活自己的 `wi_<id>` 板上,**不在项目板上**;
        不传 board 就会去项目板找,查无此卡。"""
        import pull_next
        return await pull_next.run(io, _pickup_boards, project=project, board=board,
                                   executor=executor, automated=automated, limit=limit,
                                   runner_id=runner_id, hand_ref=hand_ref, claim=claim,
                                   ctx=ctx, K_mod=K, PC_mod=PC,
                                   P_mod=P, REACH_mod=REACH, VIEWER_mod=VIEWER,
                                   LEASE_mod=LEASE, BOARDS_mod=BOARDS,
                                   DISPATCH_mod=DISPATCH, POLICY_mod=RUNNER_POLICY)


    @mcp.tool()
    async def work_context(task_id: str, fetch: str | None = None, project: str | None = None,
                           board: str | None = None, session: bool = False,
                           receiver: str = "assistant", budget: int = 12,
                           ctx: Context | None = None) -> dict:
        """读一张卡的 worker 上下文。``context`` 是从同一 Backlog Card 编译出的 agent 投影：
        DESCRIPTION + INHERITED + NOTES；FINDING/ACCEPTANCE 属人侧投影，不进入 worker prompt。
        返回值同时保留 ``body``/``sections`` 等结构化原生字段。动手前先读。
        要取某个附件的**内容**(text→utf-8,binary→base64):传 ``fetch=<filename>``(远程手读不到
        脑主机 stored_path,brain-mcp 代读再经 MCP 流过来,2MB 上限)。project 自动探测,或显式传。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_context")
        if err:
            return err
        if fetch:
            return await io(K.attachment_get, task_id, fetch, board=sc["board"])
        card = await io(K.get, task_id, board=sc["board"])
        if not session:
            return card
        try:
            import context_compiler
            return context_compiler.compile_workitem_session(
                card, sc["board"], principal=VIEWER.resolve(),
                receiver=receiver, budget=budget)
        except Exception as error:  # noqa: BLE001 -- session internals stay behind one boundary.
            return {"ok": False, "error": "session-envelope-unavailable",
                "detail": type(error).__name__}

    @mcp.tool()
    async def work_signal(task_id: str, run_id: str, sig: str, result: str | None = None,
                          summary: str | None = None, reason: str | None = None,
                          question: str | None = None, options: list | None = None,
                          kind: str | None = None, source: str | None = None,
                          request_id: str | None = None, resume: dict | None = None,
                          tool_call: dict | None = None,
                          runner_id: str | None = None,
                          project: str | None = None,
                          board: str | None = None, ctx: Context | None = None) -> dict:
        """作为外部手，报告你做完了**这个 run**:
        sig='done'(+result+summary) / 'blocked'(+reason) / 'failed'(+reason)。Brain 先校验
        你在 work_next 领取的权威租约，再原子写入卡终态。run_id 用 work_next 给的；期间
        work_alive(run_id) 轮询知道是否被取消。blocked = “我真干不下去了”(缺信息/环境不对/要创始人
        选方向),**不是风险审批**。

        ★★ `sig='done'` 时 **result 与 summary 都要带** —— 这是**卡间信息传递的唯一通道**:
          · `result`  = 一行交付结论(PR 链接 / 产出物 / 结果),给人扫看板用。
          · `summary` = **写给下游子卡的交接**。子卡 worker 读到的上游信息**只有这一段**
            (Hermes 刻意不传聊天上下文,子卡是全新 context)。所以别写“做完了”——
            写下游真正需要的:**改了什么、关键决策与理由、留下的约束/坑、下一步从哪接**。
            你不写,下游只能靠猜或重新翻代码;写空了不会有任何报错,只在下游静默失真。
        省略 summary → 回退拿 result 当交接(`handoff_summary = summary if summary is not None
        else result`);两个都省 → 下游只看到一条“未回传交接”占位符,并记一条告警事件。

        ★★ **`sig='blocked'` 时想让人在收件箱里直接答,就带 `question`**:大脑会把它落成一条
        **结构化待人项**,`/next` 与 oc-cockpit **两个面都能答**(`work_pending` 读、
        `work_respond` 答)。不带 `question` 就是老行为:一句 reason,人只能去解阻。

        形状**照抄 ACP**(减少自造):
        · `kind='permission'` → 带 `options=[{optionId,name,kind}]`,`kind` ∈
          `allow_once|allow_always|reject_once|reject_always`(= ACP `PermissionOptionKind`);
          不给 options 就用默认闭集。可选 `tool_call` 带 ACP ToolCall 摘要(它想干什么)。
        · `kind='input'`(默认) → 要人给一段自由文本(含手侧「我干不下去了,需要你给个东西」)。
        · `source` 标执行体(`hand` 默认 / `acp`);`resume` 是执行体自己续跑用的不透明信息。
        **格式与状态机在大脑侧只有一份实现(`domains/execution/pending.py`),手不要自己拼 marker。**"""
        import report_work
        return await report_work.signal(
            io, scope_visible, task_id, run_id, sig, result=result, summary=summary,
            reason=reason, question=question, options=options, kind=kind, source=source,
            request_id=request_id, resume=resume, tool_call=tool_call,
            project=project, board=board, runner_id=runner_id, ctx=ctx)

    @mcp.tool()
    async def work_pending(project: str | None = None, board: str | None = None,
                           limit: int = 50, ctx: Context | None = None) -> dict:
        """列出**现在等人处理的待人项**(HITL),跨板、只回你自己的、已扣掉答过的。

        这是 `/next` 与 oc-cockpit **共用的同一个读端点** —— 真相源只有一个
        (Storage Work Unit 的 Backlog Card NOTES；旧 comment 只读兼容),交互触发点有两个(手 / 座舱)。

        **执行体无关**:一条待人项是 Hermes ACP run 提的(`source=acp`)还是
        CC/Codex 手提的(`source=hand`),形状完全一样;`source` 只影响答复时
        要不要顺带 respond 回 live run,不影响你怎么读、怎么展示。

        形状**照抄 ACP**:每项带 `request_id` / `kind`(`permission` | `input`)/ `question` /
        `options[{optionId,name,kind}]` / `tool_call` / `card` / `board` / `asked_at`。
        回答走 `work_respond`(permission 回 `option_id`,input 回 `text`)。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_pending")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_pending")
        viewer = VIEWER.resolve()
        boards, truncated, dropped = await io(_pickup_boards, sc["board"], viewer)

        visible = await _visible_boards(io, boards, viewer)
        items, cap = [], max(1, min(int(limit or 50), 200))
        for board_name in visible:
            for card in await io(K.blocked_cards, board=board_name):
                comments = await io(K.comments_of, card.get("id"), board=board_name)
                import card_mailbox as MAILBOX
                notes = await io(MAILBOX.pending_rows, board_name, card.get("id"))
                found, _resolved = PENDING.parse(list(comments or []) + list(notes or []))
                # 这张卡当前那次 run 的 id。用它把**陈旧待人项**滤掉,见下。
                obs = await io(K.card_observation, card.get("id"), board=board_name)
                # ⚠️ 键是 `run_id` 不是 `current_run_id`。`current_run_id` 是**列名**,
                #    两个后端的 `card_observation` 都在返回时映射成 `run_id`
                #    (Hermes 版:`"run_id": row["current_run_id"]`)。写错键取到 None,
                #    而 `is_stale_request` 对 None 是 fail-open ⇒ 这条过滤从来没生效过。
                live_run = (obs.get("card") or {}).get("run_id") if isinstance(obs, dict) else None
                for item in found:
                    if is_stale_request(item, live_run):   # 判据与理由见该函数 docstring
                        continue
                    item = dict(item)
                    item["board"] = board_name          # 以实际所在板为准,不信正文里的
                    item["card"] = card.get("id")
                    item["card_title"] = card.get("title")
                    item["assignee"] = card.get("assignee")
                    items.append(item)
        items.sort(key=lambda x: (str(x.get("asked_at") or ""), str(x.get("card") or "")))
        # `boards` 报的是**实际扫过的**那些,不是候选集 —— 报候选会让人以为都查过了。
        out = {"project": sc["board"], "board": sc["board"], "boards": visible,
               "count": len(items[:cap]), "pending": items[:cap],
               "truncated": bool(truncated or len(items) > cap)}
        if out["truncated"]:
            # 静默截断会表现成"没有要我处理的",那是最难反查的一种失败。
            out["truncated_note"] = (
                f"活板数超上限少扫 {dropped} 块" if truncated else
                f"待人项超过 {cap} 条,只回了最早的那些")
        return out

    @mcp.tool()
    async def work_respond(task_id: str, request_id: str, option_id: str | None = None,
                           text: str | None = None, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """回答一条待人项 —— **手与座舱共用的同一个答复入口**(形状照抄 ACP)。

        · `kind='permission'` → 传 `option_id`(必须是那条请求 `options` 里给出的一个,
          **不猜、不兜底**:猜错可能等于批准一个有 shell 的 agent 去装东西)。
        · `kind='input'` → 传 `text`。

        本工具按 `source` 内部分派,**调用方不需要知道执行体是谁**:`acp` 且 live run 还在
        → 顺带 respond 回 Gateway 让它接着跑(ACP option kind 在那一层翻成 Gateway choice);
        否则只落答复留痕,由 runner 之后 durable resume 或人接手。
        无论哪条路,答复都**先落 Kanban**(那是唯一真相),再解阻。"""
        import respond_pending
        return await respond_pending.run(io, scope_visible, _resume, _now_iso, task_id,
                                         request_id, option_id=option_id, text=text,
                                         project=project, board=board, ctx=ctx)

    @mcp.tool()
    async def work_alive(task_id: str, run_id: str, project: str | None = None,
                         board: str | None = None, ctx: Context | None = None) -> dict:
        """作为干活的手,轮询你的 run 是否还活着 —— cancel 通道的手侧半边(ADR 0010)。在内环
        检查点调;alive=False ⇒ 你的 run 被取代(取消/重拆)⇒ 停手(再 work_signal 也会被弹回)。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_alive")
        if err:
            return err
        return await io(K.check_run, task_id, run_id, board=sc["board"])

    @mcp.tool()
    async def work_renew(task_id: str, run_id: str, runner_id: str | None = None,
                         project: str | None = None,
                         board: str | None = None, ctx: Context | None = None) -> dict:
        """续租一个仍在执行的自动 run。

        与 ``work_alive`` 分离：alive 只检查取消/替代，不延长租约；本工具同时校验
        当前 principal、hand 与 run_id 后显式延长 TTL。返回 ok=false 时 Runner 必须
        停止把本次执行当成权威执行，迟到的终态写仍会被 work_signal 拒绝。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_renew")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_renew")
        stable_runner_id = str(runner_id or "").strip()
        if not stable_runner_id:
            return {"ok": False, "error": "runner-id-required",
                    "reason": "work_renew 必须带领租约时的 runner_id"}
        holder = {"user": VIEWER.resolve(),
                  "hand": stable_runner_id}
        return await io(LEASE.renew, sc["board"], task_id, holder, run_id)

    @mcp.tool()
    async def work_execution_checkpoint(
            execution_id: str, task_id: str, run_id: str, runner_id: str,
            driver: str, executor: str, state: str,
            external_handle: dict | None = None, cursor: str | None = None,
            pending_request_id: str | None = None,
            project: str | None = None, board: str | None = None,
            ctx: Context | None = None) -> dict:
        """持久化外部 Agent attempt 的恢复检查点。

        这不是第二套任务状态：Card 终态仍在 Backlog，写资格仍由 lease/run_id 决定。
        本工具只保存可恢复句柄、事件游标和 waiting-human 位置；每次写都先验证当前租约。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_execution_checkpoint")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_execution_checkpoint")
        owner = VIEWER.resolve()
        stable_runner_id = str(runner_id or "").strip()
        if not stable_runner_id:
            return {"ok": False, "error": "runner-id-required",
                    "reason": "checkpoint 必须带领租约时的 runner_id"}
        holder = {"user": owner,
                  "hand": stable_runner_id}
        lease = await io(LEASE.verify, sc["board"], task_id, holder, run_id)
        if not lease.get("ok"):
            if state in {"cancelled", "lost"}:
                # Cancellation is observed only after authority is gone.  A
                # lease requirement here would leave stale ``running`` rows
                # forever; the domain operation instead fences the complete
                # immutable execution identity + old claim token and can only
                # close, never mutate/revive the Card.
                return await io(
                    RUNNER_EXECUTION.abandon, execution_id=execution_id,
                    board=sc["board"], card_id=task_id, owner=owner,
                    runner_id=stable_runner_id, driver=driver, executor=executor,
                    claim_run_id=run_id, state=state)
            return {"ok": False, "error": "lease-denied", "reason": lease.get("reason")}
        return await io(
            RUNNER_EXECUTION.checkpoint, execution_id=execution_id, board=sc["board"],
            card_id=task_id, owner=owner, runner_id=stable_runner_id, driver=driver,
            executor=executor, claim_run_id=run_id, state=state,
            external_handle=external_handle, cursor=cursor,
            pending_request_id=pending_request_id)

    @mcp.tool()
    async def work_execution_get(task_id: str, project: str | None = None,
                                 board: str | None = None,
                                 ctx: Context | None = None) -> dict:
        """读取本 principal 在这张 Card 上最近的外部 execution checkpoint。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_execution_get")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_execution_get")
        item = await io(RUNNER_EXECUTION.latest, sc["board"], task_id, VIEWER.resolve())
        return {"ok": True, "execution": item}

    @mcp.tool()
    async def work_executions(runner_id: str | None = None, limit: int = 100,
                              ctx: Context | None = None) -> dict:
        """Runner 启动对账：列出当前 principal 尚未终结的 execution checkpoints。"""
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_executions")
        items = await io(RUNNER_EXECUTION.list_active, VIEWER.resolve(),
                         runner_id=runner_id, limit=limit)
        return {"ok": True, "runner_id": runner_id, "count": len(items),
                "executions": items}

    @mcp.tool()
    async def work_runner_heartbeat(runner_id: str, driver: str = "", executor: str = "",
                                    hand_ref: str = "", projects: list | None = None,
                                    capacity: int = 0, active: int = 0,
                                    health: str = "ok", renew_errors: int = 0,
                                    last_error: str = "",
                                    ctx: Context | None = None) -> dict:
        """Runner 节点心跳；只写当前 principal 的短租约式投影并返回 kick 水位。

        **兼容入口。** 在场已归 Activity 域(`activity_beat`),这里保留一个 release:
        别的机器上已装好的 Runner 不会与 Brain 同步升级,按名字调的是这个工具。
        它把两件分属两个域的事拼在一次往返里 —— 在场(Activity)与 kick 水位(work) ——
        自己不持任何逻辑。
        """
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_runner_heartbeat")
        result = await io(
            ACTIVITY.heartbeat, owner=VIEWER.resolve(), runner_id=runner_id,
            driver=driver, executor=executor, hand_ref=hand_ref, projects=projects,
            capacity=capacity, active=active, health=health,
            renew_errors=renew_errors, last_error=last_error)
        kicks = await io(RUNNER_NODE.kick_levels, VIEWER.resolve(), projects or [])
        return {**result, "kicks": kicks}

    @mcp.tool()
    async def work_runner_nodes(limit: int = 100, ctx: Context | None = None) -> dict:
        """列出当前 principal 的 Runner 节点；online 由心跳新鲜度派生。

        兼容入口,同 `work_runner_heartbeat`:只返回 Runner 席位,不返回交互席位 ——
        旧词汇里没有后者,把人正在用的会话报进来会被当成空闲容量。
        全景请用 `activity_query(view='panorama')`。
        """
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_runner_nodes")
        nodes = await io(ACTIVITY.list_nodes, VIEWER.resolve(), limit=limit)
        return {"ok": True, "count": len(nodes), "nodes": nodes}

    @mcp.tool()
    async def work_runner_kick(project: str, ctx: Context | None = None) -> dict:
        """给项目 Runner 发 best-effort 唤醒提示；不创建卡、不领取租约。"""
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_runner_kick")
        return await io(RUNNER_NODE.kick, VIEWER.resolve(), project)

    @mcp.tool()
    async def work_changes(since: str, limit: int = 100, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """Read changes since one ISO timestamp across the boards relevant to this work scope.

        用在「上一轮你让我等等,现在回来继续」—— 一次看见 blocked/done/discovery 与卡上的
        新内容(NOTES/FINDING),不用自己去翻每张卡。

        ★ 2026-08-12 订正:「卡上的新内容」此前调的是 `comments_since` —— 那个函数在卡语义
        后端里**明确不实现**(自由评论已被四条边取代,继续在这里调它只会抛错)。改成读
        `write_notes`/`append_finding` 写卡时顺手投的 `note` 事件,与其它变更**同一条事件流**、
        同一套判据(见 `card_mailbox._emit_note`)——不是恢复旧的"读评论"能力,是把"卡上有
        新内容"这件事也接进已经在用的变更检测机制,不再是"有些变化能看见、有些看不见"。
        """
        sc, err = await scope_visible(io, ctx, project, board, "work_changes")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_changes")
        viewer = VIEWER.resolve()
        boards, truncated, dropped = await io(_pickup_boards, sc["board"], viewer)

        visible = await _visible_boards(io, boards, viewer)

        per_board = max(20, min(int(limit or 100), 100))
        changes = []
        hit_cap = False
        for board_name in visible:
            events = await io(K.events_after, since, board=board_name, limit=per_board,
                              kinds=_CHANGE_EVENT_KINDS)
            if len(events) >= per_board:
                hit_cap = True

            card_ids = sorted({str(item.get("card") or "") for item in events if item.get("card")})
            titles = {}
            for card_id in card_ids:
                obs = await io(K.card_observation, card_id, board=board_name)
                titles[card_id] = ((obs.get("card") or {}).get("title")
                                   if isinstance(obs, dict) else None)

            for item in events:
                card_id = str(item.get("card") or "")
                kind = item.get("kind")
                payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
                if kind == "note":
                    # 形状与旧的"comment"条目**逐字一致** —— 消费端(手/座舱)不用跟着改,
                    # 变的只是这条内容从哪来(事件流,不是重新调一个已经不实现的函数)。
                    changes.append({
                        "kind": "comment",
                        "board": board_name,
                        "card": card_id,
                        "title": titles.get(card_id),
                        "at": item.get("created_at"),
                        "summary": _short("%s: %s" % (payload.get("edge") or "note",
                                                       payload.get("preview") or "")),
                        "author": payload.get("by"),
                    })
                    continue
                changes.append({
                    "kind": "event",
                    "event_kind": kind,
                    "board": board_name,
                    "card": card_id,
                    "title": titles.get(card_id),
                    "at": item.get("created_at"),
                    "summary": _event_summary(item),
                })

        changes.sort(key=lambda item: (str(item.get("at") or ""), str(item.get("board") or ""),
                                       str(item.get("card") or ""), str(item.get("kind") or "")))
        sliced = changes[:max(1, int(limit or 100))]
        out = {
            "project": sc["board"], "via": sc["via"], "board": sc["board"],
            "boards": visible, "since": since, "now": _now_iso(),
            "count": len(sliced), "changes": sliced,
            "truncated": bool(truncated or hit_cap or len(changes) > len(sliced)),
        }
        if out["truncated"]:
            note = []
            if truncated:
                note.append(f"活板数超过上限 {BOARDS.PICKUP_BOARD_LIMIT},少扫 {dropped} 块")
            if hit_cap or len(changes) > len(sliced):
                note.append("增量结果按 limit 截断")
            out["truncated_note"] = "；".join(note)
        return out

    @mcp.tool()
    async def work_report(card: str, kind: str, need: str | None = None, crosses: str | None = None,
                          suggest_role: str | None = None, target_project: str | None = None,
                          body: str | None = None, by: str = "claude-code", run_id: str | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """内环 OUTBOX 上报(ADR 0008 表 A)。你在做一张卡(内环),只写"关于这张卡自己的事实";
        Brain/Execution 将事件供座舱与后续 Role 消费。规则:crosses=none(本卡 scope 内)→留内环、别上报、直接做;
        crosses≥role/project→work_report kind='discovery' 带 suggest_role/target_project(供 Brain 路由);
        done/fail/blocked=自陈事件。run_id 传 work_next 拿到的值(run-scoped, ADR 0010)。
        **内环永不改 board 结构**——只投事件。kind ∈ {status,done,fail,blocked,discovery}。"""
        import report_work
        return await report_work.report(
            io, scope_visible, card, kind, need=need, crosses=crosses,
            suggest_role=suggest_role, target_project=target_project, body=body,
            by=by, run_id=run_id, project=project, board=board, ctx=ctx)
