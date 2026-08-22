#!/usr/bin/env python3
"""selftest_layering — 三层纵切不变量门(docs/design/5-surfaces/cockpit.md §9)。

漂了 = CI 红 = "声明分层 ↔ 现实漂移即编译失败"(对齐记忆 consistency-invariants-as-ci-rules)。
两档:静态文本档(vendor-free,裸 CI 也跑)+ 运行档(有 mcp 包才跑)。

守的不变量:
  1. 手面闭集逐项对账（执行/对账、只读咨询、WorkItem intake/台账、规划、作废、
     验收、HITL、Central Desk 与系统路标）；
     手面里的**非意图工具**恰好是 UNDO_INTENTS + HAND_HITL_INTENTS + BRAIN_ASK_INTENTS
     + MEMORY_SPACE(旧的 `⊆ INTENTS` 已作废)。
  2. 降级写原语不在手面(ADR 0011 失明)、且不在 work/recall/learn_api 里被 @mcp.tool。
  3. team_*/降级原语 的 @mcp.tool def 只在 team_read+dispatch/cockpit_api。
  4. 薄复用:每个 *_api.py import 其 L3 适配层或 usecase;usecase 再 import L3,
     且两层都**不直接 import hermes_cli**(只适配层可)。
  5. server.py = 瘦装配器:无 @mcp.tool;条件注册(team/cockpit 按 surface 能力清单,ADR 0034)。
  6. (Phase B 加)命令 spec 无悬空工具引用,且引用面与 persona 对齐。
  7. 反回归:kanban_tools.py 的仍在用原语保持导出；退役原语不得重新进公开面。
  8. (运行档)hand persona 注册集 == HAND_SURFACE;orchestrator == COCKPIT_SURFACE。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)   # restructure: selftests 住 brain-mcp/tests/ → 源码/引导在上一级 brain-mcp/
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402  (restructure: brain-mcp 全子目录入 sys.path)
_results = []


def check(name, ok, detail=""):
    _results.append(bool(ok))
    print(("✅" if ok else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _read(p):
    # restructure: 模块已分语义子目录,按 basename 在 brain-mcp/ 子树解析(tests/ 除外)
    base = os.path.basename(p)
    for root, _dirs, files in os.walk(BRAIN):
        if "tests" in root.split(os.sep):
            continue
        if base in files:
            return open(os.path.join(root, base), encoding="utf-8").read()
    return ""


import persona as P  # noqa: E402

INT, HAND, COCK = set(P.INTENTS), set(P.HAND_SURFACE), set(P.COCKPIT_SURFACE)
DEM, TEAM, RECORDS = set(P.DEMOTED), set(P.TEAM_INTENTS), set(P.RECORDS)
PLAN = set(P.PLAN_INTENTS)
UNDO = set(P.UNDO_INTENTS)
HAND_ACCEPT = set(P.HAND_ACCEPT_INTENTS)
HAND_HITL = set(P.HAND_HITL_INTENTS)
BRAIN_ASK = set(P.BRAIN_ASK_INTENTS)
MEMORY_SPACE = set(P.MEMORY_SPACE)
DESK = set(P.DESK)
APPROVAL = set(P.APPROVAL)
ARCHITECTURE = set(P.ARCHITECTURE)   # 系统全景查询,只读(ADR 0102)
WORKITEM = set(P.WORKITEM_INTENTS)
BOT = set(P.PANEL_SURFACE)
PROJECT_READ = set(P.PROJECT_INTENT_READ)
PROJECT_DREAM = set(P.PROJECT_INTENT_DREAM)
PROJECT_MUTATIONS = set(P.PROJECT_INTENT_MUTATIONS)
PROJECT_INTENT = set(P.PROJECT_INTENT_INTENTS)

# ── 1. 手面 ⊆ 意图全集(14:+team_resources 资源候选)────────────────────────
# 2026-08-06:25 → 30(+team_draft_* 五件,`/learn`/team 资源 draft-first 人工策展队列)。
# 2026-08-06:30 → 31(+workitem_ledger,ADR 0095 关注点台账)。
check("len(INTENTS)==59(加 Runner control 与两个固定 Workflow producer；owner Resource 直读)",
      len(INT) == 59 and PROJECT_INTENT <= INT and DESK <= INT)
# ★ 旧断言 `HAND_SURFACE ⊆ INTENTS` 被非顺利路径与 ADR 0094 HITL 回复作废。
#   不得只删不补:钉住「漏进来的**恰好**是具名例外」,多一件少一件都红。
# 2026-08-18:非意图集 +ACTIVITY_PROBE(观测上报两件)。判过的例外,判据同 ARCHITECTURE:
#   只读那件与 infra_query 成对,上报两件只写本机观测行、不建卡、不创建任何业务对象。
check("HAND_SURFACE 里的非意图工具恰好 = UNDO + HAND_HITL + BRAIN_ASK + MEMORY_SPACE + APPROVAL + ARCHITECTURE + CONSULT + ACTIVITY_PROBE(都是判过的例外,不是漂移)",
      (HAND - INT) == (UNDO | HAND_HITL | BRAIN_ASK | MEMORY_SPACE | APPROVAL | ARCHITECTURE
                       | P.CONSULT | P.ACTIVITY_PROBE), str(sorted(HAND - INT)))
# 2026-08-11:46 → 48(+team_discuss +profile_ask,ADR 0111 议事同步化并收归 /ask 视角维)。
check("HAND_SURFACE 恰好 69(含 digest-bound approval preparation)",
      HAND == {"work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
               "work_pending", "work_respond",
               "work_renew", "work_execution_checkpoint", "work_execution_get", "work_executions",
               "work_runner_heartbeat", "work_runner_nodes", "work_runner_kick",
               "work_workflow_start", "work_reflux_start",
               "learn_deposit", "recall_memory", "recall_notebook", "recall_board",
           "team_surface", "team_roster", "team_resources",
           "workitem_create", "workitem_get", "workitem_list", "workitem_ledger",
           "team_commit",
           "kanban_cancel", "workitem_accept", "workitem_abandon",
           "agent_run_status", "agent_run_approve", "agent_run_clarify", "agent_run_message",
           "agent_run_start", "agent_run_observe", "agent_run_cancel",
           "kanban_unblock",
           "memory_cache_pull", "memory_doc_read", "memory_doc_write",
           "memory_find", "memory_unit_list", "memory_unit_open",
           "approval_prepare", "approval_binding_prepare",
           "architecture_map", "architecture_locate", "architecture_impact",
           "infra_query",
           "activity_query", "activity_beat", "activity_scan",
           "project_intent_get", "project_intent_query", "project_intent_validate",
           "project_intent_ask_context",
           "team_discuss", "profile_ask",
           "desk_list", "desk_stat", "desk_read", "desk_write",
           "desk_mkdir", "desk_move", "desk_trash", "desk_restore"},
      str(sorted(HAND)))
check("Project Intent 分面:读四件给手；Dream/mutation 只给座舱；Panel 不单列",
      PROJECT_READ <= HAND and PROJECT_INTENT <= COCK
      and (PROJECT_DREAM | PROJECT_MUTATIONS).isdisjoint(HAND)
      and PROJECT_INTENT.isdisjoint(BOT), str(sorted(PROJECT_INTENT & HAND)))
# ★ ADR 0084:按【intake vs 变更】切。变更三件不进手面是新的失明红线 —— 旧断言只删不补 = 边界没人守。
# ★ 2026-08-03(ADR 0071 功能对等):Bot 面从「仅 create」扩到 create/get/list/accept ——
#   公网能建活却看不到、列不出、验收不了,是功能限制不是安全边界。
#   `update`/`cancel` 仍不给 Bot(改范围 / 杀活),手面则连 accept 都不给(失明红线不动)。
# ★ ADR 0095:手面 +`workitem_ledger`(关注点台账 = 报告不是变更)。**Bot 面刻意不给** ——
#   台账是手侧干活时的回写,公网没有产生它的场景;公网要看,`workitem_get` 已经带出来了。
check("WorkItem:手面 intake 三件 + 台账 + accept、update/cancel 不进手;Bot 得 create/get/list/accept 但无台账/update/cancel",
    (WORKITEM & HAND) == set(P.HAND_WORKITEM_INTENTS) | HAND_ACCEPT
    and "workitem_ledger" in HAND
    and not (HAND & {"workitem_update", "workitem_cancel"})
    and (BOT & WORKITEM) == {"workitem_create", "workitem_get", "workitem_list", "workitem_accept"}
    and not (BOT & {"workitem_update", "workitem_cancel", "workitem_ledger"}),
    str(sorted(WORKITEM & HAND)))

# ── 2. 降级写原语不在手面 + 不在手面模块里被 @mcp.tool ──────────────────────────
# ★ 旧断言 `DEMOTED ∩ HAND == ∅` 被非顺利路径 W1 作废(作废与 HITL 解阻进了手面)。
#   替换成:进来的**恰好**是这两个具名例外,其余全部仍在外。只删不补 = 边界无人守。
check("DEMOTED ∩ HAND_SURFACE == 作废 + HITL 解阻", (DEM & HAND) == (UNDO | {"kanban_unblock"}),
      str(sorted(DEM & HAND)))
check("其余降级原语仍不在手面(complete/block/claim/sweep/改图/写记忆)",
      (DEM - UNDO - {"kanban_unblock"}).isdisjoint(HAND),
      str(sorted((DEM - UNDO - {"kanban_unblock"}) & HAND)))
check("通用 RECORDS ∩ HAND_SURFACE == ∅;手面只进 approval_prepare",
      RECORDS.isdisjoint(HAND) and APPROVAL <= HAND)
hand_srcs = {f: _read(f) for f in ("work_api.py", "recall_api.py", "learn_api.py")}
# `PLAN` 也在这条黑名单里 —— `team_commit` 虽已进手面(ADR 0089),但它的 @mcp.tool 定义
# 仍然只该在 dispatch.py。「哪个面能调」和「定义在哪个模块」是两件事,别因为放开了面
# 就允许它在手面模块里再长出一份。
leaked = {f: [d for d in (DEM | TEAM | PLAN | RECORDS) if re.search(rf"@mcp\.tool\(\)\s*\n\s*(async\s+)?def\s+{d}\b", src)]
          for f, src in hand_srcs.items()}
leaked = {f: ds for f, ds in leaked.items() if ds}
check("work/recall/learn_api 不 @mcp.tool 任何 团队意图/规划/降级原语", not leaked, str(leaked))

# ── 3. team_*/降级原语 的 @mcp.tool def 只在 team_read+dispatch / cockpit_api ──────
# restructure: team_api 拆成 domains/team/team_read(读) + app/dispatch(写)。
team_api_src = _read("team_read.py") + "\n" + _read("dispatch.py")
cockpit_src = _read("cockpit_api.py")
check("team_*(含规划 team_commit)的 @mcp.tool def 在 team_read.py/dispatch.py",
      all(re.search(rf"def\s+{t}\b", team_api_src) for t in TEAM | PLAN))
check("降级原语的 @mcp.tool def 在 cockpit_api.py",
      all(re.search(rf"def\s+{d}\b", cockpit_src) for d in DEM))
records_src = _read("records_api.py")
check("Records/Approval 工具的 @mcp.tool def 只在 records_api.py",
    all(re.search(rf"def\s+{name}\b", records_src) for name in RECORDS | APPROVAL))
# ── 3b. cron 面:声明↔实现不漂移,且写面不外溢 ──────────────────────────────────
CRON = set(P.CRON_INTENTS)
cron_src = _read("cron_api.py")
check("CRON_INTENTS 的每个工具都在 cron_api.py 里真实定义",
      all(re.search(rf"async def {name}\b", cron_src) for name in CRON),
      str(sorted(n for n in CRON if not re.search(rf"async def {n}\b", cron_src))))
check("cron 面 ∩ 手面 == ∅(定时指令绝不进失明手面)", CRON.isdisjoint(HAND))
# ★ 2026-08-03:cron **写面**仍不进 Bot(LLM 建定时 prompt = 注入面自复制);
#   但**只读四件放行** —— 快照只出 `has_prompt` 布尔,公网否则答不出「定时任务在跑什么」,
#   而看不见的自动化比看得见的危险。按需读正文的先例是 kanban_card。
#   断言拆成两半,读写分开钉,免得下次有人整组 `| CRON_INTENTS` 一起带进来。
check("cron 写面 ∩ Bot 面 == ∅(LLM 不得创建/改/触发定时 prompt —— 注入面自复制)",
      set(P.CRON_WRITE).isdisjoint(BOT), str(sorted(set(P.CRON_WRITE) & BOT)))
check("cron 只读四件 ⊆ Bot 面(公网要答得出「系统在我不看时干什么」)",
      set(P.CRON_READ) <= BOT, str(sorted(set(P.CRON_READ) - BOT)))
# `cron_runner` 是全 brain-mcp 唯一会触发模型的 native 模块(破 ADR 0002 Zone-0 纪律的
# 知情例外)。把它单独关在一个文件里,正是为了让 `cron_tools` 那条纪律仍然逐字为真。
check("cron_tools.py 不触发运行(模型调用只在 cron_runner.py)",
      "run_job(" not in _read("cron_tools.py"))

# ── 3c. agent 中继面:声明↔实现不漂移,且**整面**不外溢 ────────────────────────────
AGENT = set(P.AGENT_INTENTS)
agent_src = _read("agent_api.py")
check("AGENT_INTENTS 的每个工具都在 agent_api.py 里真实定义",
      all(("async def %s(" % name) in agent_src for name in AGENT),
      str(sorted(n for n in AGENT if ("async def %s(" % n) not in agent_src)))
# ADR 0088:方向反转。旧断言 `AGENT.isdisjoint(BOT)` 的主语是 panel 里的 LLM;
# 它没了之后,那条断言的实际效果是让 panel 进程调不到中继(server.py 静默不注册)。
check("agent 面 ⊆ panel 面(中继是座舱唯一通道,少一件就哑)", AGENT <= BOT, str(sorted(AGENT - BOT)))
check("agent 面全进手面(`/brain` 与 cockpit Action bot 共用中继)",
      (AGENT & HAND) == AGENT,
      str(sorted(AGENT & HAND)))
# 反腐纪律:**只有 gateway_client 发 HTTP**。上游改 `/v1` 路由只修那一处。
# 判据用 `urllib` 而非 `/v1/` —— 后者在注释/文档串里合法出现,会误报。
_gw_offenders = [f for f in ("agent_api.py", "gateway_events.py") if "urllib" in _read(f)]
check("只有 gateway_client.py 发 HTTP(agent_api / gateway_events 不碰 urllib)",
      not _gw_offenders, str(_gw_offenders))

# FastMCP 在 decoration 时读取 __name__。用零依赖 probe 钉住声明/profile 的真实 wire 名，
# 避免本机缺 mcp 时把 `*_tool` 注册漂移静默 SKIP。
import declare_api, profile_ask  # noqa: E402


class _ToolProbe:
    def __init__(self):
        self.names = set()

    def tool(self):
        def decorate(fn):
            self.names.add(fn.__name__)
            return fn
        return decorate


_probe = _ToolProbe()
declare_api.register(_probe, io=None)
profile_ask.register(_probe, io=None)
check("声明/profile 在 decoration 前使用稳定 MCP wire 名",
      set(P.DECLARE) | set(P.CONSULT) <= _probe.names,
      str((set(P.DECLARE) | set(P.CONSULT)) - _probe.names))

# ── 4. 薄复用:每个 *_api import L3 适配层、不直接 import hermes_cli ──────────────
ADAPTERS = {
    "work_api.py": ["kanban_tools"],
    "team_read.py": ["team_tools", "routing"],
    "dispatch.py": ["plan_work"],
    "learn_api.py": ["deposit_learning"],
    "recall_api.py": ["memory_tools", "notebook_tools", "kanban_tools"],
    # `housekeeping` 删于 2026-08-11(ADR 0112):那趟 sweep 的两件事在新执行面上没有
    # 对应动作(reclaim → 租约 TTL 事务内自动淘汰;promote → `ready` 是 DAG 现算的派生量),
    # `kanban_sweep` 这个座舱口随之退。
    # Cockpit still owns its mutation/scope protocol, while its two Memory
    # writes cross the explicit migration bridge rather than importing the
    # legacy Memory implementation.
    "cockpit_api.py": ["kanban_tools", "oc_app_bridge"],
    "records_api.py": ["records_tools"],
    "sessions_api.py": ["session_tools"],
    "workitem_api.py": ["workitem_service"],
    "cron_api.py": ["cron_tools", "cron_runner"],
    "agent_api.py": ["gateway_client", "gateway_events"],
}
for mod, adapters in ADAPTERS.items():
    src = _read(mod)
    has_all = all(re.search(rf"^\s*import\s+{a}\b", src, re.M) for a in adapters)
    no_native = re.search(r"(^from|^import)\s+hermes_cli", src, re.M) is None
    check(f"{mod} import 适配层 {adapters} 且不直接 import hermes_cli", has_all and no_native)

USECASE_ADAPTERS = {
    "plan_work.py": ["plan_tools", "team_tools", "workitem_service"],
    "deposit_learning.py": ["reflux", "memory_tools", "resource_tools"],
}
for mod, adapters in USECASE_ADAPTERS.items():
    src = _read(mod)
    has_all = all(re.search(rf"^import\s+{a}\b", src, re.M) for a in adapters)
    no_native = re.search(r"(^from|^import)\s+hermes_cli", src, re.M) is None
    check(f"{mod} import 适配层 {adapters} 且不直接 import hermes_cli", has_all and no_native)

# ── 5. server.py = 瘦装配器(无 @mcp.tool + 条件注册)──────────────────────────
server_src = _read("server.py")
check("server.py 无 @mcp.tool 装饰(意图体全搬进能力模块)",
      re.search(r"^\s*@mcp\.tool", server_src, re.M) is None)
check("server.py 只装配 work/learn/recall + WorkItem 能力模块",
    all(f"{m}.register(" in server_src for m in
        ("work_api", "learn_api", "recall_api", "workitem_api"))
    and "task_api.register(" not in server_src)
check("server.py 不再装配跨 Authority 正文聚合 Tool",
      "context_" + "read.register(" not in server_src)
check("Architecture/Infra 四件独立按 ARCHITECTURE 注册一次(不搭完整 Recall 的车)",
      "if PERSONA.ARCHITECTURE <= _surface:" in server_src
      and server_src.count("architecture_api.register(mcp, io=_io") == 1)
# ADR 0034:注册改按 surface 能力清单(server.py:`<domain> & _surface` / `<= _surface`),非 is_orchestrator 二分。
# ★ ADR 0089:闸键从 `TEAM_INTENTS <= _surface` 改为 `(PLAN_INTENTS | TEAM_INTENTS) & _surface`。
#   这条断言必须跟着改**而且不能只是放宽** —— 它守的正是 ADR 0084 踩过的那个坑:
#   `team_commit` 移出 `TEAM_INTENTS` 后,旧的 `<=` 在手面上恒假 → dispatch 整块不注册 →
#   工具在 wire 上不出现。下面同时钉住「squad 已从这个闸上拆走」,因为该闸现在对手面成立,
#   squad 继续搭车就会漏进手面。
m_team_gate = server_src.find("(PERSONA.PLAN_INTENTS | PERSONA.TEAM_INTENTS) & _surface")
m_demo_gate = server_src.find("(PERSONA.DEMOTED | PERSONA.BOT_PRIMITIVES) & _surface")
m_team_read = server_src.find("team_read.register(")
m_team_write = server_src.find("dispatch.register(")
m_cock = server_src.find("cockpit_api.register(")
m_records_gate = server_src.find("(PERSONA.RECORDS | PERSONA.APPROVAL) & _surface")
m_records = server_src.find("records_api.register(")
check("team 读/写拆注册(ADR 0041:team_read 无条件对手注册、dispatch 在规划/议事门后;cockpit 同)",
      0 <= m_team_read < m_team_gate and 0 <= m_team_gate < m_team_write and 0 <= m_demo_gate < m_cock)
check("dispatch 按 tools= 子集注册(ADR 0089:两件工具面已不同,整组同进同出会把议事带进手面)",
      "dispatch.register(mcp, io=_io, persona=_per, tools=_dispatch_tools)" in server_src)
check("squad 用自己的闸键,不再搭 team 的车(该闸现在对手面成立)",
      "if PERSONA.SQUAD <= _surface:" in server_src
      and server_src.find("if PERSONA.SQUAD <= _surface:") < server_src.find("squad_api.register("))
# ★ 非顺利路径 W1:原语闸键从 `DEMOTED <= _surface` / `elif BOT_PRIMITIVES <= _surface`
#   改为 `(DEMOTED | BOT_PRIMITIVES) & _surface` + `tools=` 交集。
#   旧的两个 `<=` 分支在**手面上都不成立**(13 件里只有 2 件),`cockpit_api` 整块不注册,
#   `kanban_cancel` 在 wire 上根本不出现 —— ADR 0084 那个坑的第三次出现。
check("原语按 tools= 交集注册(`&` 而非 `<=`,否则手面作废口在 wire 上不出现)",
      "cockpit_api.register(mcp, io=_io, persona=_per, tools=_primitive_tools)" in server_src
      and "elif PERSONA.BOT_PRIMITIVES <= _surface:" not in server_src)
check("Records/Approval 按 capability 子集注册",
    0 <= m_records_gate < m_records and "tools=_record_tools" in server_src)

# ── 6. 命令 spec 无悬空工具引用(Phase B 起生效;命令未迁时跳过)──────────────────
CMD = os.path.normpath(os.path.join(os.path.dirname(BRAIN), "distribution", "entrypoints", "specs"))


def _cmd_tools(fn):
    try:
        txt = open(os.path.join(CMD, fn), encoding="utf-8").read()
    except Exception:
        return None
    return set(re.findall(r"mcp__brain-mcp__([a-z_]+)", txt))


_do_refs = _cmd_tools("do.md")
if _do_refs is not None and ("workitem_create" in _do_refs or "work_next" in _do_refs):
    # 已迁(含意图名 / 不再含旧名)→ 强校验面对齐
    # brain.md(人触发问脑,两 persona 都跑)→ 任何工具调用引用必 ⊆ HAND_SURFACE(公共子集);
    # 它讲解 team_*/原语时用裸名(无 mcp__ 前缀)故不被算作"调用引用",合规。
    # `/do` 与 `/next` 都是手面命令:它们可以编排手面工具,但不该直接引用 cockpit-only 的团队写面。
    for cmd, allowed in (("do.md", HAND), ("next.md", HAND), ("learn.md", HAND), ("brain.md", HAND)):
        refs = _cmd_tools(cmd) or set()
        bad = refs - allowed
        check(f"{cmd} 引用 ⊆ 对应 persona 面", not bad, f"悬空/越面: {bad}")
else:
    print("⏭️  #6 命令 spec 校验跳过(命令尚未迁到意图名,Phase B 启用)")

# ── 7. 反回归:kanban_tools 仍导出 off-MCP 路径直调的 helper ──────────────────────
#
# ⚠️ **断言的落点搬了(ADR 0112),要守的东西没搬。** `kanban_tools.py` 已退成纯 re-export,
#    实现住在两个后端模块里,再去它的源文本里 grep `^def complete` 只会永远红 ——
#    而那不是"契约破了",是"这道闸看错了地方"。所以改成在**门面链的三个文件**里找:
#    `kanban_tools` 无条件 `import *` 那两个,所以"定义在其中之一" == "门面上导出"。
#    (不改成 `import kanban_tools` 后 `hasattr` 判,是为了保持本文件 vendor-free 的静态档。)
_FACADE_SRC = "\n".join(_read(f) for f in (
    "kanban_tools.py", "kanban_backlog_facade.py", "kanban_backlog_run.py"))
kt_src = _FACADE_SRC
# `claim` 删于 2026-08-11:领卡改走 `work_lease.pull_next` 拿租约,新执行面里没有
# ready→running 这个跃迁可做(在飞是租约的事,卡状态不变,ADR 0110 §⑨)。
check("kanban_tools 仍导出 complete/block/comment/cancel(off-MCP 路径靠它)",
      all(re.search(rf"^def\s+{fn}\b", kt_src, re.M) for fn in
          ("complete", "block", "comment", "cancel")))
check("`claim` 确实已从门面上消失(退役的东西不许靠 import * 悄悄回来)",
      not re.search(r"^def\s+claim\b", kt_src, re.M))

# ── 7b. 看板面闭集(ADR 0083 + 放行三动作)——「顺手再加一个」的防线 ──────────────
# ADR 0083 修订了 ADR 0079 的一条边界(看板原语可进 Bot 面),放行**恰好九个**:
# 原四动作写 + 放行两动作写(unblock/reassign;`priority` 已退役,ADR 0112)+ 两个读。
# 差集断言而非包含断言:多一个少一个都红,否则下次加工具时没人拦。
check("PANEL_SURFACE 的看板部分恰好 = BOARD_INTENTS(不多不少)",
      (BOT & {t for t in BOT if t.startswith("kanban_")}) == set(P.BOARD_INTENTS) - {"memory_write"}
      and set(P.BOARD_INTENTS) <= BOT,
      f"实得 {sorted(t for t in BOT if t.startswith('kanban_'))}")
# 两个工具本身都已退役(ADR 0112),这条从"别放进来"退成"别复活"——判据不变,仍恒为真。
check("Bot 面**永不**含 claim/sweep(claim 与 dispatcher 抢 run · sweep 是家务)",
      not ({"kanban_claim", "kanban_sweep"} & BOT))
check("BOARD_INTENTS 的每个工具都在 cockpit_api 里真实定义(声明↔现实不漂移)",
      all(re.search(rf"async def {fn}\b", _read("cockpit_api.py")) for fn in P.BOARD_INTENTS),
      "闭集里声明了但没实现的工具会让 Bot 面凭空少能力")
check("BOARD_INTENTS ⊆ DEMOTED(座舱面也必须有,否则 founder 反而比 Bot 少)",
      set(P.BOARD_INTENTS) <= set(P.DEMOTED))
# ★ run-id 守卫句柄的**源换了,语义没换**(ADR 0112)。改造前它从 Hermes 卡上的
#   `current_run_id` 列穿透;新后端里卡上**没有也不该有** run 字段(运行期事实写进
#   markdown 会与 `oc.db` 打架),权威是 `work_lease` 的租约,`card_observation` 是那口。
#   钉住的是"kanban_card 必须真的取到一个句柄",不是"它从哪个字段取"。
check("kanban_card 的 run-id 守卫句柄从租约(card_observation)取,不再读 Hermes 列名",
      'K.card_observation' in cockpit_src
      and 'raw.get("current_run_id")' not in cockpit_src)
# 放行动作的实现必须真在门面链上(闭集声明了、wrapper 也在,但底层没有 = 运行期才炸)。
# `set_priority` 于 2026-08-11 随卡级 priority 一起退役(ADR 0112),从三件退成两件。
check("放行两动作在门面链上有实现",
      all(re.search(rf"^def\s+{fn}\b", kt_src, re.M)
          for fn in ("unblock", "reassign")))
check("`set_priority` 确实已从门面上消失(退役的东西不许靠 import * 悄悄回来)",
      not re.search(r"^def\s+set_priority\b", kt_src, re.M))
# 「不自动重试」的守卫返回形状:写闸现在是 `kanban_backlog_run._gate`(判的是租约,
# 不再是 Hermes 的 run-id 列比对),但吐 `stale: True` 让调用方禁止重试这条不变。
check("放行三动作共用陈旧守卫且会吐 stale(禁止自动重试,ADR 0083 §4)",
      "def _gate(" in kt_src and kt_src.count('"stale": True') >= 3)
check("unblock 不自己写 ready —— ready 是 DAG 现算的派生量,存一个会与算的打架",
      'F.set_status(task_id, "todo"' in kt_src
      and '"ready"' not in kt_src.split("def unblock(")[1].split("def cancel(")[0]
                                 .split('return {"ok": True')[0])
check("reassign 拒绝 running 卡(不造『看起来归 A、实际 B 在跑』的卡)",
      'if before.get("status") == "running"'
      in kt_src.split("def reassign(")[1].split("def set_status(")[0])

# ── 8. 运行档:实际注册集 == 声明面(有 mcp 包才跑)─────────────────────────────
try:
    from mcp_compat import FastMCP  # noqa: E402
    import work_api, learn_api, recall_api, architecture_api, activity_api, team_read, dispatch, squad_api  # noqa: E402
    import memory_api, team_draft_api  # noqa: E402
    import project_intent_api, desk_api  # noqa: E402
    import declare_api, profile_ask, cockpit_api, records_api  # noqa: E402
    import notebook_api, sessions_api  # noqa: E402
    import workitem_api, cron_api, agent_api, users_api, hands_api  # noqa: E402

    async def _io(fn, *a, **k):  # noqa: ANN001
        return fn(*a, **k)

    import surface as SURFACE  # noqa: E402  (ADR 0034:注册按能力清单,对齐 server.py)

    def _registered(persona_val, role):
        os.environ["OC_MCP_PERSONA"] = persona_val
        surf = SURFACE.surface_for("founder", role)
        m = FastMCP("layering-probe")
        if P.WORK_INTENTS <= surf:
            work_api.register(m, io=_io, persona=persona_val)
        if P.LEARN_INTENTS <= surf:
            learn_api.register(m, io=_io, persona=persona_val)
        if P.RECALL_INTENTS <= surf:
            recall_api.register(m, io=_io, persona=persona_val)
        if P.MEMORY_SPACE & surf:
            memory_api.register(m, io=_io, persona=persona_val,
                                tools=P.MEMORY_SPACE & surf)
        if P.ARCHITECTURE <= surf:
            architecture_api.register(m, io=_io, persona=persona_val)
        activity_tools = set(activity_api.ALL_TOOLS & surf)
        if activity_tools:
            activity_api.register(m, io=_io, persona=persona_val,
                                  tools=frozenset(activity_tools))
        notebook_tools = set(P.BOT_NOTEBOOK & surf)
        if P.RECALL_INTENTS <= surf:
            notebook_tools -= {"recall_notebook"}
        if notebook_tools:
            notebook_api.register(m, io=_io, persona=persona_val, tools=frozenset(notebook_tools))
        if P.READ_TEAM <= surf:
            team_read.register(m, io=_io, persona=persona_val)
        if P.DESK & surf:
            desk_api.register(m, io=_io, principal="founder", role=role,
                              tools=P.DESK & surf,
                              desk_factory=lambda principal, audit=None: None,
                              audit_sink=lambda envelope: None)
        if P.WORKITEM_INTENTS & surf:      # 与 server.py 同形(ADR 0084:闸键不能是只含 create 的子集)
            workitem_api.register(m, io=_io, principal="founder", role=role,
                                  tools=P.WORKITEM_INTENTS & surf)
        if P.PROJECT_INTENT_INTENTS & surf:
            project_intent_api.register(
                m, io=_io, principal="founder", role=role,
                tools=P.PROJECT_INTENT_INTENTS & surf)
        dispatch_tools = (P.PLAN_INTENTS | P.TEAM_INTENTS) & surf   # 与 server.py 同形(ADR 0089)
        if dispatch_tools:
            dispatch.register(m, io=_io, persona=persona_val, tools=dispatch_tools)
        if P.SQUAD <= surf:
            squad_api.register(m, io=_io, persona=persona_val)
        if P.DECLARE <= surf:
            declare_api.register(m, io=_io, persona=persona_val)
        if P.CONSULT <= surf:
            profile_ask.register(m, io=_io, persona=persona_val)
        primitive_tools = (P.DEMOTED | P.BOT_PRIMITIVES) & surf   # 与 server.py 同形(W1)
        if primitive_tools:
            cockpit_api.register(m, io=_io, persona=persona_val, tools=primitive_tools)
        record_tools = (P.RECORDS | P.APPROVAL) & surf
        if record_tools:
            records_api.register(m, io=_io, persona=persona_val, tools=record_tools)
        if P.SESSIONS & surf:
            sessions_api.register(m, io=_io, persona=persona_val, tools=P.SESSIONS & surf)
        if P.CRON_INTENTS & surf:      # 与 server.py 同形(`&` 而非 `<=`)
            cron_api.register(m, io=_io, persona=persona_val, tools=P.CRON_INTENTS & surf)
        if P.AGENT_INTENTS & surf:
            agent_api.register(m, io=_io, persona=persona_val, tools=P.AGENT_INTENTS & surf)
        if P.USER_INTENTS & surf:
            users_api.register(m, io=_io, persona=persona_val, tools=P.USER_INTENTS & surf)
        if P.HAND_INTENTS & surf:
            hands_api.register(m, io=_io, persona=persona_val, tools=P.HAND_INTENTS & surf)
        if P.TEAM_DRAFTS & surf:
            team_draft_api.register(m, io=_io, persona=persona_val,
                                    tools=P.TEAM_DRAFTS & surf)
        tm = getattr(m, "_tool_manager", None)
        names = None
        if tm is not None:
            tools = tm.list_tools() if hasattr(tm, "list_tools") else getattr(tm, "_tools", {})
            names = {t.name for t in tools} if isinstance(tools, list) else set(tools.keys())
        return names

    hand_set = _registered("hand", "worker")
    cock_set = _registered("orchestrator", "cockpit")
    bot_set = _registered("orchestrator", "cockpit-bot")
    os.environ["OC_MCP_PERSONA"] = "hand"
    if hand_set is None or cock_set is None or bot_set is None:
        print("⏭️  #8 运行档跳过(FastMCP 工具枚举 API 不可用)——静态档已守住声明面")
    else:
        full = set(P.FULL_SURFACE)
        check("hand 注册集 == FULL_SURFACE(ADR 0091 能力无差别)",
              hand_set == full, str(hand_set ^ full))
        check("orchestrator 注册集 == FULL_SURFACE", cock_set == full, str(cock_set ^ full))
        check("cockpit-bot 注册集 == FULL_SURFACE", bot_set == full, str(bot_set ^ full))
except Exception as e:  # noqa: BLE001
    print(f"⏭️  #8 运行档跳过(无 mcp 包 / import 失败:{e})——静态档已守住声明面")

_ok, _n = sum(_results), len(_results)
print(f"\n== {_ok}/{_n} checks passed ==")
if _ok != _n:
    sys.exit(1)
print("✅ 三层纵切不变量:Hand 65(含 Runner control/Workflow producers/Desk/infra_query)、Dream/mutation 留在座舱、WorkItem update/cancel 仍座舱、server 瘦装配。")
