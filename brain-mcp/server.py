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
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local import
import kanban_tools as K  # noqa: E402
import think_tools as T  # noqa: E402
import memory_tools as M  # noqa: E402
import team_tools as TEAM  # noqa: E402
import notebook_tools as NB  # noqa: E402
import project as P  # noqa: E402
import plan_tools as PLAN  # noqa: E402  (#1 leverage loop: prepare-only staging)
import reconcile_tools as RECON  # noqa: E402  (ADR 0008: OUTER loop — re-derive, never spawn)

from mcp.server.fastmcp import FastMCP, Context  # noqa: E402

_TRANSPORT = os.environ.get("OC_MCP_TRANSPORT", "stdio").lower()
_HOST = os.environ.get("OC_MCP_HOST", "127.0.0.1")
_PORT = int(os.environ.get("OC_MCP_PORT", "8930"))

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
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **K.list_ready(board=sc["board"], assignee=assignee, limit=limit)}


@mcp.tool()
async def kanban_list(status: str | None = None, project: str | None = None,
                      board: str | None = None, assignee: str | None = None,
                      limit: int = 50, ctx: Context | None = None) -> dict:
    """List THIS project's cards by STATUS (ready/blocked/running/done/triage; None=all).
    See blocked/in-progress here. Project auto-detected, or pass project="name"."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **K.list_cards(status=status, board=sc["board"], assignee=assignee, limit=limit)}


@mcp.tool()
def kanban_boards() -> dict:
    """List ALL kanban boards (= projects) and which one is current. Not project-scoped;
    use it to see/choose a project before working its cards."""
    return K.boards()


@mcp.tool()
async def kanban_get(task_id: str, project: str | None = None,
                     board: str | None = None, ctx: Context | None = None) -> dict:
    """Read a card's full detail (body, assignee, status, parent results, comments)
    in THIS project. Read before acting. Project auto-detected, or pass project."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return K.get(task_id, board=sc["board"])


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
    return K.claim(task_id, board=sc["board"], claimer=claimer)


@mcp.tool()
async def kanban_cancel(task_id: str, project: str | None = None,
                        board: str | None = None, ctx: Context | None = None) -> dict:
    """Cancel/supersede a card (-> archived) — the BOARD half of the async-hand cancel channel
    (ADR 0010). Closes its run, so an in-flight hand's late completion bounces off the run-id
    guard; dependents recompute. NOTE: does NOT kill a remote hand's process — the hand stops
    itself by polling kanban_check. (撤销在飞的活=archive;一致由 run-id 守卫保证。)"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return K.cancel(task_id, board=sc["board"])


@mcp.tool()
async def kanban_check(task_id: str, run_id: int, project: str | None = None,
                       board: str | None = None, ctx: Context | None = None) -> dict:
    """As a working hand, poll whether YOUR run is still alive — the HAND half of the cancel
    channel (ADR 0010). Call at your inner-loop checkpoints; alive=False ⇒ your run was
    superseded (cancelled/re-planned) ⇒ STOP (your completion would bounce anyway)."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return K.check_run(task_id, run_id, board=sc["board"])


@mcp.tool()
async def kanban_comment(task_id: str, body: str, project: str | None = None,
                         board: str | None = None, author: str = "claude-code",
                         ctx: Context | None = None) -> dict:
    """Append a progress / decision note to a card (audit trail)."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return K.comment(task_id, body, board=sc["board"], author=author)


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
    res = K.complete(task_id, result, summary=summary,
                     expected_run_id=expected_run_id, board=sc["board"])
    if res.get("ok"):  # 发条 A:完成后顺手外环兜底(消费/promote);过期完成不触发
        res["reconciled"] = RECON.pulse(board=sc["board"])
    return res


@mcp.tool()
async def kanban_block(task_id: str, reason: str, project: str | None = None,
                       board: str | None = None, ctx: Context | None = None) -> dict:
    """Block a card (->blocked) at a HITL gate / irreversible action / uncertainty.
    Stops the card and surfaces it for the founder to decide."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return K.block(task_id, reason, board=sc["board"])


# ── slice 3 · think tools — reasoning on engine ① (LKEAP), NEVER Anthropic/③ ──
# PURE reasoning: return a plan/decision, write nothing. Project-agnostic (hand the
# output to the kanban_* tools above to stage cards). (ADR 0002 slice 3.)

