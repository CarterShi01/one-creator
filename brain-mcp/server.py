#!/usr/bin/env python3
"""brain-mcp · MCP server — one-creator's brain, exposed to Claude Code over MCP.

三层纵切(docs/design/5-surfaces/cockpit.md §9):本文件 = **瘦装配器**,按 persona 条件注册
L2 意图模块;所有 `@mcp.tool()` 意图体住在能力模块(work_api/team_read/dispatch/learn_api/recall_api/cockpit_api),
各模块薄包装 L3 适配层(Backlog/lease/team/routing/memory/notebook/reflux/plan)。
Brain 是 Card mutation 单写入口，手通过意图面提交动作，不直写 Storage authority。

PROJECT SCOPING (ADR 0004): "project" 是唯一作用域轴。每个卡工具从请求的 project 解析目标 board —
explicit project/board > MCP roots/list(CC 启动目录 → git 仓根 → slug)> error。

SURFACE (ADR 0011 失明 / ADR 0034 能力清单):注册哪一层由 `surface.surface_for(principal, role)` 解析,
  不再是 persona 的 is_orchestrator 二分。truth = surface.py(principal scope/审计 + fail-closed)。
  · 向后兼容:只设旧 `OC_MCP_PERSONA` 时派生 role(orchestrator→cockpit / hand→worker),
    现有 :8930(手,9 个执行意图)/ :8932(座舱,+team_*+降级原语)双实例部署一行不用改。
  · principal:env `OC_MCP_PRINCIPAL`(默认 founder);未授权 principal 请求 cockpit → fail-closed 降手面。
  · 完整 role-in-URL(单进程按连接 /p/<principal>/role/<role> 发不同面)待 FastMCP 多挂载,本步未做。

Transport (OC_MCP_TRANSPORT):
  stdio (default) — same-host / selftest.
  http            — streamable-HTTP for ROAMING CC, bound to Ubuntu Tailscale IP (zero public surface).
Run (service):  OC_MCP_TRANSPORT=http python /one-creator/brain-mcp/server.py
Wire (once):    claude mcp add --scope user brain-mcp --transport http http://<TS_IP>:8930/mcp
"""
import asyncio
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local import
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
import persona as PERSONA  # noqa: E402  (ADR 0011: persona 决定注册哪一层)
import tool_audit as TOOL_AUDIT  # noqa: E402  (谁调了哪个工具;默认关)
import work_api  # noqa: E402   (EXECUTE 纵切)
import squad_api  # noqa: E402  (每项目 squad 中心化读写,ADR 0039;座舱面 — /team enable/disable 是 founder 动作,不破 worker 9-意图失明 ADR 0011;worker JIT 物化是否需 squad_get 待 P2)
import learn_api  # noqa: E402  (LEARN 纵切)
import architecture_api  # noqa: E402 (系统全景查询,只读)
import activity_api  # noqa: E402 (观测面:在场/全景/存量入口 —— infra 的实测孪生)
import recall_api  # noqa: E402 (RECALL 横切只读)
import notebook_api  # noqa: E402 (行动面 §8:笔记收件箱写入面,座舱/Bot only)
import memory_api  # noqa: E402 (storage-convergence M1c:中心 Memory 空间 —— 手侧 cache 的写回口)
import desk_api  # noqa: E402 (Central Desk:principal-scoped 中心文件空间)
import memory_resources_api  # noqa: E402 (Memory Authority-owned MCP Resources)
import desk_resources_api  # noqa: E402 (Desk Authority-owned MCP Resources)
import resource_contract as RESOURCE  # noqa: E402 (MCP Resource boundary failures)
import team_resources_api  # noqa: E402 (disclosure-plane ①:team:// stable read resources)
import project_resources_api  # noqa: E402 (disclosure-plane:project:// stable read resources)
import goal_resources_api  # noqa: E402 (disclosure-plane:area:// + goal:// stable read resources)
import workitem_resources_api  # noqa: E402 (WorkItem /context stable resource)
import oc_app_bridge  # noqa: E402 (temporary host-to-oc_app migration bridge)
import self_resources_api  # noqa: E402 (system:// 定位索引 —— 唯一不属于任何 Domain 的 Resource)
import board_resources_api  # noqa: E402 (disclosure-plane ①:board:// stable read resources)
import notebook_resources_api  # noqa: E402 (disclosure-plane ①:notebook:// stable read resources)
import team_read  # noqa: E402  (模式 A 资源中心:team 只读咨询,任何手可读 ADR 0041)
import dispatch  # noqa: E402   (模式 B 控制中心:team 写/编排 commit/discuss,cockpit-only)
import declare_api  # noqa: E402 (显式控制器：声明层写 project_upsert/team_upsert)
import team_draft_api  # noqa: E402 (team resource drafts: /learn/cockpit/next 共用的人审队列)
import profile_ask  # noqa: E402 (ADR 0075: 座舱咨询面 —— 同步借具名 profile 问一次,座舱专属)
import cockpit_api  # noqa: E402 (降级原语 + 家务,cockpit-only)
import records_api  # noqa: E402 (P5:metadata-only 回执索引,cockpit-only)
import sessions_api  # noqa: E402 (action-plane §5.4:L2 会话索引,cockpit-only;刻意不进 bot 面)
import agent_api  # noqa: E402 (Gateway 中继:一切「问 OC/让 OC 干活」经此路由到后台,cockpit-only)
import cron_api  # noqa: E402 (定时任务:正文/运行历史/写动作,cockpit-only,**永不进 Bot 面**)
import users_api  # noqa: E402 (实施计划 W0:平台账号 —— 开户/停用/踢人,owner 座舱专属)
import hands_api  # noqa: E402 (实施计划 W4:「我的手」—— 用户自助签发/撤销自己机器的准入 token)
import workitem_api  # noqa: E402 (ADR 0081:业务 WorkItem + Backlog root Card saga)
import project_intent_api  # noqa: E402 (ADR 0109:Project 内部规范意图图)
import surface as SURFACE  # noqa: E402  (ADR 0034: 能力清单(principal+role)取代 persona env 二分)
import wiring as WIRING  # noqa: E402  (Composition root: kernel ports → domain implementations)
import bundle_routes  # noqa: E402  (ADR 0055: 分发端点 —— 只读 GET /oc·/bundle/<hand>,手侧 oc 拉装备)
import cockpit_routes  # noqa: E402  (ADR 0072: 人面数据端点 —— 只读 GET /cockpit/snapshot,公网面板穿隧道取)
import admission_routes  # noqa: E402  (ADR 0072 终态: 准入清单 —— 只读 GET /admission,网关自用,**不进网关白名单**)
import audit as AUDIT  # noqa: E402  (ADR 0072: 跨域调用审计 —— ASGI 中间件,不碰任何工具实现)
import surface_registry as SURFACE_REGISTRY  # noqa: E402 (注册图与 Client Manifest 同源)
import surface_manifest_routes as SURFACE_MANIFEST_ROUTES  # noqa: E402

