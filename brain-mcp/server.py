#!/usr/bin/env python3
"""brain-mcp · MCP server — one-creator's brain, exposed to Claude Code over MCP.

Direction-B realization (ADR 0002): CC is the center; this is the brain offered as
a tool. kanban tools = Zone-0 data ops (no model call); think tools = engine ①
(LKEAP) only, NEVER `claude -p` (③).

PROJECT SCOPING (ADR 0004): "project" is the single scope axis. Every card tool
resolves its target board from the request's project — explicit `project`/`board`
param > MCP roots/list (the dir CC was launched from → git repo root → slug) >
error. roots/list is per-session, so one shared HTTP service scopes N parallel CC
sessions each to its own project. (slug == board name; unknown → auto-provisioned.)

Transport (OC_MCP_TRANSPORT):
  stdio (default) — same-host / selftest.
  http            — streamable-HTTP service for ROAMING CC (Mac / remote Ubuntu).
                    Bound to the Ubuntu Tailscale IP by docker (zero public surface);
                    tailnet membership = auth, no token. NEVER a public domain.
Run (service):  OC_MCP_TRANSPORT=http python /one-creator/brain-mcp/server.py
Wire (once):    claude mcp add --scope user brain-mcp --transport http \
                    http://<UBUNTU_TS_IP>:8930/mcp
                then just `cd <project> && claude` — project is auto-detected.
"""
import asyncio
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local import
import kanban_tools as K  # noqa: E402
import memory_tools as M  # noqa: E402
import team_tools as TEAM  # noqa: E402
import notebook_tools as NB  # noqa: E402
import project as P  # noqa: E402
import housekeeping as HK  # noqa: E402  (ADR 0009: deterministic reclaim/promote — NO orchestration)
import persona as PERSONA  # noqa: E402  (ADR 0011: hand 面失明 — orchestrator-only tools gated)
import think_tools as T  # noqa: E402  (ADR 0020: ①推理草拆,写 NOTHING — plan_request 的预览引擎)
import plan_tools as PLAN  # noqa: E402  (ADR 0020: 审过的计划→原生结构落卡,带 dispatcher+HITL 安全外壳)
import reflux as REFLUX  # noqa: E402  (ADR 0021: 学习回流回脑 — deposit 可移植持久化 / replay 注入 primary turn)

from mcp.server.fastmcp import FastMCP, Context  # noqa: E402

_TRANSPORT = os.environ.get("OC_MCP_TRANSPORT", "stdio").lower()
_HOST = os.environ.get("OC_MCP_HOST", "127.0.0.1")
_PORT = int(os.environ.get("OC_MCP_PORT", "8930"))

# ── BUG-6 fix: offload blocking Zone-0 data ops off the single asyncio event loop ──
# FastMCP runs `async def` tools ON the event loop. A handler that blocks there
# (a SQLite write waiting on a board-db lock up to busy_timeout, slow file/HTTP I/O)
# head-of-line-blocks the WHOLE MCP server → unrelated concurrent calls hang too.
# `_io` runs the blocking sync call in a worker thread (loop stays responsive) and
# retries transient `database is locked` (pairs with a shorter busy_timeout, T1).
async def _io(fn, *args, **kwargs):
    last=None
    for attempt in range(3):
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        except sqlite3.OperationalError as e:  # noqa: PERF203
            last=e
            if "database is locked" in str(e).lower() and attempt < 2:
                await asyncio.sleep(0.2*(attempt+1))
                continue
            raise
    raise last


mcp = FastMCP("brain-mcp", host=_HOST, port=_PORT)


# ── kanban tools — Zone 0, PROJECT-SCOPED (board resolved per request, ADR 0004) ──
# Each card tool resolves its board from project context: pass nothing and your
# client's roots (CC launch dir) decides; pass project="name" to override (Codex).

@mcp.tool()
async def kanban_list_ready(project: str | None = None, board: str | None = None,
                            assignee: str | None = None, limit: int = 20,
                            ctx: Context | None = None) -> dict:
    """List READY cards (the work queue) for THIS project. Project is auto-detected
    from your client's working directory (CC), or pass project="name" to override."""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("kanban_list_ready")
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **(await _io(K.list_ready, board=sc["board"], assignee=assignee, limit=limit))}


