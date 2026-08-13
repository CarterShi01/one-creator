#!/usr/bin/env python3
"""Behavioural gate over infra's agent surface. See docs/design/infra-ontology.md §6.

    python3 infra/infra-ops/selftest_infra_query.py

The pattern: a domain with no write port, a graph structure and many types
reflects into one query tool plus queryable ontology metadata, not N typed tools.
This gate watches six things:

    1. exactly one tool   — adding a node type costs zero resident context; a
                            second tool means the pattern has drifted
    2. kind is compile    — not @read: it has no stable address and joins by argument
    3. self-description works — with no arguments it returns the type graph, edges,
                                procedures and current problems
    4. directions must not mix — a bidirectional traversal reaches the runs_on hub
                                 and blows the answer up into "the whole system"
    5. closed sets reach the schema — `goal`'s enum comes from `Procedure.keys()`,
                                      not a free string
    6. zero mutations     — this Manager may not have a single write method

stdlib + PyYAML; no jsonschema needed.
"""
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
BRAIN = os.path.join(REPO, "brain-mcp")
if BRAIN not in sys.path:
    sys.path.insert(0, BRAIN)

from infra.manager import InfraManager                             # noqa: E402
from infra.model import Procedure                                  # noqa: E402
from domain import CitizenError                                    # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def main():
    manager = InfraManager()
    methods = dict(InfraManager.methods())

    print("── ① 恰好一个工具(常驻 = O(域数),不随类型数增长)──────")
    chk("Manager 只暴露一个方法", len(methods) == 1, sorted(methods))
    chk("它叫 infra_query", "infra_query" in methods, sorted(methods))
    # 生产 server 会先 import `_paths`，其扁平 adapter 里也有一个 `infra.py`。
    # 直接 `from infra.manager` 会被它抢名；统一 architecture_api 必须经无冲突 loader
    # 仍取得这一个 canonical Manager，而不是再造一份 infra MCP adapter。
    runtime = subprocess.run(
        [sys.executable, "-c",
         "import _paths,_repo; m=_repo.infra_manager(); "
         "assert m.__module__ == 'oc_infra_domain.manager'; "
         "assert [n for n in m.__dict__ if n == 'infra_query'] == ['infra_query']"],
        cwd=REPO, env={**os.environ, "PYTHONPATH": BRAIN},
        capture_output=True, text=True)
    chk("生产扁平 import 下仍只加载一个 canonical InfraManager",
        runtime.returncode == 0, runtime.stderr)

    print("── ② kind 是 compile ───────────────────────────────────")
    chk("infra_query 的 kind 是 compile",
        methods["infra_query"].__kind__ == "compile", methods["infra_query"].__kind__)

    print("── ③ 自描述(不给参数 = 这个域有什么)─────────────────")
    overview = manager.infra_query()
    for key in ("types", "edges", "procedures", "how_to", "findings"):
        chk("自描述含 %s" % key, key in overview, sorted(overview))
    chk("类型图非空", bool(overview["types"]))
    chk("边清单非空", bool(overview["edges"]))
    chk("规程清单带 subject_hint(不然 agent 不知道 subject 填什么)",
        all(p.get("subject_hint") for p in overview["procedures"]))

    print("── ④ 方向不许混(hub 爆炸防线)──────────────────────")
    impact = manager.infra_query(start="infra://lark-mcp", depth=2)
    needs = manager.infra_query(start="infra://lark-mcp", direction="needs", depth=2)
    chk("impact 默认生效", impact["direction"] == "impact", impact["direction"])
    chk("lark-mcp 挂了只炸 capability://lark(不是整个系统)",
        impact["reached"] == ["capability://lark"], impact["reached"])
    chk("needs 走反向,拿到它依赖的东西",
        "machine://core-host" in needs["reached"], needs["reached"])
    chk("两个方向的结果不相交(混了就说明方向没生效)",
        not (set(impact["reached"]) & set(needs["reached"])),
        set(impact["reached"]) & set(needs["reached"]))
    core = manager.infra_query(start="machine://core-host", depth=1)
    chk("core-host 挂了炸一大片(≥40)", len(core["reached"]) >= 40, len(core["reached"]))
    for bridge, cap in (("bridge-socat-browser", "a-browser"),
                        ("bridge-socat-win", "a-win"),
                        ("bridge-socat-cu", "a-cu")):
        got = manager.infra_query(start="infra://%s" % bridge,
                                  follow=["backed_by"], depth=1)["reached"]
        chk("%s 断 ⇒ %s 失能" % (bridge, cap), got == ["capability://%s" % cap], got)

    print("── ⑤ 闭集进 schema ─────────────────────────────────────")
    import importlib                                               # noqa: PLC0415
    reflect = importlib.import_module("kernel.boundary.citizen_reflect")
    spec = reflect.tool_specs(InfraManager)[0]
    props = (spec.get("inputSchema") or spec.get("schema"))["properties"]
    chk("反射出恰好一个工具", len(reflect.tool_specs(InfraManager)) == 1)
    chk("goal 带 enum(来自 Procedure.keys() 闭集)",
        props["goal"].get("enum") == sorted(Procedure.keys()), props["goal"])
    # `direction`'s closed set cannot reach the schema today (the annotation is
    # str, and the base only generates enums for Citizen subclasses), so it must be
    # refused loudly at runtime — otherwise a wrong value silently takes the
    # default branch.
    try:
        manager.infra_query(start="infra://lark-mcp", direction="sideways")
        chk("direction 传错值要抛", False, "没抛")
    except CitizenError:
        chk("direction 传错值抛 CitizenError(它的闭集进不了 schema,只能运行时挡)", True)
    try:
        manager.infra_query(goal="onboard-http-mcp")
        chk("goal 不配 subject 要抛", False, "没抛")
    except CitizenError:
        chk("goal 不配 subject 抛 CitizenError", True)

    print("── ⑥ 零 mutation(ADR 0104 不重开)─────────────────────")
    writes = [n for n, f in methods.items()
              if f.__kind__ in ("write", "transition", "append", "document", "amend")]
    chk("一个写方法都没有", not writes, writes)

    print("── ⑦ 「我要做 X」端到端 ────────────────────────────────")
    diff = manager.infra_query(goal="onboard-http-mcp", subject="xiaohongshu")
    chk("报出缺口", bool(diff["missing"]), diff)
    chk("每条缺口带理由", all(m.get("why") for m in diff["missing"]))
    chk("给出可照抄的已完成实例", diff["exemplars"] == ["playwright", "lark"], diff["exemplars"])
    chk("带出硬门", bool(diff["gates"]))

    print("\ninfra_query selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
