#!/usr/bin/env python3
"""Offline selftest for the persona gate (ADR 0011 hand 面失明) + 三层纵切的面集合。
No MCP/network. 深结构/注册不变量在 selftest_layering.py;本测只验 persona 机制 + 面集合关系。"""
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def reload_persona():
    import persona
    return importlib.reload(persona)


def main():
    # default (unset) = hand
    os.environ.pop("OC_MCP_PERSONA", None)
    P = reload_persona()
    check("默认 persona=hand", P.persona() == "hand" and not P.is_orchestrator())
    d = P.denied("team_commit")
    check("denied 形状(error/tool/persona/hint)",
          d.get("error") == "orchestrator-only" and d.get("tool") == "team_commit"
          and d.get("persona") == "hand" and "orchestrator" in d.get("hint", ""))

    # orchestrator opt-in
    os.environ["OC_MCP_PERSONA"] = "orchestrator"
    P = reload_persona()
    check("OC_MCP_PERSONA=orchestrator → is_orchestrator", P.is_orchestrator())
    os.environ["OC_MCP_PERSONA"] = "hand"
    P = reload_persona()
    check("显式 hand 仍是 hand", not P.is_orchestrator())

    # ── 面集合(三层纵切的真相源)──────────────────────────────────────────
    INT, HAND, COCK = set(P.INTENTS), set(P.HAND_SURFACE), set(P.COCKPIT_SURFACE)
    TEAM, DEM = set(P.TEAM_INTENTS), set(P.DEMOTED)
    SQUAD, DECLARE = set(P.SQUAD), set(P.DECLARE)
    CONSULT, RECORDS, CONTEXT = set(P.CONSULT), set(P.RECORDS), set(P.CONTEXT)
    BOT = set(P.BOT_SURFACE)

    TASK = set(P.TASK_INTENTS)
    WORKITEM = set(P.WORKITEM_INTENTS)
    check("INTENTS = 29(既有 14 + Task 兼容 8 + WorkItem 6 + context_read)",
          len(INT) == 29, str(sorted(INT)))
    check("HAND_SURFACE = 20(既有 12 + scoped Task 8)⊆ INTENTS", len(HAND) == 20 and HAND <= INT)
    check("HAND_SURFACE 恰好 = work/learn/recall/team-read + scoped Task tools",
          HAND == {"work_next", "work_context", "work_signal", "work_alive", "work_report",
                   "learn_deposit", "recall_memory", "recall_notebook", "recall_board",
                   "team_surface", "team_roster", "team_resources"} | TASK)
    check("context_read 只在 Cockpit surface", CONTEXT == {"context_read"} and CONTEXT.isdisjoint(HAND))
    check("BOT_SURFACE 恰好 10 个终端依赖(WorkItem create + 临时 task_send 兼容)",
          len(BOT) == 10
          and {"context_read", "profile_ask", "memory_write", "task_send", "workitem_create",
               "record_append"} <= BOT
          and not BOT & {"work_next", "task_claim", "task_report", "task_get", "task_list", "task_cancel",
                         "record_list", "kanban_complete", "kanban_sweep", "workitem_get",
                         "workitem_list", "workitem_update", "workitem_accept", "workitem_cancel"})
    check("WorkItem 业务面 cockpit-only;Bot 仅 create;Hand 零 WorkItem 工具",
          WORKITEM.isdisjoint(HAND) and (BOT & WORKITEM) == {"workitem_create"})
    check("team 写/编排(commit/discuss)cockpit-only;只读咨询(surface/roster/resources)在手面(ADR 0041)",
          TEAM == {"team_commit", "team_discuss"} and TEAM.isdisjoint(HAND)
          and {"team_surface", "team_roster", "team_resources"} <= HAND)
    check("DEMOTED 原语不在手面(失明守住)", DEM.isdisjoint(HAND))
    check("COCKPIT_SURFACE = HAND + 全部 cockpit capability",
          COCK == HAND | TEAM | DEM | SQUAD | DECLARE | CONSULT | RECORDS | CONTEXT | WORKITEM)
    check("surface_for(hand)=HAND_SURFACE · surface_for(orchestrator)=COCKPIT_SURFACE",
          set(P.surface_for("hand")) == HAND and set(P.surface_for("orchestrator")) == COCK)
    # 关键失明不变量:team 写/编排 + 写/家务原语永不在手面(只读团队咨询允许,ADR 0041)
    leaks = HAND & (TEAM | DEM | SQUAD | DECLARE | CONSULT | RECORDS | CONTEXT | WORKITEM)
    check("手面零泄漏(无 team 写/编排、写原语、声明、咨询、Records 或 Context)", not leaks, str(leaks))

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
