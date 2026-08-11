#!/usr/bin/env python3
"""Offline selftest for the ADR 0020 intent channel(借用 CC 大脑拆卡版,2026-06-15)—
consult(只读决策信息)+ plan_commit(你+Opus 拆好定稿→原生结构落卡)。

三段:
  A. 纯离线(无 hermes_cli):consult 的 roster 相关度 / 缺口 / 只读。
  B. WorkItem-bound Backlog 落图入口 + assignee 校验对齐(非法→default)。

NOTE(2026-06-15):① 旧治理层已整体移除;② plan_request/think_tools(便宜①草拆预览)
已删——②的拆解直接交给 CC 的 Opus,见 docs/oc-system-model §2.6。本测试只验 consult + 落卡。
Run:  python3 brain-mcp/selftest_planreq.py
"""
import os
import sys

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
    wrapped = TEAM.consult("这个任务该派给团队里哪个角色(只回角色名):把乘法 bug 修好并补后端实现")
    check("consult 不让路由提问包装词压过实际任务",
          wrapped.get("recommended_roles") and wrapped["recommended_roles"][0]["name"] == "dev",
          str([x["name"] for x in wrapped.get("recommended_roles", [])][:3]))
    check("consult 空问题→error", "error" in TEAM.consult(""))
    rg = TEAM.consult("zzzqqq xxyy wwjj kkpp")  # 纯 ascii 乱码:roster 里无任何重叠
    check("consult 无匹配→gap 提示(能力缺口)",
          not rg.get("recommended_roles") and bool(rg.get("gap")), str(rg.get("gap"))[:40])
    check("consult 只读:返回里没有任何'已落卡'字段(无 created/id)",
          "created" not in r and "card_id" not in r)


def section_a2_subtask_contract():
    """拆卡契约:显式校验报错,**不静默丢弃**(ADR 0089 ④)。

    纯离线 —— `_normalize_subtasks` 不碰 hermes_cli,故这一段永远跑,不 SKIP。
    它守的是一条只在**多规划者**下才显形的性质:落完卡少了两张时,必须分得清
    「planner 本来就只拆了三张」和「拆了五张被规范化悄悄吃掉两张」。
    """
    import plan_tools as PLAN

    # WorkItemStore.list() 的生产契约是 envelope。曾经这里按旧裸 list 迭代，实际
    # 迭代到字符串键并把每次成功落图的 planner provenance 吞成 AttributeError。
    listed = {"items": [{"runtime": {"board_ref": "kanban://demo/wi_demo"}}],
              "errors": []}
    rows = PLAN._listed_workitems(listed)
    check("planner provenance 从 WorkItem list envelope 读取 items",
          rows[0]["runtime"]["board_ref"] == "kanban://demo/wi_demo")

    good = PLAN._normalize_subtasks([
        {"title": "A"},
        {"title": "B", "depends_on": [0]},
        {"title": "C", "body": " x ", "assignee": "dev", "depends_on": [0, 1]},
    ])
    check("合法计划原样通过(标题/依赖边不被改动)",
          [(c["title"], c["parents"]) for c in good] == [("A", []), ("B", [0]), ("C", [0, 1])],
          str(good))

    cases = (
        ("非 dict 项", ["not-a-dict"], ""),
        ("空 title", [{"title": "   "}], ".title"),
        ("depends_on 越界", [{"title": "D", "depends_on": [7]}], ".depends_on[0]"),
        ("depends_on 自环", [{"title": "E", "depends_on": [0]}], ".depends_on[0]"),
        ("depends_on 非数组", [{"title": "F", "depends_on": "nope"}], ".depends_on"),
        ("depends_on 非整数", [{"title": "G", "depends_on": ["x"]}], ".depends_on[0]"),
    )
    for name, payload, field in cases:
        try:
            PLAN._normalize_subtasks(payload)
            check(f"{name} → 显式报错(而非少落一张卡)", False, "没有抛 SubtaskContractError")
        except PLAN.SubtaskContractError as error:
            problems = error.problems
            check(f"{name} → 显式报错,带 index 与字段",
                  len(problems) == 1 and problems[0]["index"] == 0
                  and problems[0]["field"] == field and problems[0]["message"],
                  str(problems))

    # 一次收齐所有问题,不是撞见第一个就返回 —— 一张十件的图否则要来回十次。
    try:
        PLAN._normalize_subtasks([{"title": ""}, "nope", {"title": "H", "depends_on": [9]}])
        check("多处非法 → 一次全报", False, "没有抛")
    except PLAN.SubtaskContractError as error:
        check("多处非法 → 一次全报(index 各自带上)",
              [p["index"] for p in error.problems] == [0, 1, 2], str(error))

    # 整批拒绝:非法计划**一张卡都不落**。半张图比没有图更难收拾 ——
    # 依赖下标是相对本列表的,丢掉一项会让后面所有边错位。
    res = PLAN.stage_plan([{"title": "I"}, {"title": ""}])
    check("stage_plan 非法计划 → 结构化 error,零落卡",
          res.get("error") and res.get("invalid_subtasks") and not res.get("staged"),
          str(res.get("error"))[:70])