@mcp.tool()
def think_decompose_goal(goal: str, context: str | None = None,
                         roles: list[str] | None = None,
                         max_subtasks: int = 8) -> dict:
    """Break a high-level GOAL into ordered, dependency-aware subtasks, reasoning on
    the brain's cheap engine ① (LKEAP), not Anthropic. Returns a plan (seq, title,
    rationale, role, depends_on, hitl_gate, acceptance); writes nothing. Use this to
    pre-chew a goal, then create cards with kanban_* from the returned subtasks."""
    return T.decompose_goal(goal, context=context, roles=roles, max_subtasks=max_subtasks)


@mcp.tool()
def think_route_task(title: str, body: str | None = None,
                     roles: list[str] | None = None) -> dict:
    """Route a task to the best role + recommend execution engine + flag HITL,
    reasoning on engine ① (LKEAP). Routes over the REAL roster (23×11) unless `roles`
    given. Engine rec follows ADR 0002: think→①, execute→② interactive CC, ③ avoided."""
    if roles is None:
        roles = TEAM.roster_role_names() or None
    r = T.route_task({"title": title, "body": body or ""}, roles=roles)
    role = r.get("assignee_role") if isinstance(r, dict) else None
    if role:
        r["executor"] = TEAM.role_executor(role)   # ADR 0007 多脑:role.hand = 哪个执行器
    return r


# ── slice 4 · team tools — OC's org/governance layer (team/), Zone 0 (ADR 0005) ──
# CC consumes these before acting: 派给谁(roster)/ 该不该停(7 硬门). CC doesn't own team.

@mcp.tool()
def roster_query(role: str | None = None, capability: str | None = None,
                 division: str | None = None, tier: str | None = None) -> dict:
    """Who can do what (roster, 23 roles × 11 divisions). role=exact name → full record;
    else filter by capability (keyword) / division / tier; nothing → list all. Use this
    to pick who a task belongs to."""
    return TEAM.roster_query(role=role, capability=capability, division=division, tier=tier)


@mcp.tool()
def governance_check(action: str) -> dict:
    """Does ACTION trip one of the 7 permanent HITL hard gates (merge/push, delete data,
    spend, external-send, credential change, legal/ethnic-language, modify running stack)?
    Rule-based safety net (complements your judgment, not replaces it). If blocked=true,
    you MUST kanban_block the card and ask the founder — never auto-execute (ADR 0002)."""
    return TEAM.governance_check(action)


@mcp.tool()
def team_manifest() -> dict:
    """DISCOVER the whole super-team (ADR 0007 发现面投影):roles, executors (invoke:agent,
    自有 CC/Codex 经 MCP-pull), tool-hands (invoke:tool, MCP/CLI), external agents
    (invoke:agent, A2A — reserved), governance. 下游工具一插就调它,看 OC 的 super-team
    能做什么、怎么获取。派生自 team/{roster,engines,toolhands}.yaml。"""
    return TEAM.team_manifest()


# ── ADR 0007 · 多脑协调(CC/Codex 同级,经 MCP + 共享 kanban 队列)──────────────────
# CC 撞到该交给别的执行器的活 → delegate 路由+落卡(assignee=role,role.hand=执行器);
# 每个执行器(CC/Codex)经 my_work 按自己 hand 拉卡、做完 kanban_complete 回写。Zone 0。

