"""brain-mcp · work_api — EXECUTE 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

外部手干活的意图:领卡(work_next)→ 读上下文(work_context)→ 自陈(work_signal)→
存活轮询(work_alive)→ 查增量(work_changes)→ 上报(work_report)。每个意图薄包装原生适配层 kanban_tools(L3),
**不自己碰 hermes_cli**。hand + cockpit 两面都注册(执行能力两面都要)。

手不直接改 board 控制态(complete/block 归 bridge 原生做,ADR 0010)——手只 work_signal,bridge 落地。
"""
import datetime as DT
import os

import kanban_tools as K
import principal_ctx as PC
import project as P
import reachability as REACH
import scope as SCOPE
import viewer as VIEWER
import work_lease as LEASE
import workitem_boards as BOARDS
import workitem_dispatch as DISPATCH
from mcp.server.fastmcp import Context


_CHANGE_EVENT_KINDS = frozenset({
    "blocked", "completed", "failed", "discovery", "status", "signal", "claimed",
})


def _pickup_boards(project_board, viewer):
    """领卡该扫哪些板。读不到 WorkItem 就**只回项目板**,不回空。

    这层薄包装存在的唯一理由是**兜底方向**:`workitem_boards` 不可用(缺依赖、
    存储不可达)时必须退回改造前的行为(只扫项目板),而不是退回"一块板都不扫"。
    前者最坏是"看不见 wi_ 板上的卡"(= 今天的现状),后者是"一张卡都领不到"。
    """
    try:
        return BOARDS.pickup_boards(project_board, owner=viewer)
    except Exception:  # noqa: BLE001
        return ([project_board] if project_board else []), False, 0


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
    return kind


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
    # 闸只有**一处实现**(`intent/control/scope.py`)—— 0091 用一条横切规则换掉了
    # 32 份面闭集,既然是一条就不能在这里再抄一份。这里只做 (sc, err) 的形状适配。
    err = await SCOPE.check(io, sc["board"], tool)
    return (None, err) if err else (sc, None)


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def work_next(project: str | None = None, board: str | None = None,
                        executor: str | None = None,
                        ctx: Context | None = None) -> dict:
        """领活(ADR bridge handoff):列出正等外部手干的卡 + 其 run_id。这些卡已被 bridge 认领
        (status=running),所以**不在** recall_board 的 ready 队列里——取一张、在交互 ② 里做、用
        work_alive(run_id) 轮询是否被取消、做完 work_signal(run_id,'done',result)。你**不认领**
        (bridge 持有 run)。run_id 从本工具拿,贯穿 work_signal/work_alive。

        ★★ **每张卡带 `board`,后续三件必须原样传回去**(ADR 0087 一活一板之后):
        `work_context(task_id, board=<卡的 board>)` / `work_signal(..., board=…)` /
        `work_alive(..., board=…)`。卡可能在这件活自己的 `wi_<id>` 板上,**不在项目板上**;
        不传 board 就会去项目板找,查无此卡。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        g = REACH.gate(sc["board"], ctx)   # 派发可达性硬门(ADR 0061 ⑨):远程手×非 t2 项目=拒派带原因
        if g:
            return g

        # 匿名(公网面 + 无凭据)一律不给 —— ADR 0091「认不出身份=匿名,不是创始人」。
        #
        # ⚠️ **只加这一道,不把下面的 `viewer` 也换成 `VIEWER.resolve()`。** 那样会顺手改掉
        #   派发语义:本地 stdio 下 `VIEWER.resolve()` 回落到进程级 `founder`,于是派发闸从
        #   "不过滤"变成"按 founder 过滤",而项目板的 `owner_of_board` 判不出 owner
        #   → 那些卡会集体变成 unattributed → **单用户部署一张卡都领不到**。
        #   匿名判定与派发收窄是两件事,这里只补前者。
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_next")
        viewer = PC.current_or(None)

        # ── ★ 跨板领卡(前置闸门)—— 一活一板之后,卡不再都在项目板上 ────────────────
        #
        # `awaiting_hand` 只开一块板(`with _open(board)`),而 ADR 0087 把每件 WorkItem 的
        # 活卡放到 `wi_<id>` 板上。所以要扫的是**板集合**:项目板(保底)+ 本项目本人名下
        # active WorkItem 的活板。
        #
        # 板集合直接从 `WorkItemStore.list()` 现算,**不建索引** —— 归属会变(回填、成员变更),
        # 一份陈的索引比慢一点危险得多(沿用 `workitem_dispatch` 已确立的判据)。
        #
        # ⚠️ 反过来"把 WorkItem 的卡改落项目板"能更省事,但那等于废掉 ADR 0087 的一活一板。
        boards, truncated, dropped = await io(_pickup_boards, sc["board"], viewer)
        raw = await io(K.awaiting_hand_multi, boards)
        cards = raw.get("awaiting") or []

        # ── ★ 派发闸(实施计划 W3)—— 跨用户抢单在这里**结构性消除** ──────────────
        #
        # 判据不是"过滤展示",是**过滤派发**:别人的卡不进 `awaiting`、也不进 `leased`,
        # 在这只手的 API 面上**根本不存在**。租约(建议性锁)从来挡不住抢单,
        # 它只解决同一个人多台机器重复劳动;真正的边界在这一道。
        #
        # 无身份时(私域本地 stdio、未归属 token)不过滤 —— 那条路上没有第二个用户,
        # 且贸然全滤会让单用户部署一张卡都领不到。有身份时才收窄。
        #
        # ⚠️ 上面的 `_pickup_boards` 也按 owner 收窄过一次,但那是**省扫描**不是安全边界:
        #   项目板上的卡不经 WorkItem,只有这一道闸判得了它们的归属。两者是纵深,不是替代。
        #
        # 逃生阀 `OC_DISPATCH_BY_OWNER=0`:退回改造前的全量派发。
        # 只认**恰好等于 `"0"`** —— 一个能关掉隔离的开关,宁可让人多敲一次,
        # 也不能被一个残留的 `OC_DISPATCH_BY_OWNER=false` 误触(同 `OC_GATEWAY_DEV_OPEN` 的纪律)。
        # 它存在的唯一理由是:派发闸是本轮风险最高的一处,而 revert 一个提交比翻一个开关贵得多。
        gate_on = os.environ.get("OC_DISPATCH_BY_OWNER") != "0"
        unattributed = []
        if viewer and gate_on:
            cards, unattributed = DISPATCH.resolve(cards, viewer)

        cards, executor_filtered = DISPATCH.filter_by_executor(cards, executor)

        # F2 乐观租约(2026-07-14 实测:两手并发 work_next 曾各自重做同批卡):首个调用者领走,
        # 后续调用在租约期内只见 leased。W3 起租约带 holder —— **自己的活不再显示 leased**。
        # 跨板之后按卡自己的 board 分片取租约(租约文件本来就是按板分的)。
        hand = None
        if viewer:
            hand = {"user": viewer, "hand": os.environ.get("OC_HAND_LABEL") or "?"}
        fresh, leased = LEASE.split_and_acquire_multi(cards, holder=hand,
                                                      default_board=sc["board"])

        out = {"project": sc["board"], "via": sc["via"], "board": sc["board"],
               "boards": raw.get("boards") or [],
               "count": len(fresh), "awaiting": fresh}
        if raw.get("failed_boards"):
            # 坏板明说 —— 静默会表现成"没活了",而那是最难反查的一种失败。
            out["failed_boards"] = raw["failed_boards"]
        if truncated:
            # **不静默截断**:超过上限时说清丢了几块板、按什么排序留下的。
            out["truncated"] = True
            out["truncated_note"] = (
                f"活板数超过上限 {BOARDS.PICKUP_BOARD_LIMIT},本次只扫了最近更新的那些,"
                f"少扫 {dropped} 块。要领更老的活:先验收/取消一些已完成的 WorkItem。")
        if leased:
            out["leased"] = leased
            out["leased_note"] = (f"{len(leased)} 张卡已被**你自己的另一台机器**领取中"
                                  f"(租约 {LEASE.TTL//60}min,终态即释/超时自回)。"
                                  "跨用户的卡不会出现在这里 —— 它们在派发闸就被滤掉了。")
        if unattributed:
            # 刺眼地说出来:这些卡判不出归属,所以谁都领不到。
            # 静默丢弃会让人以为"没活了",而真相是"归属没回填"。
            out["unattributed"] = len(unattributed)
            out["unattributed_note"] = (
                f"{len(unattributed)} 张卡判不出归属,**谁都领不到**。"
                "多半是归属没回填:跑 `python brain-mcp/tenancy/backfill_owner.py --owner <id>`。")
        if executor:
            out["executor"] = executor
            out["executor_filtered"] = executor_filtered
        return out


    @mcp.tool()
    async def work_context(task_id: str, fetch: str | None = None, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """读一张卡的**完整原生 worker 上下文**(``context`` 字段 = 标题/正文/历次尝试/父卡交接/
        角色历史/评论 —— 与原生 LLM worker 拿到的一致)+ 结构化字段 + 附件清单。动手前先读。
        要取某个附件的**内容**(text→utf-8,binary→base64):传 ``fetch=<filename>``(远程手读不到
        脑主机 stored_path,brain-mcp 代读再经 MCP 流过来,2MB 上限)。project 自动探测,或显式传。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_context")
        if err:
            return err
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
        sc, err = await scope_visible(io, ctx, project, board, "work_signal")
        if err:
            return err
        r = await io(K.signal, task_id, run_id, sig, result=result, summary=summary,
                     reason=reason, board=sc["board"])
        LEASE.release(sc["board"], task_id)   # F2:终态即时释放租约(TTL 只是兜底)
        return r

    @mcp.tool()
    async def work_alive(task_id: str, run_id: int, project: str | None = None,
                         board: str | None = None, ctx: Context | None = None) -> dict:
        """作为干活的手,轮询你的 run 是否还活着 —— cancel 通道的手侧半边(ADR 0010)。在内环
        检查点调;alive=False ⇒ 你的 run 被取代(取消/重拆)⇒ 停手(再 work_signal 也会被弹回)。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_alive")
        if err:
            return err
        return await io(K.check_run, task_id, run_id, board=sc["board"])

    @mcp.tool()
    async def work_changes(since: str, limit: int = 100, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """Read changes since one ISO timestamp across the boards relevant to this work scope.

        用在「上一轮你让我等等,现在回来继续」—— 一次看见 blocked/done/discovery 与座舱评论
        (解阻/改人/改优先级都走 comment 留痕),不用自己去翻每张卡。
        """
        sc, err = await scope_visible(io, ctx, project, board, "work_changes")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_changes")
        viewer = PC.current_or(None)
        boards, truncated, dropped = await io(_pickup_boards, sc["board"], viewer)

        visible = []
        for board_name in boards:
            allowed = await io(DISPATCH.can_see, board_name, viewer)
            if allowed:
                visible.append(board_name)

        per_board = max(20, min(int(limit or 100), 100))
        changes = []
        hit_cap = False
        for board_name in visible:
            comments = await io(K.comments_since, since, board=board_name, limit=per_board)
            events = await io(K.events_after, since, board=board_name, limit=per_board,
                              kinds=_CHANGE_EVENT_KINDS)
            if len(comments) >= per_board or len(events) >= per_board:
                hit_cap = True

            card_ids = sorted({str(item.get("card") or "") for item in (comments + events) if item.get("card")})
            titles = {}
            for card_id in card_ids:
                obs = await io(K.card_observation, card_id, board=board_name)
                titles[card_id] = ((obs.get("card") or {}).get("title")
                                   if isinstance(obs, dict) else None)

            for item in comments:
                card_id = str(item.get("card") or "")
                changes.append({
                    "kind": "comment",
                    "board": board_name,
                    "card": card_id,
                    "title": titles.get(card_id),
                    "at": item.get("created_at"),
                    "summary": _short(f"{item.get('author') or 'unknown'}: {item.get('body') or ''}"),
                    "author": item.get("author"),
                })
            for item in events:
                card_id = str(item.get("card") or "")
                changes.append({
                    "kind": "event",
                    "event_kind": item.get("kind"),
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
                          body: str | None = None, by: str = "claude-code", run_id: int | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """内环 OUTBOX 上报(ADR 0008 表 A)。你在做一张卡(内环),只写"关于这张卡自己的事实";Hermes 读
        board/events 后决定怎么编排。规则:crosses=none(本卡 scope 内)→留内环、别上报、直接做;
        crosses≥role/project→work_report kind='discovery' 带 suggest_role/target_project(供 Hermes 路由);
        done/fail/blocked=自陈事件。run_id 传 work_next 拿到的值(run-scoped, ADR 0010)。
        **内环永不改 board 结构**——只投事件。kind ∈ {status,done,fail,blocked,discovery}。"""
        sc, err = await scope_visible(io, ctx, project, board, "work_report")
        if err:
            return err
        payload = {}
        if need:
            payload["need"] = need
        if body:
            payload["body"] = body
        idem = f"{card}:discovery:{(need or '')[:80]}" if kind == "discovery" else None
        return await io(K.emit_event, card, kind, payload=payload, by=by, crosses=crosses,
                        suggest_role=suggest_role, target_project=target_project,
                        idempotency_key=idem, run_id=run_id, board=sc["board"])