def section_b_staging():
    """不允许无主图；已绑定 root 的计划统一进入 Backlog graph writer。"""
    import plan_tools as PLAN
    import backlog_graph_writer as GRAPH
    import kanban_backlog_facade as FACADE

    unbound = PLAN.stage_plan([{"title": "A", "assignee": "dev"}])
    check("stage_plan 不再创建无主 root(所有执行图先有 WorkItem)",
          bool(unbound.get("error")) and not unbound.get("staged"), unbound.get("error"))
    check("prepare_goal 旧无主入口响亮退役",
          bool(PLAN.prepare_goal("A").get("error")))

    original_get, original_write = FACADE.get, GRAPH.write_graph
    captured = []

    def fake_get(task_id, board=None, db_path=None):
        return {"id": task_id, "status": "triage", "board": board}

    def fake_write(root_id, children, **kwargs):
        captured.append((root_id, children, kwargs))
        return {"ok": True, "root_id": root_id, "board": kwargs["board"],
                "staged": [{"id": "TASK-%d" % (i + 1), "title": child["title"],
                            "status": "ready", "assignee": child.get("assignee")}
                           for i, child in enumerate(children)]}

    FACADE.get, GRAPH.write_graph = fake_get, fake_write
    subtasks = [
        {"title": "出落地页中文版", "assignee": "dev"},
        {"title": "部署上线落地页", "assignee": "devops", "depends_on": [0]},
    ]
    try:
        res = PLAN.plan_for_root(subtasks, board="one-creator/wi_bound", root_id="TASK-ROOT")
        check("plan_for_root 把合法图交给唯一 Backlog writer",
              res.get("mode") == "decompose" and len(res.get("staged") or []) == 2
              and captured[0][2]["board"] == "one-creator/wi_bound")

        roles = TEAM.roster_role_names() or []
        bad = [{"title": "瞎编角色卡", "assignee": "totally-not-a-real-role-xyz"}]
        res2 = PLAN.plan_for_root(
            bad, board="one-creator/wi_bound", root_id="TASK-ROOT",
            cfg={"default_assignee": roles[0] if roles else ""})
        a2 = (res2.get("staged") or [{}])[0].get("assignee")
        check("非法 assignee → 有 default 时改写成真 profile",
              bool(roles) and a2 == roles[0], "assignee=%s" % a2)

        res3 = PLAN.plan_for_root(
            bad, board="one-creator/wi_bound", root_id="TASK-ROOT", cfg={})
        a3 = (res3.get("staged") or [{}])[0].get("assignee")
        check("非法 assignee 且无 default → 原样保留并显式 warning",
              a3 == "totally-not-a-real-role-xyz" and res3.get("unresolved_assignee"))
    finally:
        FACADE.get, GRAPH.write_graph = original_get, original_write