from mcp_compat import FastMCP  # noqa: E402

_TRANSPORT = os.environ.get("OC_MCP_TRANSPORT", "stdio").lower()
_HOST = os.environ.get("OC_MCP_HOST", "127.0.0.1")
_PORT = int(os.environ.get("OC_MCP_PORT", "8930"))


# ── BUG-6 fix: offload blocking Zone-0 data ops off the single asyncio event loop ──
# FastMCP runs `async def` tools ON the event loop. A handler that blocks there
# (a SQLite write waiting on a board-db lock up to busy_timeout, slow file/HTTP I/O)
# head-of-line-blocks the WHOLE MCP server → unrelated concurrent calls hang too.
# `_io` runs the blocking sync call in a worker thread (loop stays responsive) and
# retries transient `database is locked` (pairs with a shorter busy_timeout, T1).
# 注入给各能力模块的 register(io=_io),意图体统一经它跑阻塞调用。
async def _io(fn, *args, **kwargs):
    last = None
    for attempt in range(3):
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        except sqlite3.OperationalError as e:  # noqa: PERF203
            last = e
            if "database is locked" in str(e).lower() and attempt < 2:
                await asyncio.sleep(0.2 * (attempt + 1))
                continue
            raise
    raise last


mcp = FastMCP("brain-mcp", host=_HOST, port=_PORT)