@mcp.tool()
async def kanban_list(status: str | None = None, project: str | None = None,
                      board: str | None = None, assignee: str | None = None,
                      limit: int = 50, ctx: Context | None = None) -> dict:
    """List THIS project's cards by STATUS (ready/blocked/running/done/triage; None=all).
    See blocked/in-progress here. Project auto-detected, or pass project="name"."""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("kanban_list")
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **(await _io(K.list_cards, status=status, board=sc["board"], assignee=assignee, limit=limit))}


@mcp.tool()
def kanban_boards() -> dict:
    """List ALL kanban boards (= projects) and which one is current. Not project-scoped;
    use it to see/choose a project before working its cards."""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("kanban_boards")
    return K.boards()


@mcp.tool()
async def kanban_get(task_id: str, project: str | None = None,
                     board: str | None = None, ctx: Context | None = None) -> dict:
    """Read a card's FULL native worker context (``context`` field = title/body/prior-attempts/
    parent-handoff/role-history/comments — identical to what a native LLM worker gets) plus
    structured fields + attachment list. Read before acting. Project auto-detected, or pass project."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.get, task_id, board=sc["board"])


@mcp.tool()
async def kanban_attachment_get(task_id: str, filename: str, project: str | None = None,
                                board: str | None = None, ctx: Context | None = None) -> dict:
    """Fetch one attachment's CONTENT for a card (text→utf-8, binary→base64). Use this when
    ``kanban_get``'s attachment list shows a file you need: a REMOTE hand can't read the
    brain-host stored_path, so brain-mcp reads the blob and streams it over MCP. 2 MB cap."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.attachment_get, task_id, filename, board=sc["board"])


@mcp.tool()
async def kanban_claim(task_id: str, project: str | None = None,
                       board: str | None = None, claimer: str = "claude-code",
                       ctx: Context | None = None) -> dict:
    """Atomically take a READY card (ready->running) so you own it before working. Returns
    **run_id** — carry it as expected_run_id in kanban_complete/report and poll kanban_check,
    so if the card is cancelled/re-planned mid-flight your completion bounces (ADR 0010)."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.claim, task_id, board=sc["board"], claimer=claimer)


@mcp.tool()
async def kanban_cancel(task_id: str, project: str | None = None,
                        board: str | None = None, ctx: Context | None = None) -> dict:
    """Cancel/supersede a card (-> archived) — the BOARD half of the async-hand cancel channel
    (ADR 0010). Closes its run, so an in-flight hand's late completion bounces off the run-id
    guard; dependents recompute. NOTE: does NOT kill a remote hand's process — the hand stops
    itself by polling kanban_check. (撤销在飞的活=archive;一致由 run-id 守卫保证。)"""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("kanban_cancel")
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.cancel, task_id, board=sc["board"])


@mcp.tool()
async def kanban_check(task_id: str, run_id: int, project: str | None = None,
                       board: str | None = None, ctx: Context | None = None) -> dict:
    """As a working hand, poll whether YOUR run is still alive — the HAND half of the cancel
    channel (ADR 0010). Call at your inner-loop checkpoints; alive=False ⇒ your run was
    superseded (cancelled/re-planned) ⇒ STOP (your completion would bounce anyway)."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.check_run, task_id, run_id, board=sc["board"])


@mcp.tool()
async def signal(task_id: str, run_id: int, sig: str, result: str | None = None,
                 reason: str | None = None, project: str | None = None,
                 board: str | None = None, ctx: Context | None = None) -> dict:
    """As an external hand, SIGNAL the bridge worker that you finished THIS run (ADR bridge):
    sig='done'(+result) / 'blocked'(+reason) / 'failed'(+reason). The bridge (which owns the card's
    native run) then does the native completion — **you don't write card status yourself**. Pass
    run_id from kanban_claim; poll kanban_check(run_id) meanwhile to know if you were cancelled."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.signal, task_id, run_id, sig, result=result, reason=reason, board=sc["board"])


@mcp.tool()
async def awaiting_hand(project: str | None = None, board: str | None = None,
                        ctx: Context | None = None) -> dict:
    """As an external hand, PICK UP work (ADR bridge handoff): lists cards awaiting an external hand
    + their run_id. These are claimed by a bridge (status=running), so they're NOT in my_work's
    ready queue — take one, do it in interactive ②, poll kanban_check(run_id) for cancel, and
    signal(run_id, 'done', result) when finished. You do NOT claim (the bridge owns the run)."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"], **(await _io(K.awaiting_hand, board=sc["board"]))}


