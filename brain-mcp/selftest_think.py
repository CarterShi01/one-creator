#!/usr/bin/env python3
"""Offline selftest for brain-mcp THINK tools (slice 3) — deterministic, no network,
no spend. The engine-① LLM call is injected as a fake, so this validates prompt
assembly, JSON parsing (incl. ``` fences / prose), normalization, the HITL-gate
flag, the engine-① guard, and error handling — all without touching LKEAP.

Run:  python3 brain-mcp/selftest_think.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import think_tools as T  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


# --- fakes: stand in for engine ① (return what tc-code would, fences included) ---
def fake_decompose(_messages):
    # note the ```json fence + trailing prose to exercise tolerant parsing
    return (
        "好的,计划如下:\n```json\n"
        '{"subtasks":['
        '{"title":"设计 X 的 API 契约","rationale":"先定接口再实现","role":"architect",'
        '"depends_on":[],"hitl_gate":false,"acceptance":"接口文档 + 评审通过"},'
        '{"title":"实现并测试 X","rationale":"按契约编码","role":"dev",'
        '"depends_on":[1],"hitl_gate":false,"acceptance":"单测绿"},'
        '{"title":"部署上线并配回滚","rationale":"交付","role":"devops",'
        '"depends_on":[2],"hitl_gate":true,"acceptance":"灰度通过"}'
        "]}\n```\n以上。"
    )


def fake_route(_messages):
    return ('{"assignee_role":"dev","engine":"②-interactive-cc","hitl_gate":false,'
            '"gate":null,"rationale":"多文件编码,需架构判断 → 交互式 CC 执行"}')


def fake_route_gate(_messages):
    return ('{"assignee_role":"devops","engine":"②-interactive-cc","hitl_gate":true,'
            '"gate":"改运行栈/上线","rationale":"上线动生产栈,撞硬门,需创始人 YES"}')


def main():
    # --- decompose_goal ---
    d = T.decompose_goal("做一个 X 功能并上线", chat=fake_decompose)
    check("decompose 返回 3 个子任务", d.get("count") == 3, str(d.get("count")))
    sub = d.get("subtasks", [])
    check("seq 从 1 顺序编号", [s["seq"] for s in sub] == [1, 2, 3])
    check("depends_on 正确解析(第2依赖1)", sub[1]["depends_on"] == [1], str(sub[1]["depends_on"]))
    check("HITL 硬门被标出(上线=true)", sub[2]["hitl_gate"] is True)
    check("非门子任务 hitl_gate=false", sub[0]["hitl_gate"] is False)
    check("role 落进每张卡", sub[0]["role"] == "architect" and sub[1]["role"] == "dev")
    check("acceptance 保留", bool(sub[0]["acceptance"]))
    check("```json 围栏 + 尾部散文被容忍", d.get("count") == 3)

    # --- route_task (string form) ---
    r = T.route_task("给 X 写后端实现", chat=fake_route)
    check("route 选出角色", r.get("assignee_role") == "dev", str(r.get("assignee_role")))
    check("route 引擎=②交互式CC(执行)", r.get("engine") == "②-interactive-cc", str(r.get("engine")))
    check("route 非门任务 hitl_gate=false", r.get("hitl_gate") is False)

    # --- route_task (dict form + HITL gate) ---
    r2 = T.route_task({"title": "上线 X", "body": "部署到生产"}, chat=fake_route_gate)
    check("route 撞硬门 hitl_gate=true", r2.get("hitl_gate") is True)
    check("route 标出具体门", r2.get("gate") == "改运行栈/上线", str(r2.get("gate")))

    # --- engine-① guard (the ADR backstop) ---
    try:
        T.router_chat([{"role": "user", "content": "hi"}],
                      base_url="https://api.anthropic.com", model="tc-code")
        check("guard 拦 Anthropic base_url", False, "no raise")
    except T.LLMError:
        check("guard 拦 Anthropic base_url", True)
    try:
        T.router_chat([{"role": "user", "content": "hi"}], model="claude-opus-4-8")
        check("guard 拦 claude* 模型", False, "no raise")
    except T.LLMError:
        check("guard 拦 claude* 模型", True)

    # --- tolerant JSON extraction ---
    check("_extract_json 解裸对象", T._extract_json('{"a":1}') == {"a": 1})
    check("_extract_json 解围栏", T._extract_json('```json\n{"a":2}\n```') == {"a": 2})
    check("_extract_json 解前后散文", T._extract_json('结果:{"a":3} 完毕') == {"a": 3})

    # --- error handling (no crash) ---
    check("空目标→error", "error" in T.decompose_goal("", chat=fake_decompose))
    check("空任务→error", "error" in T.route_task("", chat=fake_route))
    check("模型返回垃圾→error 不崩",
          "error" in T.decompose_goal("g", chat=lambda m: "not json at all"))

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp think slice: reasoning-on-① wiring functionally sound (offline).")


if __name__ == "__main__":
    main()