def section_c_contract_sync():
    """S2 防漂移闸:`team://surface` 里 `plan_contract` 写的每条硬约束,
    必须真的被 `_normalize_subtasks` 拦下。

    契约是**规则的正面表述**,不是第二份真相 —— 真相在校验器里。两边一旦漂开,
    手就会按一份不作数的说明书拆卡,而那种错**落卡时才暴露**。这道闸把漂移提前到 CI。
    """
    import plan_tools as PLAN
    import routing as ROUTING

    pc = ROUTING.routing_surface([]).get("plan_contract") or {}
    check("contract 存在且四条硬约束齐", len(pc.get("hard") or []) == 4, str(len(pc.get("hard") or [])))

    def rejects(plan):
        try:
            PLAN._normalize_subtasks(plan)
            return False
        except PLAN.SubtaskContractError:
            return True

    check("contract 第2条(title 不能为空)真的被拦",
          rejects([{"title": ""}]))
    check("contract 第3条(depends_on 越界)真的被拦",
          rejects([{"title": "A", "depends_on": [9]}]))
    check("contract 第3条(depends_on 指向自己)真的被拦",
          rejects([{"title": "A", "depends_on": [0]}]))
    check("contract 第4条(依赖成环)真的被拦 —— 两步环",
          rejects([{"title": "A", "depends_on": [1]}, {"title": "B", "depends_on": [0]}]))
    check("contract 第4条(依赖成环)真的被拦 —— 三步环",
          rejects([{"title": "A", "depends_on": [2]}, {"title": "B", "depends_on": [0]},
                   {"title": "C", "depends_on": [1]}]))
    # 第1条(assignee)不在 _normalize_subtasks 里,在 _apply_profile_landing —— 分开考
    #
    names = TEAM.roster_role_names() or []
    kids = [{"title": "X", "assignee": "绝不存在的角色"}]
    _, unresolved = PLAN._apply_profile_landing(kids, cfg={})
    check("contract 第1条(assignee 必须在 roster 里)真的被检出,且不静默",
          len(unresolved) == 1, str(unresolved[:1]))
    kids = [{"title": "Y", "assignee": "绝不存在的角色"}]
    reassigned, _ = PLAN._apply_profile_landing(kids, cfg={"default_assignee": names[0] if names else ""})
    check("有 default_assignee 时改派并记账(不静默改写)",
          bool(names) and kids[0]["assignee"] == names[0] and len(reassigned) == 1)
    # ⚠️ 2026-08-11 更正:这条原来写成
    #     `find_spec("hermes_cli") is None and len(unresolved) == 1`
    #   —— 它**要求本机没装 hermes_cli** 才算过。于是同一份代码在裸机上绿、
    #   在带 vendor 的跑测脚本里红,而红的原因与被测性质毫无关系。
    #   把"这台机器恰好长什么样"写进断言,测的就不再是代码。
    #
    #   要守的性质是「判据源是 OC 自己的 roster,**不经 Hermes**」。
    #   正确的验法是盯**依赖方向**:校验真的跑出了结果,且它用的闭集来自 team roster
    #   —— 装没装 hermes_cli 都一样。
    check("assignee 校验的判据源是 OC roster,与 hermes_cli 在不在场无关",
          len(unresolved) == 1 and bool(names) and "绝不存在的角色" not in names,
          "unresolved=%d · roster 闭集 %d 条" % (len(unresolved), len(names)))


def main():
    # ★ 2026-08-11:**接线在最前面接一次** —— 与生产里组装层的位置一致。
    #   `plan_tools` 不再 import `team_tools`(结构不变量 2:域之间不互相 import,
    #   跨域只经 ref),assignee 判据源改成注入的端口。本文件不经 `app/wiring.py`
    #   (那会拉起整个组装层),所以自己接一份 —— 接的实现与线上逐字相同。
    #
    #   ⚠️ 位置承重:第一版接在 `section_c` 里,而 `section_b` 跑在它**之前**,
    #   于是 section_b 的落卡路径拿不到闭集、非法 assignee 没被改写。
    #   端口是进程级的,接晚了等于没接。
    import plan_tools as PLAN
    PLAN.register_roster_port(TEAM.roster_role_names)
    section_a_offline()
    section_a2_subtask_contract()
    section_b_staging()
    section_c_contract_sync()
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp 意图通道(ADR 0020,借 CC 大脑版):consult 只读 + 拆卡契约显式报错"
          "(ADR 0089 ④)+ plan_commit 落卡(assignee 校验对齐①)功能正确"
          "(旧治理层 + plan_request/think_tools 已删)。")


if __name__ == "__main__":
    main()
