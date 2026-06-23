#!/usr/bin/env python3
"""selftest_workflow_v2.py — workflow v2 引擎回归(确定性,stub runner,无网络无 spend)。

验:① state 初始化 + 三 reducer(overwrite/append/merge)② validate_v2 抓漂移
③ run_graph:线性 / conditional(code_expr 路由)/ fork(map 扇出收集)/ human_approval(pending+resume+checkpoint)
④ shape 检测(tasks→v1 / nodes→v2)⑤ v1 零回归(现有 yaml 仍 v1、仍校验过)。

Run:  python3 workflows/scripts/selftest_workflow_v2.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import workflow as wf1       # noqa: E402
import workflow_v2 as v2     # noqa: E402

_n = [0]
_ok = [0]


def check(name, cond, detail=""):
    _n[0] += 1
    if cond:
        _ok[0] += 1
        print(f"✅ {name}")
    else:
        print(f"❌ {name}" + (f"  — {detail}" if detail else ""))


# ── stub runner:据 node 上的 `_out`(模板,从 state 渲染)产出,模拟节点执行 ──
def stub_runners():
    def run(node, state):
        out = node.get("_out", {})
        if isinstance(out, dict):
            return {k: (v2.render(v, state) if isinstance(v, str) else v) for k, v in out.items()}
        return v2.render(out, state)
    return {"llm": run, "code": run, "tool": run, "human_approval": run}


# ── ① state + reducers ──
def t_state():
    schema = {"fields": [{"name": "a", "type": "str"},
                         {"name": "b", "type": "list", "reducer": "append"},
                         {"name": "c", "type": "dict", "reducer": "merge"}]}
    st = v2.init_state(schema, {"a": "x"})
    check("init_state:默认值 + inputs 覆盖", st == {"a": "x", "b": [], "c": {}}, str(st))
    v2.apply_update(st, {"a": "y"}, schema)
    check("reducer overwrite", st["a"] == "y")
    v2.apply_update(st, {"b": "i1"}, schema); v2.apply_update(st, {"b": ["i2", "i3"]}, schema)
    check("reducer append", st["b"] == ["i1", "i2", "i3"], str(st["b"]))
    v2.apply_update(st, {"c": {"k1": 1}}, schema); v2.apply_update(st, {"c": {"k2": 2}}, schema)
    check("reducer merge", st["c"] == {"k1": 1, "k2": 2}, str(st["c"]))


# ── ② validate_v2 ──
def t_validate():
    good = {"meta": {"name": "g", "version": 1},
            "state_schema": {"fields": [{"name": "x", "type": "str"}]},
            "nodes": [{"id": "a", "kind": "code", "code_ref": "x.py", "writes": "x"},
                      {"id": "b", "kind": "llm", "prompt": "{{x}}", "writes": "x"}],
            "edges": [{"from": "a", "to": "b"}]}
    errs, _ = v2.validate_v2(good, roles=None)
    check("validate 好图无错", not errs, str(errs))

    bad = {"meta": {"name": "b"},
           "state_schema": {"fields": [{"name": "x", "reducer": "nope"}]},
           "nodes": [{"id": "a", "kind": "tool"},                       # 缺 tool_ref
                     {"id": "a", "kind": "code", "code_ref": "x.py"}],   # 重复 id
           "edges": [{"from": "a", "to": "ghost"}],                     # 悬空 to
           "conditional_edges": [{"from": "a", "router": {"kind": "bad"}, "cases": {}}],
           "forks": [{"kind": "map", "worker_node": "nope"}]}           # 缺 id + worker 不存在
    errs, _ = v2.validate_v2(bad, roles=None)
    msgs = " ".join(errs)
    check("validate 抓:缺 tool_ref", "缺 tool_ref" in msgs)
    check("validate 抓:重复 id", "重复" in msgs)
    check("validate 抓:悬空 edge", "ghost" in msgs)
    check("validate 抓:非法 reducer", "reducer" in msgs)
    check("validate 抓:非法 router", "router kind" in msgs)
    check("validate 抓:fork 缺 id/worker", "fork" in msgs)


# ── ③a 线性 ──
def t_linear():
    g = {"meta": {"name": "lin", "version": 1},
         "state_schema": {"fields": [{"name": "x", "type": "str"}, {"name": "y", "type": "str"}]},
         "nodes": [{"id": "n1", "kind": "code", "code_ref": "_", "writes": "x", "_out": {"x": "X"}},
                   {"id": "n2", "kind": "llm", "prompt": "{{x}}", "writes": "y", "_out": {"y": "Y<{{x}}>"}}],
         "edges": [{"from": "n1", "to": "n2"}]}
    st = v2.run_graph(g, {}, stub_runners())
    check("线性:n1→n2,state 正确", st["x"] == "X" and st["y"] == "Y<X>", str(st))


# ── ③b conditional(code_expr 路由)──
def t_conditional():
    g = {"meta": {"name": "cond", "version": 1},
         "state_schema": {"fields": [{"name": "kind", "type": "str"}, {"name": "path", "type": "str"}]},
         "nodes": [{"id": "route", "kind": "code", "code_ref": "_", "writes": "kind", "_out": {}},
                   {"id": "A", "kind": "code", "code_ref": "_", "writes": "path", "_out": {"path": "wentA"}},
                   {"id": "B", "kind": "code", "code_ref": "_", "writes": "path", "_out": {"path": "wentB"}}],
         "conditional_edges": [{"from": "route",
                                "router": {"kind": "code_expr", "expr": "state.kind"},
                                "cases": {"a": "A", "b": "B", "__default__": "B"}}]}
    st = v2.run_graph(g, {"kind": "a"}, stub_runners())
    check("conditional:kind=a → 走 A", st["path"] == "wentA", str(st))
    st = v2.run_graph(g, {"kind": "b"}, stub_runners())
    check("conditional:kind=b → 走 B", st["path"] == "wentB", str(st))
    st = v2.run_graph(g, {"kind": "zzz"}, stub_runners())
    check("conditional:未知 → __default__(B)", st["path"] == "wentB", str(st))


# ── ③c fork map(扇出收集)──
def t_fork():
    g = {"meta": {"name": "fk", "version": 1},
         "state_schema": {"fields": [{"name": "items", "type": "list"},
                                     {"name": "results", "type": "list"},
                                     {"name": "done", "type": "str"}]},
         "nodes": [{"id": "per", "kind": "code", "code_ref": "_", "writes": "per",
                    "_out": {"per": "got:{{__item__}}"}},
                   {"id": "fin", "kind": "code", "code_ref": "_", "writes": "done", "_out": {"done": "all"}}],
         "forks": [{"id": "mapper", "kind": "map", "source_field": "items",
                    "worker_node": "per", "collect_into": "results"}],
         "edges": [{"from": "mapper", "to": "fin"}]}
    st = v2.run_graph(g, {"items": ["a", "b", "c"]}, stub_runners())
    check("fork map:每项扇出 + 收集", st["results"] == ["got:a", "got:b", "got:c"], str(st["results"]))
    check("fork map:扇入后继续 fin", st["done"] == "all", str(st))


# ── ③d human_approval(pending + resume + checkpoint)──
def t_human_approval():
    cp = os.path.join(tempfile.mkdtemp(prefix="wf-cp-"), "cp.json")
    g = {"meta": {"name": "appr", "version": 1},
         "state_schema": {"fields": [{"name": "x", "type": "str"}, {"name": "y", "type": "str"}]},
         "nodes": [{"id": "pre", "kind": "code", "code_ref": "_", "writes": "x", "_out": {"x": "pre"}},
                   {"id": "gate", "kind": "human_approval"},
                   {"id": "post", "kind": "code", "code_ref": "_", "writes": "y", "_out": {"y": "post"}}],
         "edges": [{"from": "pre", "to": "gate"}, {"from": "gate", "to": "post"}],
         "checkpoint": {"enabled": True, "at_nodes": "all"}}
    pended = False
    try:
        v2.run_graph(g, {}, stub_runners(), checkpoint_path=cp)
    except v2.HumanApprovalPending as e:
        pended = (e.node_id == "gate")
    check("human_approval:未批 → pending 抛出", pended)
    check("human_approval:落了 checkpoint", os.path.isfile(cp))
    saved = json.load(open(cp, encoding="utf-8"))
    check("checkpoint:state 已存(x=pre)", saved["state"].get("x") == "pre", str(saved))
    # resume:批准 gate → 继续到 post
    rs = dict(saved["state"]); rs["__next__"] = "gate"
    st = v2.run_graph(g, {}, stub_runners(), resume_state=rs, approvals={"gate"})
    check("human_approval:resume 批准后跑完 post", st.get("y") == "post", str(st))


# ── ④ shape 检测 + ⑤ v1 零回归 ──
def t_shape_and_v1():
    check("shape:nodes → v2", wf1.is_v2({"nodes": []}))
    check("shape:tasks → v1(非 v2)", not wf1.is_v2({"tasks": []}))
    # 现有真 yaml 全是 v1
    paths = wf1.list_workflows()
    allv1 = all(not wf1.is_v2(wf1._load_yaml(p)) for p in paths)
    check(f"v1 零回归:现有 {len(paths)} 个 yaml 全走 v1", allv1)


def main():
    for t in (t_state, t_validate, t_linear, t_conditional, t_fork, t_human_approval, t_shape_and_v1):
        t()
    print(f"\n== {_ok[0]}/{_n[0]} checks passed ==")
    if _ok[0] != _n[0]:
        sys.exit(1)
    print("✅ workflow v2:state/reducer · validate · 线性/conditional/fork/human_approval+resume · shape/v1零回归 —— sound。")


if __name__ == "__main__":
    main()
