#!/usr/bin/env python3
"""Offline selftest for the persona gate (ADR 0011 hand 面失明). No MCP/network."""
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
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
    d = P.denied("kanban_list")
    check("denied 形状(error/tool/persona/hint)",
          d.get("error") == "orchestrator-only" and d.get("tool") == "kanban_list"
          and d.get("persona") == "hand" and "orchestrator" in d.get("hint", ""))

    # orchestrator opt-in
    os.environ["OC_MCP_PERSONA"] = "orchestrator"
    P = reload_persona()
    check("OC_MCP_PERSONA=orchestrator → is_orchestrator", P.is_orchestrator())
    os.environ["OC_MCP_PERSONA"] = "hand"
    P = reload_persona()
    check("显式 hand 仍是 hand", not P.is_orchestrator())

    # the gated set is exactly the whole-board/whole-team/control tools
    # (ADR 0020:plan_commit 落卡=控制写入,亦在编排面)
    must_gate = {"kanban_list_ready", "kanban_list", "kanban_boards", "kanban_cancel",
                 "roster_query", "team_manifest", "kanban_sweep", "kanban_digest",
                 "plan_commit"}  # reflux v2(ADR 0021 修订):reflux_replay 工具已删,reflect 走 cron 脚本
    check("ORCHESTRATOR_ONLY = 预期 9 个", set(P.ORCHESTRATOR_ONLY) == must_gate,
          str(set(P.ORCHESTRATOR_ONLY) ^ must_gate))
    # hand keeps the work/report/recall essentials + ADR 0020 请求/咨询面 + ADR 0021 学习回流
    must_keep = {"my_work", "kanban_claim", "kanban_get", "kanban_comment",
                 "kanban_complete", "kanban_block", "kanban_check", "report",
                 "consult", "reflux_deposit"}  # 0020 plan_request 已删(②拆解交给 CC Opus);0021 回流
    check("HAND_SURFACE 含 work/report/recall + 咨询面", must_keep <= set(P.HAND_SURFACE))
    check("HAND_SURFACE 不再含 plan_request(已删)", "plan_request" not in set(P.HAND_SURFACE))
    check("两集合不相交", not (set(P.ORCHESTRATOR_ONLY) & set(P.HAND_SURFACE)))

    # server.py actually guards each orchestrator-only tool (one guard per tool)
    src = open(os.path.join(HERE, "server.py"), encoding="utf-8").read()
    for t in must_gate:
        check(f"server.py 守卫了 {t}", f'PERSONA.denied("{t}")' in src)
    check("server.py 导入 persona", "import persona as PERSONA" in src)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
