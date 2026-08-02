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
    NOTEBOOK_W = set(P.NOTEBOOK_WRITE)
    SESSIONS = set(P.SESSIONS)
    CRON = set(P.CRON_INTENTS)
    BOT = set(P.BOT_SURFACE)

    WORKITEM = set(P.WORKITEM_INTENTS)
    HAND_WI = set(P.HAND_WORKITEM_INTENTS)
    check("INTENTS = 21(既有 14 + WorkItem 6 + context_read)",
          len(INT) == 21, str(sorted(INT)))
    check("HAND_SURFACE = 15 且 ⊆ INTENTS", len(HAND) == 15 and HAND <= INT)
    check("HAND_SURFACE 恰好 = work/learn/recall/team-read/workitem-intake",
          HAND == {"work_next", "work_context", "work_signal", "work_alive", "work_report",
                   "learn_deposit", "recall_memory", "recall_notebook", "recall_board",
                   "team_surface", "team_roster", "team_resources",
                   "workitem_create", "workitem_get", "workitem_list"})
    check("context_read 只在 Cockpit surface", CONTEXT == {"context_read"} and CONTEXT.isdisjoint(HAND))
    check("BOT_SURFACE 恰好 17 个终端依赖(WorkItem create + Board 闭集 + 笔记读写)",
            len(BOT) == 17
            and {"context_read", "profile_ask", "memory_write", "workitem_create", "record_append",
                  "kanban_comment", "kanban_complete", "kanban_block", "kanban_cancel",
                  "kanban_subgraph", "kanban_card",
                  "recall_notebook", "notebook_capture"} <= BOT
                and not BOT & {"work_next",
                               "record_list", "kanban_sweep", "workitem_get",
                         "workitem_list", "workitem_update", "workitem_accept", "workitem_cancel"})
    # ★ ADR 0084:手面按【intake vs 变更】切,不再是「Hand 零 WorkItem 工具」。
    # 旧断言 `WORKITEM.isdisjoint(HAND)` 已作废 —— 但**绝不能只删不补**:
    # 下面这条是新的失明红线,少了它,以后谁顺手把 accept/cancel 加进手面就没有任何东西会拦。
    check("WorkItem:手面恰好 intake 三件;变更三件(update/accept/cancel)永不进手面;Bot 仍仅 create",
          HAND_WI == {"workitem_create", "workitem_get", "workitem_list"}
          and (WORKITEM & HAND) == HAND_WI
          and not (HAND & {"workitem_update", "workitem_accept", "workitem_cancel"})
          and (BOT & WORKITEM) == {"workitem_create"})
    check("team 写/编排(commit/discuss)cockpit-only;只读咨询(surface/roster/resources)在手面(ADR 0041)",
          TEAM == {"team_commit", "team_discuss"} and TEAM.isdisjoint(HAND)
          and {"team_surface", "team_roster", "team_resources"} <= HAND)
    check("DEMOTED 原语不在手面(失明守住)", DEM.isdisjoint(HAND))
    # 笔记写面(行动面 §8):个人笔记是创始人的资产 —— 手的沉淀走 learn_deposit 落项目记忆,
    # 不能直写 notebook。读面(recall_notebook)手一直有,不变。
    check("notebook 写面 cockpit/Bot only;手面只读不写",
          NOTEBOOK_W == {"notebook_capture"} and NOTEBOOK_W.isdisjoint(HAND)
          and "recall_notebook" in HAND and NOTEBOOK_W <= BOT)
    check("COCKPIT_SURFACE = HAND + 全部 cockpit capability",
          COCK == HAND | TEAM | DEM | SQUAD | DECLARE | CONSULT | RECORDS | CONTEXT | WORKITEM
                  | NOTEBOOK_W | SESSIONS | CRON)
    # ★ cron 是**唯一**一个既能写、又一个工具都不进 Bot 面的能力域。这条断言就是那个决定的守卫:
    # Bot 是 LLM,给它建定时 prompt 的能力 = 让注入面**自复制**(注入成功一次 → 留下一个
    # 每天自己再跑一遍的后门)。看板四动作能进 Bot 面(ADR 0083)改的是**既有卡的状态**;
    # cron 写的是**未来要执行的指令** —— 不是同一档风险,别拿前者的先例给后者背书。
    check("cron 全面 cockpit-only:一个都不进 Bot 面 / 手面",
          CRON == set(P.CRON_READ) | set(P.CRON_WRITE)
          and CRON.isdisjoint(BOT) and CRON.isdisjoint(HAND) and CRON <= COCK,
          str(sorted(CRON & (BOT | HAND))))
    check("cron 无 cron_list(列表在快照里,同一份数据不开第二个出口)", "cron_list" not in CRON)
    check("surface_for(hand)=HAND_SURFACE · surface_for(orchestrator)=COCKPIT_SURFACE",
          set(P.surface_for("hand")) == HAND and set(P.surface_for("orchestrator")) == COCK)
    # 关键失明不变量:team 写/编排 + 写/家务原语永不在手面(只读团队咨询允许,ADR 0041;
    # WorkItem intake 三件允许,ADR 0084 —— 故从泄漏集里扣掉,变更三件仍算泄漏)
    leaks = HAND & (TEAM | DEM | SQUAD | DECLARE | CONSULT | RECORDS | CONTEXT
                    | (WORKITEM - HAND_WI) | NOTEBOOK_W)
    check("手面零泄漏(无 team 写/编排、写原语、声明、咨询、Records、Context、笔记写或 WorkItem 变更)",
          not leaks, str(leaks))

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