@mcp.tool()
async def kanban_comment(task_id: str, body: str, project: str | None = None,
                         board: str | None = None, author: str = "claude-code",
                         ctx: Context | None = None) -> dict:
    """Append a progress / decision note to a card (audit trail)."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.comment, task_id, body, board=sc["board"], author=author)


@mcp.tool()
async def kanban_complete(task_id: str, result: str, summary: str | None = None,
                          expected_run_id: int | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
    """Finish a card (->done) and record the result (e.g. 'PR #123: …'). Pass expected_run_id
    (from kanban_claim) so a superseded run's completion is atomically rejected — if you got
    cancelled/re-planned mid-flight, returns {stale:true} and writes nothing (ADR 0010)."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.complete, task_id, result, summary=summary,
                     expected_run_id=expected_run_id, board=sc["board"])


@mcp.tool()
async def kanban_block(task_id: str, reason: str, project: str | None = None,
                       board: str | None = None, ctx: Context | None = None) -> dict:
    """Block a card (->blocked) at a HITL gate / irreversible action / uncertainty.
    Stops the card and surfaces it for the founder to decide."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(K.block, task_id, reason, board=sc["board"])


# ── team tools — OC's org layer (team/), Zone 0 (ADR 0005) ──
# CC consumes these before acting: 派给谁(roster). CC doesn't own team.
# 治理(7 硬门)不在这里:ADR 0016 降为 SOUL 指令 + 原生 CC permission(projector 生成;当前策略=全 bypass)+ approvals.mode。

@mcp.tool()
def roster_query(role: str | None = None, capability: str | None = None,
                 division: str | None = None, tier: str | None = None) -> dict:
    """Who can do what (roster, 23 roles × 11 divisions). role=exact name → full record;
    else filter by capability (keyword) / division / tier; nothing → list all. Use this
    to pick who a task belongs to."""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("roster_query")
    return TEAM.roster_query(role=role, capability=capability, division=division, tier=tier)


@mcp.tool()
def team_manifest() -> dict:
    """DISCOVER the whole super-team (ADR 0007 发现面投影):roles, executors (=座位:角色 hand 落于此,
    人驱动经 bridge 执行), tool (invoke:tool, MCP/CLI). 下游工具一插就调它,看 OC 的
    super-team 能做什么、怎么获取。派生自 team/{roster,engines,tools}.yaml。
    注(ADR 0014):"executor=同级 peer 经 MCP-pull / 外部 A2A agent"框架已随 ADR 0009 转向作废。"""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("team_manifest")
    return TEAM.team_manifest()


# ── ADR 0020 · 交互面落手:手发起规划的意图通道 + 大脑决策信息咨询面 ──────────────────
# 手(CC,在 ② 强模型里跟创始人对话)是主座舱:发起目标 → 出 DAG 草案(写 NOTHING)→ 创始人在
# CC 里审(审批在手里)→ plan_commit 由大脑作为 board 控制结构的单写者落卡(ADR 0008/0009 不破)。
# consult = 大脑只提供决策信息(派给谁/撞不撞门/有无缺口),手不开 webui 也能问。

@mcp.tool()
async def plan_request(goal: str, context: str | None = None,
                       project: str | None = None, board: str | None = None,
                       ctx: Context | None = None) -> dict:
    """请大脑把一个目标草拆成有依赖的子任务 DAG —— **纯推理(引擎①),写 NOTHING**(不碰 board)。
    返回的草案给你(手)在 CC 里渲染、和创始人一起审/改(审批在手里);定稿后把 subtasks 交给
    plan_commit 落卡(单写者)。一次性:不满意就改 goal/context 重调。HITL 硬门子任务会被标出。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    d = T.decompose_goal(goal, context=context, roles=TEAM.roster_role_names() or None)
    if "error" in d:
        return {"project": sc["board"], **d}
    return {
        "project": sc["board"],
        "goal": d.get("goal"),
        "subtasks": d.get("subtasks", []),
        "count": d.get("count", 0),
        "next": "审/改这些 subtasks 后,调 plan_commit(subtasks=…, goal=…) 落卡(commit 归座舱面)。",
        "note": "草案而已:board 上还没有任何卡(写 NOTHING)。subtasks 的 depends_on 是 1-based seq。",
    }