# 「谁在什么时候调了哪个工具」(`gate/tool_audit.py`)。**默认关**,`OC_TOOL_AUDIT=1` 才记。
# 既有审计只记 HTTP 的 `path`,而 MCP 的 path 恒为 `/mcp` —— 那份审计答不了调了什么。
# 这里是唯一的焊点:包 `mcp.tool()` 一层就覆盖全部意图,对工具实现零侵入。
TOOL_AUDIT.instrument(mcp)
# Fresh Storage cutover:服务进程没有 legacy business-data 回退。测试若要隔离运行，
# 直接调用 wiring.wire() 并注入临时 store；真实 MCP server 一律要求已激活 Storage。
WIRING.wire(required_storage=True)

# ── 条件注册(三层纵切的焊点)——ADR 0034:按 (principal, role) 解析的能力清单注册 ──────────
# 解析本实例代表的 (principal, role)。向后兼容:只设旧 OC_MCP_PERSONA 时派生 role
#   (orchestrator→cockpit / hand(默认)→worker),现有 :8930/:8932 双实例部署一行不用改。
# 真相源 = surface.py(取代 persona 的 is_orchestrator 二分);fail-closed:未授权 principal 请求
#   cockpit 会被 surface 降级为手面。完整 role-in-URL(单进程按连接发不同面)待 FastMCP 多挂载。
_principal = os.environ.get("OC_MCP_PRINCIPAL", "founder").strip().lower()
_role = os.environ.get("OC_MCP_ROLE", "").strip().lower() or (
    "cockpit" if PERSONA.persona() == "orchestrator" else "worker")
_surface = SURFACE.surface_for(_principal, _role)
_is_cockpit = SURFACE.is_cockpit(_principal, _role)
_per = "orchestrator" if _is_cockpit else "hand"   # 能力模块内部仍按此分支(如 recall_board persona-aware)

# Every register(mcp) declaration records one typed registry entry and projects it
# to the same FastMCP instance.  Wave 7 retired the legacy/shadow rollout paths:
# Registry is now the only runtime composition route, and any registry/wire drift
# blocks startup instead of serving an undocumented API.
_surface_registry = SURFACE_REGISTRY.SurfaceRegistry(principal=_principal, role=_role)
mcp = SURFACE_REGISTRY.RegistryMCP(mcp, _surface_registry)


def _register_mcp_resources(api_module, label, **kwargs):
    try:
        return api_module.register(mcp, io=_io, principal=_principal, role=_role, **kwargs)
    except RESOURCE.ResourceSurfaceUnavailable:
        if os.environ.get("OC_MCP_ALLOW_NO_RESOURCES") != "1":
            raise
        print("[brain-mcp] ⚠ %s Resources 面缺席(OC_MCP_ALLOW_NO_RESOURCES=1 显式放行)"
              % label, file=sys.stderr, flush=True)
        return None

# 每个能力组都按 surface 装配；PANEL_SURFACE 不再被迫继承整个 HAND_SURFACE。
if PERSONA.WORK_INTENTS <= _surface:
    work_api.register(mcp, io=_io, persona=_per)
if PERSONA.LEARN_INTENTS <= _surface:
    learn_api.register(mcp, io=_io, persona=_per)
if PERSONA.RECALL_INTENTS <= _surface:
    recall_api.register(mcp, io=_io, persona=_per)
if PERSONA.ARCHITECTURE <= _surface:
    # Architecture 三件与 infra_query 共用唯一只读入口；不能搭完整 RECALL 的闸。
    # Panel 只拿 recall_notebook，不含 recall_memory/recall_board，但明确声明了四件系统路标。
    # 若继续嵌在上面的分支，清单看似有能力，wire 实际少四件。
    architecture_api.register(mcp, io=_io, persona=_per)
# 观测面。与上面成对(期望 ↔ 实测),但**注册条件不同**:`activity_query` 三面都有,
# 而上报(手面)与 dismiss(座舱面)各自只在自己的面上。所以按交集注册,不跟着
# ARCHITECTURE 整块走 —— 面只含子集时整块判断会静默漏掉另外三件。
_activity_tools = set(activity_api.ALL_TOOLS & _surface)
if _activity_tools:
    activity_api.register(mcp, io=_io, persona=_per, tools=frozenset(_activity_tools))
