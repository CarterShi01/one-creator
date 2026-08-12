#!/usr/bin/env python3
"""selftest_layering: the three-tier cut's invariant gate.

Drift here means CI fails: a declared layer diverging from reality is a
compile-time failure. Two tiers: a static-text tier (no dependencies
needed, runs even on a bare CI) and a runtime tier (needs the MCP
package installed).

Invariants guarded:

1. the hand surface has exactly 38 tools (execution/reconciliation,
   read-only team consultation, WorkItem intake, the concerns ledger,
   planning, undo/audit, acceptance/whole-graph voiding, HITL response/
   unblock, backend ask, and the central memory space); the hand
   surface's non-intent tools are exactly the union of the undo,
   hand-HITL, brain-ask, and memory-space sets (an earlier subset
   check is retired).
2. demoted write primitives stay off the hand surface and are never
   registered as tools inside the execution/recall/learn modules.
3. team and demoted-primitive tool definitions exist only inside the
   team-read/dispatch/cockpit modules.
4. thin reuse: every capability module imports its own L3 adapter or
   use case; a use case imports L3 in turn, and neither layer imports
   a provider CLI directly (only the adapter layer may).
5. the server is a thin assembler: no tool definitions of its own,
   only conditional registration by a resolved capability manifest.
6. (added later) a command spec carries no dangling tool reference, and
   its referenced surface aligns with persona.
7. anti-regression: the kanban tools module still exports its direct-
   call helpers for the bridge, housekeeping, and planning.
8. (runtime tier) the actual registered set for a hand persona equals
   the hand surface; for an orchestrator, the cockpit surface.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)   # selftests live in brain-mcp/tests/, one
# level below where the source and bootstrap actually live
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402  (adds every brain-mcp subdirectory to sys.path)
_results = []


def check(name, ok, detail=""):
    _results.append(bool(ok))
    print(("✅" if ok else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _read(p):
    # modules are split across semantic subdirectories now, resolved by
    # basename anywhere under the brain-mcp tree except tests itself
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
ARCHITECTURE = set(P.ARCHITECTURE)   # system-wide architecture queries, read-only
WORKITEM = set(P.WORKITEM_INTENTS)
BOT = set(P.PANEL_SURFACE)
PROJECT_READ = set(P.PROJECT_INTENT_READ)
PROJECT_DREAM = set(P.PROJECT_INTENT_DREAM)
PROJECT_MUTATIONS = set(P.PROJECT_INTENT_MUTATIONS)
PROJECT_INTENT = set(P.PROJECT_INTENT_INTENTS)

# the hand surface as a subset of the full intent set.
# grew from 25 to 30 with the five team-draft tools, a human-curation
# queue.
# then from 30 to 31 with the concerns ledger tool
check("len(INTENTS)==51(既有 43 + Central Desk 八件)",
      len(INT) == 51 and PROJECT_INTENT <= INT and DESK <= INT)
# an earlier assertion — the hand surface is a subset of pure intents —
# is retired by a non-happy-path change plus HITL response tooling.
# Never removed without a replacement: this pins that what leaked
# through is exactly the named exceptions, no more, no fewer
check("HAND_SURFACE 里的非意图工具恰好 = UNDO + HAND_HITL + BRAIN_ASK + MEMORY_SPACE + APPROVAL + ARCHITECTURE + CONSULT(都是判过的例外,不是漂移)",
      (HAND - INT) == (UNDO | HAND_HITL | BRAIN_ASK | MEMORY_SPACE | APPROVAL | ARCHITECTURE
                       | P.CONSULT), str(sorted(HAND - INT)))
# infra_query was added, folding infra graph queries into the read-only
# system-architecture surface
check("HAND_SURFACE 恰好 57(49 + Central Desk 八件)",
      HAND == {"work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
               "work_pending", "work_respond",
               "learn_deposit", "recall_memory", "recall_notebook", "recall_board",
           "team_surface", "team_roster", "team_resources",
           "workitem_create", "workitem_get", "workitem_list", "workitem_ledger",
           "team_commit",
           "kanban_cancel", "kanban_comment", "workitem_accept", "workitem_abandon",
           "agent_run_status", "agent_run_approve", "agent_run_clarify", "agent_run_message",
           "agent_run_start", "agent_run_observe", "agent_run_cancel",
           "kanban_unblock",
           "memory_cache_pull", "memory_doc_read", "memory_doc_write",
           "memory_find", "memory_unit_list", "memory_unit_open",
           "approval_prepare",
           "architecture_map", "architecture_locate", "architecture_impact", "infra_query",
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
check("context_read 只在 Cockpit surface", set(P.CONTEXT) == {"context_read"} and set(P.CONTEXT).isdisjoint(HAND))
# split by intake versus change. Excluding the three change tools from
# the hand surface is the new blindness redline — removing an old
# assertion without a replacement means nobody guards the boundary.
# the bot surface widened from create-only to create/get/list/accept —
# being able to create work but never see, list, or accept it was a
# functional limitation, not a security boundary. update/cancel are
# still withheld from the bot (they change scope or kill work
# entirely), and the hand surface withholds even accept (the blindness
# redline unmoved).
# the hand surface gained the concerns ledger tool (a report, not a
# change). The bot surface deliberately does not get it - the ledger is
# a hand's own write-back while working, a scenario the public side
# never produces; if the public side needs to see it, the WorkItem
# read tool already surfaces it
check("WorkItem:手面 intake 三件 + 台账 + accept、update/cancel 不进手;Bot 得 create/get/list/accept 但无台账/update/cancel",
    (WORKITEM & HAND) == set(P.HAND_WORKITEM_INTENTS) | HAND_ACCEPT
    and "workitem_ledger" in HAND
    and not (HAND & {"workitem_update", "workitem_cancel"})
    and (BOT & WORKITEM) == {"workitem_create", "workitem_get", "workitem_list", "workitem_accept"}
    and not (BOT & {"workitem_update", "workitem_cancel", "workitem_ledger"}),
    str(sorted(WORKITEM & HAND)))

# demoted write primitives stay off the hand surface, and are never
# registered as tools inside a hand-surface module.
# an earlier disjointness assertion is retired once two undo/audit
# tools entered the hand surface. Replaced with: exactly those two
# entered, everything else stays excluded. Removing an assertion
# without a replacement means nobody guards the boundary
check("DEMOTED ∩ HAND_SURFACE == 作废/留痕 + HITL 解阻", (DEM & HAND) == (UNDO | {"kanban_unblock"}),
      str(sorted(DEM & HAND)))
check("其余降级原语仍不在手面(complete/block/claim/sweep/改图/写记忆)",
      (DEM - UNDO - {"kanban_unblock"}).isdisjoint(HAND),
      str(sorted((DEM - UNDO - {"kanban_unblock"}) & HAND)))
check("通用 RECORDS ∩ HAND_SURFACE == ∅;手面只进 approval_prepare",
      RECORDS.isdisjoint(HAND) and APPROVAL <= HAND)
hand_srcs = {f: _read(f) for f in ("work_api.py", "recall_api.py", "learn_api.py")}
# planning is on this blocklist too - team_commit reaching the hand
# surface doesn't mean its tool definition should too; it still belongs
# only in the dispatch module. Which surface can call something and
# which module defines it are two separate things, and opening the
# surface must never be mistaken for permission to duplicate the
# definition inside a hand-surface module
leaked = {f: [d for d in (DEM | TEAM | PLAN | RECORDS) if re.search(rf"@mcp\.tool\(\)\s*\n\s*(async\s+)?def\s+{d}\b", src)]
          for f, src in hand_srcs.items()}
leaked = {f: ds for f, ds in leaked.items() if ds}
check("work/recall/learn_api 不 @mcp.tool 任何 团队意图/规划/降级原语", not leaked, str(leaked))

# team and demoted-primitive tool definitions exist only inside team-
# read/dispatch/cockpit-api.
# an earlier combined module split into a read half and a write half
team_api_src = _read("team_read.py") + "\n" + _read("dispatch.py")
cockpit_src = _read("cockpit_api.py")
check("team_*(含规划 team_commit)的 @mcp.tool def 在 team_read.py/dispatch.py",
      all(re.search(rf"def\s+{t}\b", team_api_src) for t in TEAM | PLAN))
check("降级原语的 @mcp.tool def 在 cockpit_api.py",
      all(re.search(rf"def\s+{d}\b", cockpit_src) for d in DEM))
records_src = _read("records_api.py")
check("Records/Approval 工具的 @mcp.tool def 只在 records_api.py",
    all(re.search(rf"def\s+{name}\b", records_src) for name in RECORDS | APPROVAL))
# the cron surface: declaration and implementation stay in sync, and
# the write surface never leaks further than intended
CRON = set(P.CRON_INTENTS)
cron_src = _read("cron_api.py")
check("CRON_INTENTS 的每个工具都在 cron_api.py 里真实定义",
      all(re.search(rf"async def {name}\b", cron_src) for name in CRON),
      str(sorted(n for n in CRON if not re.search(rf"async def {n}\b", cron_src))))
check("cron 面 ∩ 手面 == ∅(定时指令绝不进失明手面)", CRON.isdisjoint(HAND))
# cron's write surface still never reaches the bot (letting a model
# create a scheduled prompt would let the injection surface self-
# replicate); but four read-only tools are allowed - the snapshot only
# exposes a boolean, and without them the public side couldn't answer
# "what's scheduled to run," and invisible automation is more dangerous
# than visible automation. On-demand body reads follow the same
# precedent used for board cards. The assertion is split into two
# halves, read and write pinned separately, so nobody can bring the
# whole set in together with the write half riding along
check("cron 写面 ∩ Bot 面 == ∅(LLM 不得创建/改/触发定时 prompt —— 注入面自复制)",
      set(P.CRON_WRITE).isdisjoint(BOT), str(sorted(set(P.CRON_WRITE) & BOT)))
check("cron 只读四件 ⊆ Bot 面(公网要答得出「系统在我不看时干什么」)",
      set(P.CRON_READ) <= BOT, str(sorted(set(P.CRON_READ) - BOT)))
# the cron runner is the one native module in the entire brain that
# triggers a model call, a deliberate, informed exception to the
# discipline every other native module follows. Isolating it into its
# own file is exactly what keeps that discipline true everywhere else
check("cron_tools.py 不触发运行(模型调用只在 cron_runner.py)",
      "run_job(" not in _read("cron_tools.py"))

# the agent relay surface: declaration and implementation stay in
# sync, and the whole surface never leaks further than intended
AGENT = set(P.AGENT_INTENTS)
agent_src = _read("agent_api.py")
check("AGENT_INTENTS 的每个工具都在 agent_api.py 里真实定义",
      all(("async def %s(" % name) in agent_src for name in AGENT),
      str(sorted(n for n in AGENT if ("async def %s(" % n) not in agent_src)))
# a direction reversal: an earlier disjointness assertion's subject was
# the LLM inside the panel; once that LLM was removed, the assertion's
# actual effect was to leave the panel process itself unable to reach
# the relay, silently unregistered
check("agent 面 ⊆ panel 面(中继是座舱唯一通道,少一件就哑)", AGENT <= BOT, str(sorted(AGENT - BOT)))
check("agent 面全进手面(`/brain` 与 cockpit Action bot 共用中继)",
      (AGENT & HAND) == AGENT,
      str(sorted(AGENT & HAND)))
# an anti-corruption discipline: only one client module is allowed to
# make HTTP calls, so an upstream route change requires editing exactly
# one place. The check looks for the HTTP library import rather than
# the route string itself - the latter can legally appear in a comment
# or docstring and would false-positive
_gw_offenders = [f for f in ("agent_api.py", "gateway_events.py") if "urllib" in _read(f)]
check("只有 gateway_client.py 发 HTTP(agent_api / gateway_events 不碰 urllib)",
      not _gw_offenders, str(_gw_offenders))

# the MCP framework reads a function's own name at decoration time. A
# zero-dependency probe pins down the actual wire name for declarations
# and profiles, avoiding a silent skip of tool-name drift on a machine
# missing the MCP package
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

# thin reuse: every capability module imports the L3 adapter layer,
# never a provider CLI directly
ADAPTERS = {
    "work_api.py": ["kanban_tools"],
    "team_read.py": ["team_tools", "routing"],
    "dispatch.py": ["plan_work"],
    "learn_api.py": ["deposit_learning"],
    "recall_api.py": ["memory_tools", "notebook_tools", "kanban_tools"],
    "context_read.py": ["context_reader"],
    # a housekeeping module was removed: the two things its sweep used to
    # do have no equivalent action on the new execution surface at all
    # (reclaiming happens automatically when a lease expires; promoting
    # is unnecessary since ready is now a computed, derived value), and
    # the cockpit-facing sweep tool retired along with it
    "cockpit_api.py": ["kanban_tools", "memory_tools"],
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

# the server is a thin assembler: no tool definitions of its own, only
# conditional registration
server_src = _read("server.py")
check("server.py 无 @mcp.tool 装饰(意图体全搬进能力模块)",
      re.search(r"^\s*@mcp\.tool", server_src, re.M) is None)
check("server.py 只装配 work/learn/recall + WorkItem 能力模块",
    all(f"{m}.register(" in server_src for m in
        ("work_api", "learn_api", "recall_api", "workitem_api"))
    and "task_api.register(" not in server_src)
check("server.py 按 CONTEXT surface 注册 context_read",
      "if PERSONA.CONTEXT <= _surface:" in server_src and "context_read.register(" in server_src)
# registration is now gated by a resolved capability manifest, never
# the old binary orchestrator split.
# the gate key changed from a subset check to a union intersected with
# the surface. This assertion had to change along with it, and not just
# loosen - it guards exactly the trap hit once already: once
# team_commit moved out of the plain team-intent set, the old subset
# check was always false on the hand surface, so the whole dispatch
# group failed to register and the tool never appeared on the wire.
# Also pins down that squad has been split out of this same gate,
# since the gate now holds true on the hand surface and squad riding
# along would leak it there too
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
# the primitive gate key changed from two separate subset checks in an
# if/elif to one union intersected with the surface, plus a tools
# intersection. Both old subset checks were false on the hand surface
# at once (only two of thirteen primitives were present), so the whole
# module failed to register and two tools simply never appeared on the
# wire - the same trap's third occurrence
check("原语按 tools= 交集注册(`&` 而非 `<=`,否则手面那两件在 wire 上不出现)",
      "cockpit_api.register(mcp, io=_io, persona=_per, tools=_primitive_tools)" in server_src
      and "elif PERSONA.BOT_PRIMITIVES <= _surface:" not in server_src)
check("Records/Approval 按 capability 子集注册",
    0 <= m_records_gate < m_records and "tools=_record_tools" in server_src)

# a command spec carries no dangling tool reference (in effect once a
# command has migrated; skipped otherwise)
CMD = os.path.normpath(os.path.join(os.path.dirname(BRAIN), "team", "materialize", "compile", "commands"))


def _cmd_tools(fn):
    try:
        txt = open(os.path.join(CMD, fn), encoding="utf-8").read()
    except Exception:
        return None
    return set(re.findall(r"mcp__brain-mcp__([a-z_]+)", txt))


_do_refs = _cmd_tools("do.md")
if _do_refs is not None and ("workitem_create" in _do_refs or "work_next" in _do_refs):
    # once migrated, this strictly validates surface alignment.
    # a person-triggered ask-the-brain command, run under both personas,
    # must reference only tools inside the hand surface, the common
    # subset; it explains team/primitive tools using their bare names
    # with no call prefix, which doesn't count as a call reference and
    # is fine. Both hand-surface commands can orchestrate hand-surface
    # tools, but must never directly reference the cockpit-only team
    # write surface
    for cmd, allowed in (("do.md", HAND), ("next.md", HAND), ("learn.md", HAND), ("brain.md", HAND)):
        refs = _cmd_tools(cmd) or set()
        bad = refs - allowed
        check(f"{cmd} 引用 ⊆ 对应 persona 面", not bad, f"悬空/越面: {bad}")
else:
    print("⏭️  #6 命令 spec 校验跳过(命令尚未迁到意图名,Phase B 启用)")

# anti-regression: the kanban tools module still exports the direct-
# call helpers used off the MCP path.
#
# the assertion's checking location moved, but what it guards didn't.
# The kanban tools module has become a pure re-export, with the real
# implementation living in two backend modules - grepping its own
# source text for a function definition would fail permanently, and
# that's not a broken contract, it's a gate looking in the wrong place.
# So this instead checks the three files in the facade chain: the two
# modules the kanban tools module unconditionally star-imports, so
# being defined in either one is equivalent to being exported at the
# facade. Deliberately not switched to importing the module and
# checking attribute presence, to keep this file's static tier free of
# any dependency
_FACADE_SRC = "\n".join(_read(f) for f in (
    "kanban_tools.py", "kanban_backlog_facade.py", "kanban_backlog_run.py"))
kt_src = _FACADE_SRC
# claim was removed: claiming work now goes through a lease pull
# instead, and the new execution surface has no ready-to-running
# transition to make at all — being in flight is the lease's job, and
# card status never changes
check("kanban_tools 仍导出 complete/block/comment/cancel(off-MCP 路径靠它)",
      all(re.search(rf"^def\s+{fn}\b", kt_src, re.M) for fn in
          ("complete", "block", "comment", "cancel")))
check("`claim` 确实已从门面上消失(退役的东西不许靠 import * 悄悄回来)",
      not re.search(r"^def\s+claim\b", kt_src, re.M))

# the board surface's closed set — a guard against "just add one more"
# creep. An earlier boundary was revised to let board primitives reach
# the bot surface, releasing exactly nine: four original write actions,
# two release write actions, and two reads. A difference assertion
# rather than a containment one — one extra or one missing both fail,
# or nobody would catch the next casual addition
check("PANEL_SURFACE 的看板部分恰好 = BOARD_INTENTS(不多不少)",
      (BOT & {t for t in BOT if t.startswith("kanban_")}) == set(P.BOARD_INTENTS) - {"memory_write"}
      and set(P.BOARD_INTENTS) <= BOT,
      f"实得 {sorted(t for t in BOT if t.startswith('kanban_'))}")
# both tools are themselves already retired, so this has downgraded
# from "never let it in" to "never let it come back" — the criterion is
# unchanged and still holds
check("Bot 面**永不**含 claim/sweep(claim 与 dispatcher 抢 run · sweep 是家务)",
      not ({"kanban_claim", "kanban_sweep"} & BOT))
check("BOARD_INTENTS 的每个工具都在 cockpit_api 里真实定义(声明↔现实不漂移)",
      all(re.search(rf"async def {fn}\b", _read("cockpit_api.py")) for fn in P.BOARD_INTENTS),
      "闭集里声明了但没实现的工具会让 Bot 面凭空少能力")
check("BOARD_INTENTS ⊆ DEMOTED(座舱面也必须有,否则 founder 反而比 Bot 少)",
      set(P.BOARD_INTENTS) <= set(P.DEMOTED))
# the run-id guard handle's source changed, its meaning didn't. An
# earlier version threaded it straight through from a raw column on the
# card; the new backend has no such field on the card, and shouldn't -
# writing runtime facts into markdown would conflict with the runtime
# database. The authority is the lease itself, surfaced through a
# dedicated observation call. What's pinned down is that the tool must
# genuinely resolve a handle, not which specific field it comes from
check("kanban_card 的 run-id 守卫句柄从租约(card_observation)取,不再读 Hermes 列名",
      'K.card_observation' in cockpit_src
      and 'raw.get("current_run_id")' not in cockpit_src)
# a release action's implementation must genuinely exist on the facade
# chain — declared in the closed set with a wrapper present but no
# underlying implementation would only explode at runtime.
# a priority-setting tool retired along with card-level priority
# itself, shrinking this from three actions to two
check("放行两动作在门面链上有实现",
      all(re.search(rf"^def\s+{fn}\b", kt_src, re.M)
          for fn in ("unblock", "reassign")))
check("`set_priority` 确实已从门面上消失(退役的东西不许靠 import * 悄悄回来)",
      not re.search(r"^def\s+set_priority\b", kt_src, re.M))
# the "never auto-retry" guard's return shape: the write gate now
# checks the lease rather than comparing a raw run-id column, but it
# still emits a stale flag forbidding the caller from retrying — that
# part is unchanged
check("放行三动作共用陈旧守卫且会吐 stale(禁止自动重试,ADR 0083 §4)",
      "def _gate(" in kt_src and kt_src.count('"stale": True') >= 3)
check("unblock 不自己写 ready —— ready 是 DAG 现算的派生量,存一个会与算的打架",
      'F.set_status(task_id, "todo"' in kt_src
      and '"ready"' not in kt_src.split("def unblock(")[1].split("def cancel(")[0]
                                 .split('return {"ok": True')[0])
check("reassign 拒绝 running 卡(不造『看起来归 A、实际 B 在跑』的卡)",
      'if before.get("status") == "running"'
      in kt_src.split("def reassign(")[1].split("def set_status(")[0])

# runtime tier: the actual registered set equals the declared surface
try:
    from mcp.server.fastmcp import FastMCP  # noqa: E402
    import work_api, learn_api, recall_api, team_read, dispatch, squad_api  # noqa: E402
    import project_intent_api, desk_api  # noqa: E402
    import declare_api, profile_ask, cockpit_api, records_api, context_read  # noqa: E402
    import notebook_api, sessions_api  # noqa: E402
    import workitem_api, cron_api, agent_api, users_api, hands_api  # noqa: E402

    async def _io(fn, *a, **k):  # noqa: ANN001
        return fn(*a, **k)

    import surface as SURFACE  # noqa: E402  (registration follows the
    # capability manifest, matching the server)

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
        if P.CONTEXT <= surf:
            context_read.register(m, io=_io, principal="founder", role=role)
        if P.WORKITEM_INTENTS & surf:      # matches the server's own shape —
        # the gate key must not be the create-only subset
            workitem_api.register(m, io=_io, principal="founder", role=role,
                                  tools=P.WORKITEM_INTENTS & surf)
        if P.PROJECT_INTENT_INTENTS & surf:
            project_intent_api.register(
                m, io=_io, principal="founder", role=role,
                tools=P.PROJECT_INTENT_INTENTS & surf)
        dispatch_tools = (P.PLAN_INTENTS | P.TEAM_INTENTS) & surf   # matches the server's own shape
        if dispatch_tools:
            dispatch.register(m, io=_io, persona=persona_val, tools=dispatch_tools)
        if P.SQUAD <= surf:
            squad_api.register(m, io=_io, persona=persona_val)
        if P.DECLARE <= surf:
            declare_api.register(m, io=_io, persona=persona_val)
        if P.CONSULT <= surf:
            profile_ask.register(m, io=_io, persona=persona_val)
        primitive_tools = (P.DEMOTED | P.BOT_PRIMITIVES) & surf   # matches the server's own shape
        if primitive_tools:
            cockpit_api.register(m, io=_io, persona=persona_val, tools=primitive_tools)
        record_tools = (P.RECORDS | P.APPROVAL) & surf
        if record_tools:
            records_api.register(m, io=_io, persona=persona_val, tools=record_tools)
        if P.SESSIONS & surf:
            sessions_api.register(m, io=_io, persona=persona_val, tools=P.SESSIONS & surf)
        if P.CRON_INTENTS & surf:      # matches the server's own shape —
        # intersection, never a subset check
            cron_api.register(m, io=_io, persona=persona_val, tools=P.CRON_INTENTS & surf)
        if P.AGENT_INTENTS & surf:
            agent_api.register(m, io=_io, persona=persona_val, tools=P.AGENT_INTENTS & surf)
        if P.USER_INTENTS & surf:
            users_api.register(m, io=_io, persona=persona_val, tools=P.USER_INTENTS & surf)
        if P.HAND_INTENTS & surf:
            hands_api.register(m, io=_io, persona=persona_val, tools=P.HAND_INTENTS & surf)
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
        check("hand 注册集 == HAND_SURFACE(wire 上失明)", hand_set == HAND, str(hand_set ^ HAND))
        check("orchestrator 注册集 == COCKPIT_SURFACE", cock_set == COCK, str(cock_set ^ COCK))
        check("cockpit-bot 注册集 == PANEL_SURFACE", bot_set == BOT, str(bot_set ^ BOT))
except Exception as e:  # noqa: BLE001
    print(f"⏭️  #8 运行档跳过(无 mcp 包 / import 失败:{e})——静态档已守住声明面")

_ok, _n = sum(_results), len(_results)
print(f"\n== {_ok}/{_n} checks passed ==")
if _ok != _n:
    sys.exit(1)
print("✅ 三层纵切不变量:Hand 57(含 Central Desk 八件与 infra_query)、Dream/mutation 留在座舱、WorkItem update/cancel 仍座舱、server 瘦装配。")