@mcp.tool()
async def plan_commit(subtasks: list[dict], goal: str | None = None,
                      root_assignee: str | None = None,
                      project: str | None = None, board: str | None = None,
                      allow_live_dispatcher: bool = False,
                      ctx: Context | None = None) -> dict:
    """把**审过定稿**的计划落成看板卡(大脑作为 board 控制结构的单写者;ADR 0008/0009)。subtasks=
    [{title, body?, assignee?, depends_on?(0-based 下标)}]。带安全外壳:dispatch_in_gateway=true 时拒
    (自动派发下铺卡=自动 spawn)、撞 HITL 硬门的卡自动 sticky-block 等创始人 YES。**只 founder 座舱面
    (orchestrator)可调** —— 落卡是控制动作,打工手只能 plan_request 出草案,不能 commit。
    allow_live_dispatcher=True:承担"活跃 dispatcher 下铺卡=自动 spawn"的风险显式越过该门
    (拒绝信息里指的就是这个开关;orchestrator-only)。"""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("plan_commit")
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **(await _io(PLAN.stage_plan, subtasks, goal=goal, board=sc["board"],
                                 root_assignee=root_assignee,
                                 allow_live_dispatcher=allow_live_dispatcher))}


@mcp.tool()
def consult(question: str) -> dict:
    """问大脑要决策信息(ADR 0020,只读不落卡):给一句意图,返回候选角色(派给谁)、是否撞 7 硬门、
    及能力缺口提示。不开 webui 也能在 CC 里问"谁该干 / 撞不撞门 / 有没有这个能力"。真要把活落成卡走
    plan_request→(审)→plan_commit。"""
    return TEAM.consult(question)


# ── ADR 0021 · 学习面回流回脑:嘴在手上时,把学习闭合回脑(可移植),不锁进 CC 本地 ──────────
# 手(CC)是主座舱,但 Hermes 的核心价值=「从交互里学习」的闭环只被人↔Hermes 主交互轮喂。
# reflux_deposit = 确定性回流(手写进可移植项目记忆);reflux_replay = 把每周摘要注入 primary turn
# 喂活大脑原生闭环(记忆 nudge + background_review)。两条都是 ADR 0020 的对偶:0020 闭合发起,0021 闭合学习。