# system:// 定位索引:每个面都登记,不设闸。它只讲结构(谁管什么、数据在哪个 store、哪条命令要什么),
# 不含任何业务数据 —— 藏住"某个 Domain 住在哪"保护不了任何东西,授权仍发生在被定位的那个操作上。
# 它是 Resource 不是 tool:Resource 不进 tools/list,故这份落点的常驻成本≈0(disclosure-plane §3)。
_register_mcp_resources(self_resources_api, "SelfIndex")
# 笔记面(行动面 §8):写(notebook_capture)给座舱 + Panel Bot,**不给手** —— 手的沉淀走
# learn_deposit 落项目记忆,个人笔记是创始人的资产,不是执行手的写入目标。
# 读(recall_notebook)在座舱面已由 recall_api 登记;Bot 面只要笔记这一样、不吃整组 RECALL,
# 故在这里按交集补登记,并剔掉已注册的,避免重名。
_notebook_tools = set(PERSONA.BOT_NOTEBOOK & _surface)
if PERSONA.RECALL_INTENTS <= _surface:
    _notebook_tools -= {"recall_notebook"}
if _notebook_tools:
    import notebook_tools
    notebook_tools.configure(oc_app_bridge)
    notebook_api.register(mcp, io=_io, persona=_per, tools=frozenset(_notebook_tools))
# ``board://{project}/mine`` is declared by WorkItemManager and registered with
# the other WorkItem Resources below.  The old standalone adapter remains for
# compatibility tests, but registering both made FastMCP silently let the later
# handler overwrite the former and gave the new Registry two owners for one URI.
if "recall_notebook" in _surface:
    _register_mcp_resources(notebook_resources_api, "Notebook")
# 中心 Memory 空间(storage-convergence M1c)。闸键用 `&` + `tools=` 交集 —— 同 WorkItem/cron/agent
# 那条教训:面只含子集时 `<=` 会**整块漏注册**,而且失败是静默的。
if PERSONA.MEMORY_SPACE & _surface:
    memory_api.register(mcp, io=_io, persona=_per,
                        tools=PERSONA.MEMORY_SPACE & _surface,
                        surface=oc_app_bridge)
    _register_mcp_resources(memory_resources_api, "Memory")
if PERSONA.DESK & _surface:
    desk_api.register(mcp, io=_io, principal=_principal, role=_role,
                      tools=PERSONA.DESK & _surface,
                      # The protocol facade keeps principal resolution,
                      # mutation envelope and historical wire shapes.  The
                      # repository it receives is the migrated oc_app Storage
                      # adapter, so every Desk operation has one authority.
                      desk_factory=oc_app_bridge.desk_factory,
                      operations=oc_app_bridge.desk_operations())
    _register_mcp_resources(desk_resources_api, "Desk")
# 只读团队咨询(team_surface/roster/resources)= 任何手可读(ADR 0041:读团队真相不在执行路径、不违反失明)。
# 资源中心(模式 A):team 本身即资源 → domains/team/team_read。
if PERSONA.READ_TEAM <= _surface:
    team_read.register(mcp, io=_io, persona=_per, read_surface=oc_app_bridge)
    _register_mcp_resources(team_resources_api, "Team")
if PERSONA.DECLARE <= _surface:
    _register_mcp_resources(project_resources_api, "Project")
    _register_mcp_resources(goal_resources_api, "Goal")
    _register_mcp_resources(workitem_resources_api, "WorkItem")
# WorkItem 是业务改变的唯一座舱对象。Bot 只获 create;手面获 intake 三件(ADR 0084);Founder 座舱获完整业务面。
# 闸键用 WORKITEM_INTENTS 而非 BOT_WORKITEM_INTENTS:后者只含 create,面一旦含 get/list 而不含 create
# 就会漏注册(注册集 != surface,selftest_layering 会红)。真正的收窄由下面的 tools= 交集完成。
if PERSONA.WORKITEM_INTENTS & _surface:
    workitem_api.register(mcp, io=_io, principal=_principal, role=_role,
                          tools=PERSONA.WORKITEM_INTENTS & _surface,
                          view_reader=oc_app_bridge.workitem_view,
                          list_reader=oc_app_bridge.workitem_list,
                          update_mutation=oc_app_bridge.workitem_update_mutation,
                          create_mutation=oc_app_bridge.workitem_create_mutation,
                          accept_mutation=oc_app_bridge.workitem_accept_mutation,
                          cancel_mutation=oc_app_bridge.workitem_cancel_mutation,
                          ledger_operation=oc_app_bridge.workitem_ledger_operation)
