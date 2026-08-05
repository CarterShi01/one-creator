"""brain-mcp · work_api — EXECUTE 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

外部手干活的意图:领卡(work_next)→ 读上下文(work_context)→ 自陈(work_signal)→
存活轮询(work_alive)→ 查增量(work_changes)→ 上报(work_report)。每个意图薄包装原生适配层 kanban_tools(L3),
**不自己碰 hermes_cli**。hand + cockpit 两面都注册(执行能力两面都要)。

手不直接改 board 控制态(complete/block 归 bridge 原生做,ADR 0010)——手只 work_signal,bridge 落地。
"""
import datetime as DT
import os

import kanban_tools as K
import pending as PENDING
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


# ── 恢复层(把「事实」缝回「执行体」)──────────────────────────────────────────
#
# **恢复有两种,分开看才不会把能力当成事实:**
#
#   · 热恢复 —— live session 还在 → respond 回去,agent 从断点继续。**尽力而为,经常失败。**
#   · 冷恢复 —— session 没了 → 下次执行体领这张卡时,答复**作为 comment 已经在
#     `build_worker_context` 里**(vendor `kanban_db.py:215`,最近 30 条)。**这条是免费的**,
#     是拿 Kanban 当载体捡到的红利,不是设计出来的。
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
            await io(gateway_client.respond_approval, run_id, target, choice)
        else:
            await io(gateway_client.respond_clarify, run_id, target, text or "")
        out["ok"] = True
    except Exception as error:  # noqa: BLE001 —— 见上:热恢复失败不是错误
        out["reason"] = "%s: %s" % (type(error).__name__, error)
    return out