@mcp.tool()
async def reflux_deposit(content: str, title: str | None = None,
                         project: str | None = None, board: str | None = None,
                         ctx: Context | None = None) -> dict:
    """把一条「会改变未来跨任务决策」的高价值学习**回流回脑**(ADR 0021):写进**可移植**的项目记忆
    (`hermes-home/projects/<slug>/memory.md`,git 备份)并排进每周回放摘要。**会话末用它**——别让你这段
    交互学到的东西锁死在 CC 本地 `~/.claude`(=撞使命「不锁死」)。只上浮结论,细节留原处(联邦记忆)。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], **(await _io(REFLUX.deposit, content, slug=sc["board"], title=title))}


@mcp.tool()
def reflux_replay(dry_run: bool = False) -> dict:
    """把本周「待回放」摘要当一条 *primary*(memory-enabled,`skip_memory=False`)turn 注入 Hermes
    (ADR 0021),喂活大脑原生学习闭环(记忆 nudge + background_review + 日后 Honcho 用户模型)。
    通常由外部 cron 周期跑(`team/scripts/oc-weekly-reflect.sh`);此处供 founder 座舱**手动触发**。
    `dry_run` 只构造请求不发。**只编排面**(触发 LLM 轮=有成本的控制动作,thin 手不可)。"""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("reflux_replay")
    return REFLUX.replay(dry_run=dry_run)


# ── my_work:人挑卡的只读查询。一个人驱动手(CC/Codex)按自己 hand 看 OC 这个项目派给它的卡。
# 编排(派活/路由/拆卡)归 Hermes 一个脑(ADR 0009);手只挑+做+report,不自己 delegate。
# 注(ADR 0014):这不是"自治 peer 从队列拉活"——执行由人触发、经 bridge 撑住 run(ADR 0009/0010)。

@mcp.tool()
async def my_work(executor: str, status: str = "ready", project: str | None = None,
                  board: str | None = None, ctx: Context | None = None) -> dict:
    """As a human-driven hand (you = 'claude-code' / 'codex' / …), LIST THIS project's cards routed
    to you — cards whose assignee-role has hand==executor. 只读查询,帮你挑出'自己的活';认领/执行
    走 kanban_claim + bridge(ADR 0009/0010),不是自治拉取。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    roles = TEAM.roles_for_executor(executor)
    return {"project": sc["board"], "executor": executor,
            **K.list_for_roles(roles, status=status, board=sc["board"])}


# ── 手→board 反馈(ADR 0008 outbox)+ 确定性 housekeeping(ADR 0009)──────────────────
# 手(内环)做一张卡时只写"关于自己的事实"经 report 投 outbox(run-scoped, ADR 0010);**编排**
# (路由 discovery、re-plan)归 Hermes chat 读 board 后决定——不再有 headless 外环消费。
# kanban_sweep = 退役 reconcile 后只剩的确定性杂活(reclaim+promote,零编排零 spawn)。

@mcp.tool()
async def report(card: str, kind: str, need: str | None = None, crosses: str | None = None,
                 suggest_role: str | None = None, target_project: str | None = None,
                 body: str | None = None, by: str = "claude-code", run_id: int | None = None,
                 project: str | None = None, board: str | None = None,
                 ctx: Context | None = None) -> dict:
    """内环 OUTBOX 上报(ADR 0008 表 A)。你在做一张卡(内环),只写"关于这张卡自己的事实";Hermes 读
    board/events 后决定怎么编排。规则:撞 7 硬门→永远 HITL(kanban_block);crosses=none(本卡 scope 内)
    →留内环、别上报、直接做;crosses≥role/project→report kind='discovery' 带 suggest_role/target_project
    (供 Hermes 路由);done/fail/blocked=自陈事件。run_id 传 claim 拿到的值(run-scoped, ADR 0010)。
    **内环永不改 board 结构**——只投事件。kind ∈ {status,done,fail,blocked,discovery,gate}。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    payload = {}
    if need:
        payload["need"] = need
    if body:
        payload["body"] = body
    idem = f"{card}:discovery:{(need or '')[:80]}" if kind == "discovery" else None
    return await _io(K.emit_event, card, kind, payload=payload, by=by, crosses=crosses,
                        suggest_role=suggest_role, target_project=target_project,
                        idempotency_key=idem, run_id=run_id, board=sc["board"])


@mcp.tool()
async def kanban_sweep(project: str | None = None, board: str | None = None,
                       ctx: Context | None = None) -> dict:
    """确定性 housekeeping(ADR 0009,退役 reconcile 后只剩这点):reclaim 崩溃/超时的 running 卡 +
    promote 依赖就绪的 todo。**零编排、零 spawn**——discovery 路由/re-plan 归 Hermes chat。可由 Hermes
    调用,或 housekeeping_tick.py(cron)在 idle 时跑。注:普通完成链 complete_task 已自动 promote。"""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("kanban_sweep")
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"], **(await _io(HK.sweep, board=sc["board"]))}


@mcp.tool()
async def kanban_digest(since_event_id: int = 0, project: str | None = None,
                        board: str | None = None, ctx: Context | None = None) -> dict:
    """Per-turn board refresh (ADR 0009):一次拿"当前态(running/ready/blocked)+ 自上次的变化
    (completed/discovery/blocked/fail/gate)+ 可直接注入的 text"。Hermes 在对话里调它**每轮从
    board 刷新**(别信对话记忆里的旧看板);CC 也可在 session 开头调它做 surfacing。传上次的
    cursor 增量看变化。这是拉式闭环的内容(零 hermes 改);不在场的主动推送另需 notifier(延后)。"""
    if not PERSONA.is_orchestrator():
        return PERSONA.denied("kanban_digest")
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **K.board_digest(board=sc["board"], since_event_id=since_event_id)}


# ── notebook tools — OC's knowledge base (notebook/), Zone 0 — 多源吸收的召回面 ──

@mcp.tool()
def notebook_search(query: str) -> dict:
    """Search OC's knowledge notebook (plain-md knowledge base) for `query`. Use to
    recall distilled knowledge/lessons you've accumulated, across all projects."""
    return NB.search(query)