# Project Intent:Ask 只拿读面；Dream 与 mutation 只在 cockpit。真正收窄由 tools= 交集完成。
_project_intent_tools = PERSONA.PROJECT_INTENT_INTENTS & _surface
if _project_intent_tools:
    project_intent_api.register(mcp, io=_io, principal=_principal, role=_role,
                                tools=_project_intent_tools)
# 分发端点(ADR 0055):只读 GET /oc·/bundle/<hand>·/manifest — 手侧 oc join/sync 拉装备。
# 所有面都发(bundle secret-free、tailnet 私域);不占 MCP 工具面,不破失明。
bundle_routes.register(mcp)
# 人面数据端点(ADR 0072):只读 GET /cockpit/snapshot·/cockpit/health —— 公网 api/ 穿隧道拿快照。
# 同样不占 MCP 工具面、不破失明;内部复用 app/snapshot.py(2026-07-28 从 dumper/ 并入)。
cockpit_routes.register(mcp)
# 准入清单(ADR 0072 终态):只读 GET /admission —— 公网网关用它校验手的 token。
# 替掉了「dump_bundle 推 bus → 网关 git fetch」那条邮筒(为一个 sha256 列表挂一个仓库,纯残留复杂度)。
# ⚠️ 它**不在网关 ALLOW 白名单里** —— 是网关自己要的东西,不是给手的。
admission_routes.register(mcp)
# 落卡(手面,ADR 0089)/ 议事(cockpit-only)+ squad 管理(cockpit-only)。
# 控制中心(模式 B):落卡/议事 → app/dispatch。
#
# ⚠️ **闸键必须是 `(PLAN_INTENTS | TEAM_INTENTS) & _surface`,不能再是 `TEAM_INTENTS <= _surface`。**
#   ADR 0089 把 `team_commit` 从 `TEAM_INTENTS` 移进了 `PLAN_INTENTS`/手面,于是在手面上
#   `TEAM_INTENTS <= _surface` 恒为假(手面没有 team_discuss)→ 整个 dispatch **不注册** →
#   `team_commit` 在 wire 上根本不出现。这正是 ADR 0084 原样踩过的坑(面定义改了但注册不上去),
#   与 WorkItem / cron / agent 三处同一条教训:**面只含子集时 `<=` 会整块漏注册**,
#   真正的收窄交给 `tools=` 交集。
# ⚠️ squad 必须**拆出去单独判**:它一直搭在 team 的闸上,而那个闸现在对手面成立了 ——
#   继续搭车会把 squad_get/squad_set 一起漏进手面。用它自己的键 `SQUAD`,不再借。
_dispatch_tools = (PERSONA.PLAN_INTENTS | PERSONA.TEAM_INTENTS) & _surface
if _dispatch_tools:
    dispatch.register(mcp, io=_io, persona=_per, tools=_dispatch_tools)
if PERSONA.SQUAD <= _surface:
    squad_api.register(mcp, io=_io, persona=_per)
# 声明层写(ADR 0072):project_upsert / team_upsert —— 补 0071 在隧道路径上的缺口。
# 显式控制器直达 OC App bridge；不经已退役的 bus/applier 路径。
if PERSONA.DECLARE <= _surface:
    declare_api.register(mcp, io=_io, persona=_per)
if PERSONA.TEAM_DRAFTS & _surface:
    team_draft_api.register(mcp, io=_io, persona=_per, tools=PERSONA.TEAM_DRAFTS & _surface)
# 具名 profile 面(ADR 0075):只读咨询 + 显式管理;profile/task/resource 闭集在 register() 校验。
if PERSONA.CONSULT <= _surface:
    profile_ask.register(mcp, io=_io, persona=_per)
