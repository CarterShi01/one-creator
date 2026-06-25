#!/usr/bin/env python3
"""Offline selftest for the ADR 0020 intent channel(借用 CC 大脑拆卡版,2026-06-15)—
consult(只读决策信息)+ plan_commit(你+Opus 拆好定稿→原生结构落卡)。

两段:
  A. 纯离线(无 hermes_cli):consult 的 roster 相关度 / 缺口 / 只读。
  B. 落卡(需 hermes_cli=容器内或 vendor 已 checkout):plan_commit=stage_plan 真落卡
     + assignee 校验对齐①(非法→default)。无 hermes_cli 时 SKIP(不判失败)。

NOTE(2026-06-15):① HITL 治理门已整体移除;② plan_request/think_tools(便宜①草拆预览)
已删——②的拆解直接交给 CC 的 Opus,见 docs/oc-system-model §2.6。本测试只验 consult + 落卡。
Run:  python3 brain-mcp/selftest_planreq.py
"""
import os
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)

import team_tools as TEAM  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def section_a_offline():
    # --- consult:决策信息只读面 ---
    r = TEAM.consult("谁来写后端接口并部署上线")
    names = [x["name"] for x in r.get("recommended_roles", [])]
    check("consult 推荐到执行类角色(dev/devops/architect 之一)",
          any(n in names for n in ("dev", "devops", "architect")), str(names))
    check("consult 不再返回 gate_risk(已移除)", "gate_risk" not in r)
    r2 = TEAM.consult("市场调研和竞品分析")
    # market-researcher 已并入 researcher(2026-06-18 角色重构 29→27)。
    check("consult 调研意图→researcher 居前",
          r2.get("recommended_roles") and r2["recommended_roles"][0]["name"] == "researcher",
          str([x["name"] for x in r2.get("recommended_roles", [])][:3]))
    check("consult 空问题→error", "error" in TEAM.consult(""))
    rg = TEAM.consult("zzzqqq xxyy wwjj kkpp")  # 纯 ascii 乱码:roster 里无任何重叠
    check("consult 无匹配→gap 提示(能力缺口)",
          not rg.get("recommended_roles") and bool(rg.get("gap")), str(rg.get("gap"))[:40])
    check("consult 只读:返回里没有任何'已落卡'字段(无 created/id)",
          "created" not in r and "card_id" not in r)


def section_b_staging():
    """需要 hermes_cli(容器内 /opt/hermes,或 OC_HERMES_SRC 指向已 checkout 的 vendor)。"""
    src = os.environ.get("OC_HERMES_SRC")
    if src and src not in sys.path:
        sys.path.insert(0, src)
    try:
        from hermes_cli import kanban_db as kb  # noqa: F401
    except Exception as e:  # noqa: BLE001
        print(f"\n⏭  SKIP 落卡段(B):hermes_cli 不可用({e}). 容器内或 vendor checkout 后跑此段。")
        return
    import plan_tools as PLAN

    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    cfg = {"kanban": {}}
    subtasks = [
        {"title": "出落地页中文版", "assignee": "dev"},
        {"title": "部署上线落地页", "assignee": "devops", "depends_on": [0]},
    ]

    # 落卡:无 dispatcher 硬门、无 HITL 门(均已移除)→ 直接结构化落卡
    res = PLAN.stage_plan(subtasks, goal="上线落地页", db_path=db, cfg=cfg)
    check("plan_commit:不再有 refused 拒绝(dispatcher 硬门已移除)", not res.get("refused"),
          str(res.get("reason", ""))[:40])
    staged = res.get("staged", [])
    check("plan_commit:审过的计划真落成卡(≥2)", len(staged) >= 2, str(res.get("counts", {})))
    titles = [c.get("title", "") for c in staged]
    check("plan_commit:'部署上线'卡正常落卡(不再被门控)", any("上线" in t for t in titles), str(titles))

    # profile 落点对齐①:非法 assignee(瞎编的角色)被改写成真 profile(default),不搁死
    bad = [{"title": "瞎编角色卡", "assignee": "totally-not-a-real-role-xyz"}]
    res2 = PLAN.stage_plan(bad, goal="非法 assignee 探针", db_path=db, cfg=cfg)
    a2 = (res2.get("staged") or [{}])[0].get("assignee")
    check("plan_commit:非法 assignee 被改写成真 profile(对齐①,不搁死)",
          a2 and a2 != "totally-not-a-real-role-xyz", f"assignee={a2}")

    shutil.rmtree(d, ignore_errors=True)


def main():
    section_a_offline()
    section_b_staging()
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp 意图通道(ADR 0020,借 CC 大脑版):consult 只读 + plan_commit 落卡"
          "(assignee 校验对齐①)功能正确(HITL 门 + plan_request/think_tools 已删)。")


if __name__ == "__main__":
    main()