async def _resume_cold(io, req, option, text):
    """没有热通道的执行体(人驱动的 CC/Codex 手,以及所有未注册的 source)。

    **什么都不用做** —— 答复已经落成 comment,下一次 `work_context` 天然带上。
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

    有人在 hermes-webui 里直接 unblock 一张带未答待人项的卡时,**不会**留下 RESOLVED 评论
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

    ★ 这条与 `work_next` 的派发闸、`projection/snapshot._visibility` 是**同一条规则**:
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

        # ★ 每张卡带上**它自己的项目**(2026-08-06)。
        #   ADR 0087 之后 board 是 `wi_47ea0c61…` 这种不透明 id —— 人和执行体都看不出
        #   这张卡属于哪个项目。runner 因此只能从自己的配置反推,那是**从执行体那边编的**,
        #   板与项目一旦对不上就静默错标,而错标 = **在错的项目目录里改代码**。
        #   项目是卡的属性(卡 → board → WorkItem → project_ref),这里把链条接上。
        #   查不到就**不填**(而不是填一个猜的)——消费方据此 blocked,不硬干。
        by_board = await io(BOARDS.board_projects)
        for card in fresh:
            slug = by_board.get(card.get("board"))
            if not slug and card.get("board") == sc["board"]:
                slug = sc["board"]          # 项目板:板名即项目 slug
            if slug:
                card["project"] = slug

        out = {"project": sc["board"], "via": sc["via"], "board": sc["board"],
               "boards": raw.get("boards") or [],
               # ★ 2026-08-06:回一个 `principal`,让领卡方能显示"我在替谁干活"。
               #   runner 的 `oc run status` 一直在读这个键,而它**从来不存在** ——
               #   那段是死代码,而 `selftest_runner` 因为假 work_next 自己造了这个字段
               #   所以一直绿。**测试形状 ≠ 生产形状**,与本文件自己那次
               #   「每张卡都判无主却全绿」是同一个坑。信封契约现由
               #   `selftest_work_dispatch` 打**真正注册出来的工具**来守。
               #   无身份(私域 stdio)时是 None,不编一个。
               "principal": viewer,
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
                          question: str | None = None, options: list | None = None,
                          kind: str | None = None, source: str | None = None,
                          request_id: str | None = None, resume: dict | None = None,
                          tool_call: dict | None = None,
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
        **格式与状态机在大脑侧只有一份实现(`native/kanban/pending.py`),手不要自己拼 marker。**"""
        sc, err = await scope_visible(io, ctx, project, board, "work_signal")
        if err:
            return err
        asked = None
        if sig == "blocked" and str(question or "").strip():
            # ★ 结构化待人项(ADR 0093/0094 + 2026-08-06 的执行体无关不变式)。
            #   格式与状态机**只在 `native/kanban/pending.py` 有一份实现** ——
            #   手侧不许自己拼 marker,否则手一份、座舱一份,迟早漂。
            #   `resume` 对本层不透明(ACP 的 gateway_run_id/approval_id 之类),原样存。
            req = PENDING.build_request(
                request_id=request_id or f"{task_id}:{run_id}",
                card=task_id, board=sc["board"], run_id=run_id,
                kind=kind or "input", question=question, options=options,
                tool_call=tool_call, source=source or "hand", resume=resume)
            await io(K.comment, task_id, PENDING.request_body(req),
                     board=sc["board"], author="oc-hitl")
            asked = req["request_id"]
            reason = reason or ("hitl:%s:%s" % (req["kind"], req["question"][:180]))
        r = await io(K.signal, task_id, run_id, sig, result=result, summary=summary,
                     reason=reason, board=sc["board"])
        LEASE.release(sc["board"], task_id)   # F2:终态即时释放租约(TTL 只是兜底)
        if asked and isinstance(r, dict):
            r = dict(r)
            r["pending_request_id"] = asked
        return r

    @mcp.tool()
    async def work_pending(project: str | None = None, board: str | None = None,
                           limit: int = 50, ctx: Context | None = None) -> dict:
        """列出**现在等人处理的待人项**(HITL),跨板、只回你自己的、已扣掉答过的。

        这是 `/next` 与 oc-cockpit **共用的同一个读端点** —— 真相源只有一个
        (Hermes Kanban 上的卡与评论),交互触发点有两个(手 / 座舱)。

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
        viewer = PC.current_or(None)
        boards, truncated, dropped = await io(_pickup_boards, sc["board"], viewer)

        visible = await _visible_boards(io, boards, viewer)
        items, cap = [], max(1, min(int(limit or 50), 200))
        for board_name in visible:
            for card in await io(K.blocked_cards, board=board_name):
                comments = await io(K.comments_of, card.get("id"), board=board_name)
                found, _resolved = PENDING.parse(comments)
                # 这张卡当前那次 run 的 id。用它把**陈旧待人项**滤掉,见下。
                obs = await io(K.card_observation, card.get("id"), board=board_name)
                live_run = (obs.get("card") or {}).get("current_run_id") if isinstance(obs, dict) else None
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
        sc, err = await scope_visible(io, ctx, project, board, "work_respond")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_respond")
        comments = await io(K.comments_of, task_id, board=sc["board"])
        found, _resolved = PENDING.parse(comments)
        req = next((i for i in found if str(i.get("request_id")) == str(request_id)), None)
        if req is None:
            # 看不见与不存在给同一个回答 —— 能区分二者本身就是一条信息泄漏。
            return {"error": "no-such-pending-request", "task_id": task_id,
                    "request_id": request_id,
                    "hint": "它可能已被另一个面答过了。用 work_pending 重新取一次当前清单。"}
        bad = PENDING.validate_answer(req, option_id=option_id, text=text)
        if bad:
            return {"error": "invalid-answer", "detail": bad,
                    "kind": req.get("kind"), "options": req.get("options")}
        option = PENDING.pick_option(req, option_id) if option_id else None

        relay = await _resume(io, req, option, text)

        who = PC.current_or(None) or "unknown"
        await io(K.comment, task_id,
                 PENDING.resolved_body({
                     "request_id": req["request_id"], "kind": req.get("kind"),
                     "option_id": option_id, "option_kind": (option or {}).get("kind"),
                     "text": (text or "")[:2000],
                     "by": who, "at": _now_iso(),
                     "relay": relay,
                 }), board=sc["board"], author="oc-hitl")
        # 解阻**永远做** —— 即使 relay 失败:卡留在 blocked 而答复已落,
        # 会让人在两个面上都看到一条"已经答过却还在等你"的鬼项。
        unblocked = await io(K.unblock, task_id, board=sc["board"],
                             reason="hitl.resolved:%s" % req["request_id"])
        return {"ok": True, "request_id": req["request_id"], "kind": req.get("kind"),
                "option_id": option_id, "relayed": relay, "unblocked": unblocked}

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

        visible = await _visible_boards(io, boards, viewer)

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