# 原始看板/家务原语。闸键用 `&` + `tools=` 交集,**不能再是 `<=`**(同 WorkItem/cron/agent 那条教训)。
#
# ⚠️ 非顺利路径 W1 之后,手面也有 `kanban_cancel`(创建/作废对称)。
#   旧写法是 `if DEMOTED <= _surface: ... elif BOT_PRIMITIVES <= _surface: ...` —— 手面
#   **两个分支都不成立**(整组并非子集),于是 `cockpit_api` 整块不注册,
#   手面的作废口在 wire 上**根本不出现**。
#   这正是 ADR 0084 那个坑的第三次出现:面改对了,注册闸没跟上,而且失败是静默的。
_primitive_tools = (PERSONA.DEMOTED | PERSONA.BOT_PRIMITIVES) & _surface
if _primitive_tools:
    cockpit_api.register(mcp, io=_io, persona=_per, tools=_primitive_tools)
_record_tools = (PERSONA.RECORDS | PERSONA.APPROVAL) & _surface
if _record_tools:
    records_api.register(mcp, io=_io, persona=_per, tools=_record_tools)
# 会话索引整组同进同出 —— **不像 records 那样给 bot 留子集**(见 persona.SESSIONS 注释:
# 让 LLM 能删你的历史没有任何好处,只多一个攻击面)。
if PERSONA.SESSIONS & _surface:
    sessions_api.register(mcp, io=_io, persona=_per, tools=PERSONA.SESSIONS & _surface)
# 定时任务(cron):按需正文 + 运行历史 + 写动作。闸键用 `&` 而非 `<=` —— 同 WorkItem 那条教训,
# 面只含子集时 `<=` 会整块漏注册,真正的收窄由 tools= 交集完成。
# ⚠️ `CRON_INTENTS` 不在 `PANEL_SURFACE` 里,所以 Bot persona 下这里恒不成立 —— 那是刻意的。
if PERSONA.CRON_INTENTS & _surface:
    cron_api.register(mcp, io=_io, persona=_per, tools=PERSONA.CRON_INTENTS & _surface)
# Agent 中继(docs/design/5-surfaces/cockpit.md):Action bot 与 `/brain` 的问 OC 通天窗都经后台 Hermes。
# 闸键用 `&`(同 WorkItem/cron 那条教训);不同 surface 用 tools= 交集收窄。
if PERSONA.AGENT_INTENTS & _surface:
    import action_session
    agent_api.register(mcp, io=_io, persona=_per, tools=PERSONA.AGENT_INTENTS & _surface,
                       session_compiler=action_session.compile_target)
# 平台账号(实施计划 W0):开户 / 停用 / 踢人。闸键用 `&`(同上三条教训)。
# ⚠️ `USER_ADMIN` 不在 `PANEL_SURFACE` 里 —— 公网 panel 进程被攻陷时,爆炸半径里不该有
#   "开账号"。而 `user_activate` 在 `USER_PUBLIC` 里、刻意不要求身份(拿邀请码来设密码的人
#   按定义还没有身份),它的防线是邀请码本身。owner-only 那道判在 users_api 的工具体里。
if PERSONA.USER_INTENTS & _surface:
    users_api.register(mcp, io=_io, persona=_per, tools=PERSONA.USER_INTENTS & _surface)
# 「我的手」(实施计划 W4):与开户面**不同档** —— 前者造人不给公网,后者配钥匙给。
# 判据见 persona.HAND_INTENTS 上方那段。
if PERSONA.HAND_INTENTS & _surface:
    hands_api.register(mcp, io=_io, persona=_per, tools=PERSONA.HAND_INTENTS & _surface)

_surface_registry.validate(expected_tools=_surface)
SURFACE_MANIFEST_ROUTES.register(mcp, _surface_registry)


if __name__ == "__main__":
    if _TRANSPORT == "http":
        # ADR 0072:隧道打通后会收到来自公网网关的调用 —— 审计中间件包在最外层,
        # 一处看全部请求(/mcp 与 /cockpit/* 全覆盖),**不必碰任何一个工具实现**。
        # 只记录不拒绝:能力边界仍归 kernel/boundary/persona.py 的 surface 门。
        import uvicorn
        _app = AUDIT.middleware(mcp.streamable_http_app())
        uvicorn.run(_app, host=_HOST, port=_PORT)
    else:
        mcp.run()                              # stdio:同机 / selftest