@mcp.tool()
async def delegate(title: str, body: str | None = None, assignee: str | None = None,
                   project: str | None = None, board: str | None = None,
                   ctx: Context | None = None) -> dict:
    """Delegate a task to the super-team (ADR 0007 链接者). Pass assignee=role to target a
    role, or omit to auto-route on engine ① over the real roster. Stages a card via plan's
    PREPARE-ONLY shell (ADR 0002: dispatcher guard + HITL sticky-block; NEVER executes/
    spawns). assignee=role; role.hand = which executor pulls it (CC/Codex) via my_work."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    gov = TEAM.governance_check(f"{title} {body or ''}")
    role, routed = assignee, None
    if not role:
        routed = T.route_task({"title": title, "body": body or ""},
                              roles=TEAM.roster_role_names() or None)
        role = routed.get("assignee_role") if isinstance(routed, dict) else None
    if not role:
        return {"error": "无法确定 assignee:传 assignee=role,或①路由失败", "routed": routed}
    executor = TEAM.role_executor(role)
    # ★ 经 plan 的 prepare-only 安全外壳落卡(ADR 0002):dispatcher 硬门(自动派发开着会拒绝)
    #   + 撞 7 硬门的卡 sticky-block + 永不执行/spawn。delegate 只挂卡,不自己跑。
    staged = PLAN.stage_plan([{"title": title, "body": body, "assignee": role}],
                             goal=title, board=sc["board"])
    refused = bool(staged.get("refused"))
    return {"project": sc["board"], "role": role, "executor": executor,
            "governance": {"blocked": gov.get("blocked"), "gates": gov.get("gates")},
            "routed": routed, "staged": staged,
            "next": ("⚠️ kanban.dispatch_in_gateway=true(自动派发开着)→ 被硬门拒绝铺卡(见 "
                     "staged.decision):先关自动派发,或承担风险。" if refused else
                     f"卡已铺(prepare-only,delegate 不执行);执行器 '{executor}' 经 "
                     f"my_work(executor='{executor}') 拉取后在交互式 ② 里做。"
                     + ("撞硬门已 sticky-block,先问创始人 YES。" if gov.get("blocked") else ""))}


@mcp.tool()
async def my_work(executor: str, status: str = "ready", project: str | None = None,
                  board: str | None = None, ctx: Context | None = None) -> dict:
    """As an EXECUTOR (you = 'claude-code' / 'codex' / …), pull THIS project's cards routed
    to you — cards whose assignee-role has hand==executor (ADR 0007 多脑). 这就是 CC 与 Codex
    同级的方式:都经 MCP 从 OC 的共享队列拉自己的活。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    roles = TEAM.roles_for_executor(executor)
    return {"project": sc["board"], "executor": executor,
            **K.list_for_roles(roles, status=status, board=sc["board"])}


# ── #1 杠杆环 · prepare-only 落卡(ADR 0006)— 两入口、一函数,PROJECT-SCOPED ────────
# 把目标铺成被审过的看板卡(不执行)。在场入口=plan_stage(你用 CC/Opus 现场拆好→落卡,不绕①);
# 离场入口=plan_prepare_goal(让便宜①无人值守预备菜)。都带安全外壳:dispatcher 硬门(自动驾驶开着会
# 拒绝)+ 撞 7 硬门的卡 sticky-block + 只动本 project 的卡 + 永不 spawn。执行回流靠 kanban_* 边做边写。

@mcp.tool()
async def plan_stage(subtasks: list[dict], goal: str | None = None,
                     project: str | None = None, board: str | None = None,
                     ctx: Context | None = None) -> dict:
    """在场入口:你已用 CC(Opus,走 Max)把目标拆好,把 subtasks 落成本 project 的看板卡(**不绕①**)。
    Each subtask: {title, body?, assignee?, depends_on?(0-based indices)}. Prepare-only:永不执行;
    撞 7 硬门的卡自动 sticky-block 等你 YES。撞 dispatcher 自动驾驶会拒绝(见返回的 decision)。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **PLAN.stage_plan(subtasks, goal=goal, board=sc["board"])}


@mcp.tool()
async def plan_prepare_goal(goal: str, context: str | None = None,
                            project: str | None = None, board: str | None = None,
                            ctx: Context | None = None) -> dict:
    """离场入口:让便宜的①把目标拆成本 project 的看板卡(无人值守预备菜)。在场请改用 plan_stage(走你
    的 Opus,质量更高)。Prepare-only + dispatcher 硬门(自动驾驶开着会拒绝并交出决策)。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **PLAN.prepare_goal(goal, context=context, board=sc["board"])}


# ── 内外双环(ADR 0008)· 内环 report(outbox)+ 外环 reconcile(只读重导,永不 spawn)──────
# 内环=单任务 ReAct(你在做一张卡)只写"关于自己的事实"经 report 投 outbox;外环=OC 单写者的
# reconcile tick 消费 outbox + 重导兜底(reclaim 崩溃卡 + 周期 promote;关掉自动派发后无人做的那块)。
# 边界契约见 docs/inner-outer-loop-contract.md(表 A/表 B)。