@mcp.tool()
def notebook_read(path: str) -> dict:
    """Read one notebook md by relative path (from notebook_search hits)."""
    return NB.read(path)


# ── slice 2 · memory tools — OC's personal-context layer (ADR 0005), Zone 0 ──────
# Federation: GLOBAL (你是谁/偏好/跨项目约定; MEMORY.md/USER.md read-only + global-notes
# inbox) + PER-PROJECT (this project's accumulated notes, slug-keyed via ADR 0004).
# This is how OC "维护你整个上下文" — pluggable into any tool, accumulating across all.

@mcp.tool()
async def memory_search(query: str, scope: str = "auto", project: str | None = None,
                        board: str | None = None, ctx: Context | None = None) -> dict:
    """RECALL from your personal memory: global (你是谁/偏好/跨项目约定) + THIS project's
    accumulated notes. scope: auto (both) / global / project. Project auto-detected
    from your working dir (roots), or pass project=. Use this before deciding/acting."""
    slug = None
    if scope in ("auto", "project"):
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc and scope == "project":
            return sc
        slug = sc.get("board")
    return await _io(M.search, query, scope=scope, slug=slug)


@mcp.tool()
async def memory_read(scope: str = "auto", project: str | None = None,
                      board: str | None = None, ctx: Context | None = None) -> dict:
    """Read your memory content. scope: auto (global + this project) / global / project.
    Use to load context at the start of work. Project auto-detected, or pass project=."""
    slug = None
    if scope in ("auto", "project"):
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc and scope == "project":
            return sc
        slug = sc.get("board")
    return await _io(M.read, scope=scope, slug=slug)


@mcp.tool()
async def memory_write(content: str, scope: str = "project", title: str | None = None,
                       project: str | None = None, board: str | None = None,
                       ctx: Context | None = None) -> dict:
    """SAVE a note to your personal memory (accumulate experience). scope: project
    (default — THIS project's namespace) or global (cross-project accumulation file).
    NEVER writes the curated MEMORY.md/USER.md (promotion there stays deliberate)."""
    if scope == "global":
        return await _io(M.write, content, scope="global", title=title)
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(M.write, content, scope="project", slug=sc["board"], title=title)


@mcp.tool()
async def memory_list(project: str | None = None, board: str | None = None,
                      ctx: Context | None = None) -> dict:
    """List what's in your memory: global files + every per-project namespace, and
    which project is current. Use to see what OC remembers."""
    sc = await P.resolve(ctx, project=project, board=board)
    return await _io(M.list_, slug=sc.get("board"))


@mcp.tool()
async def memory_ingest_adr(markdown: str, project: str | None = None,
                            board: str | None = None, ctx: Context | None = None) -> dict:
    """Ingest ONE ADR's markdown into THIS project's memory (append a compact summary so
    OC recalls the decision even without the repo checked out — ADR 0005 多源吸收).
    Read a docs/adr/*.md file's content and pass it here; call once per ADR."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return await _io(M.ingest_adr, markdown, slug=sc["board"])


if __name__ == "__main__":
    if _TRANSPORT == "http":
        mcp.run(transport="streamable-http")   # 服务:漫游 CC 经 tailnet 连
    else:
        mcp.run()                              # stdio:同机 / selftest