@mcp.tool()
async def report(card: str, kind: str, need: str | None = None, crosses: str | None = None,
                 suggest_role: str | None = None, target_project: str | None = None,
                 body: str | None = None, by: str = "claude-code", run_id: int | None = None,
                 project: str | None = None, board: str | None = None,
                 ctx: Context | None = None) -> dict:
    """内环 OUTBOX 上报(ADR 0008 表 A)。你在做一张卡(内环),只写"关于这张卡自己的事实",外环
    reconcile 消费。规则:撞 7 硬门→永远 HITL(kanban_block);crosses=none(本卡 scope 内)→留内环、
    别上报、直接做;crosses≥role(需别的角色/手)或 project(跨项目)→report kind='discovery' 带
    suggest_role/target_project;done/fail/blocked=自陈事件。**内环永不改 board 结构**——只投事件。
    kind ∈ {status,done,fail,blocked,discovery,gate}。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    payload = {}
    if need:
        payload["need"] = need
    if body:
        payload["body"] = body
    idem = f"{card}:discovery:{(need or '')[:80]}" if kind == "discovery" else None
    res = K.emit_event(card, kind, payload=payload, by=by, crosses=crosses,
                       suggest_role=suggest_role, target_project=target_project,
                       idempotency_key=idem, run_id=run_id, board=sc["board"])
    if res.get("ok"):  # 发条 A:报完 outbox 顺手外环消费(discovery 即时落卡,零延迟)
        res["reconciled"] = RECON.pulse(board=sc["board"])
    return res


@mcp.tool()
async def reconcile(since_event_id: int = 0, project: str | None = None,
                    board: str | None = None, ctx: Context | None = None) -> dict:
    """外环 reconcile tick(ADR 0008,OC 单写者):只读重导 + 消费 outbox = 老 dispatcher 减 spawn。
    ① 重导兜底(关掉 dispatch_in_gateway 后无人做的那块):reclaim 崩溃/超时的 running 卡 + 周期性
    recompute promote(注:普通完成链 complete_task 已会 promote,这里兜崩溃 reclaim 与非完成路径);
    ② 按表 B 消费 discovery(role/project→落卡;无 suggest_role→needs_routing)。**永不 spawn**——执行
    靠 CC/Codex 用 my_work 拉 ready 卡。needs_routing 由交互式 Opus 定 role → route_decision 写回。
    幂等:可重复跑同一窗口(discovery 落卡按 event id 去重)。传上次返回的 cursor 增量消费。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"], "via": sc["via"],
            **RECON.reconcile(board=sc["board"], since_event_id=since_event_id)}


@mcp.tool()
async def route_decision(title: str, role: str, body: str | None = None,
                         idem_key: str | None = None, project: str | None = None,
                         board: str | None = None, ctx: Context | None = None) -> dict:
    """Opus-oracle 写回(ADR 0008):reconcile 的 needs_routing 你(交互式 Opus)定了 role,OC(单写者)
    据此落卡 + HITL 硬门。你只给裁决、不碰 board(借脑不交环)。idem_key 传 reconcile 给的同值→幂等。"""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return {"project": sc["board"],
            **RECON.route_decision(title=title, role=role, body=body,
                                   idem_key=idem_key, board=sc["board"])}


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
    return M.search(query, scope=scope, slug=slug)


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
    return M.read(scope=scope, slug=slug)


@mcp.tool()
async def memory_write(content: str, scope: str = "project", title: str | None = None,
                       project: str | None = None, board: str | None = None,
                       ctx: Context | None = None) -> dict:
    """SAVE a note to your personal memory (accumulate experience). scope: project
    (default — THIS project's namespace) or global (cross-project accumulation file).
    NEVER writes the curated MEMORY.md/USER.md (promotion there stays deliberate)."""
    if scope == "global":
        return M.write(content, scope="global", title=title)
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return M.write(content, scope="project", slug=sc["board"], title=title)


@mcp.tool()
async def memory_list(project: str | None = None, board: str | None = None,
                      ctx: Context | None = None) -> dict:
    """List what's in your memory: global files + every per-project namespace, and
    which project is current. Use to see what OC remembers."""
    sc = await P.resolve(ctx, project=project, board=board)
    return M.list_(slug=sc.get("board"))


@mcp.tool()
async def memory_ingest_adr(markdown: str, project: str | None = None,
                            board: str | None = None, ctx: Context | None = None) -> dict:
    """Ingest ONE ADR's markdown into THIS project's memory (append a compact summary so
    OC recalls the decision even without the repo checked out — ADR 0005 多源吸收).
    Read a docs/adr/*.md file's content and pass it here; call once per ADR."""
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    return M.ingest_adr(markdown, slug=sc["board"])


if __name__ == "__main__":
    if _TRANSPORT == "http":
        mcp.run(transport="streamable-http")   # 服务:漫游 CC 经 tailnet 连
    else:
        mcp.run()                              # stdio:同机 / selftest
