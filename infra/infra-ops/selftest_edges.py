#!/usr/bin/env python3
"""Infra 关系投影的行为闸(`docs/design/infra-ontology.md` §三)。

    python3 infra/infra-ops/selftest_edges.py

## 它守什么

`api.edges()` 把**今天散在字段与字符串里的关系**统一成三元组。这份闸盯住五件事:

    ① 不需要 jsonschema         投影不该被校验器的缺席挡住(它在部分机器上没装)
    ② 六种边都在                少一种 = 一类关系又变回不可见
    ③ transport 是判据          stdio ⇒ 零 backed_by;http ⇒ 必须落到对象或判定为公网
    ④ 自环不是关系              `hermes-home` 查自己不是"借用别人的检查"
    ⑤ 派生 ≠ 声明               每条边必须带 `via`,推断出来的边不许冒充声明的边

第 ③ 条是本轮最要紧的:**一个 `transport: http` 的能力指向一个不存在的组件,
今天系统一个字都不会说**。lark 那条链(catalog 的 endpoint 主机名 ↔ 组件名)
唯一的连接是一个 URL 子串,没有任何校验器看着它。

## 它只读

不写任何文件、不改任何声明;`graph_findings()` 报告漂移,绝不自动修。

依赖面:stdlib + PyYAML。
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from infra import api                                              # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def main():
    print("── ① 不依赖 jsonschema ────────────────────────────────────")
    chk("api 未把 jsonschema 拉进来(投影走 _raw_model,不走 model)",
        "jsonschema" not in sys.modules)
    edges = api.edges()
    chk("edges() 跑得出来", bool(edges), len(edges))

    kinds = {e["rel"] for e in edges}
    print("── ② 六种边都在 ──────────────────────────────────────────")
    for rel in ("runs_on", "depends_on", "exposes", "declared_by",
                "checked_via", "backed_by"):
        chk("有 %s 边" % rel, rel in kinds, sorted(kinds))

    print("── ③ transport 是 backed_by 的判据 ───────────────────────")
    http_leaves = api._catalog_http_leaves()
    backed = {e["src"] for e in edges if e["rel"] == "backed_by"}
    names = {"capability://%s" % n for n, _ in http_leaves}
    chk("backed_by 只从 transport:http 的条目来(不从 stdio)",
        backed <= names, sorted(backed - names))

    catalog = api._load_yaml(api.TEAM_CATALOG).get("resources") or []
    stdio = [r["name"] for r in catalog
             if (r.get("mcp") or {}).get("transport") == "stdio"]
    chk("stdio 的 %d 条一律零 backed_by(用时起用完走,无期望态)" % len(stdio),
        not ({"capability://%s" % n for n in stdio} & backed))

    unresolved = [n for n, ep in http_leaves
                  if api._resolve_backing(ep, _component_names())[1] == "unresolved"]
    external = [n for n, ep in http_leaves
                if api._resolve_backing(ep, _component_names())[1] == "external"]
    chk("每条 http 能力要么落到对象、要么判定为公网 SaaS、要么被报成缺口",
        len(backed) + len(unresolved) + len(external) == len(http_leaves),
        (len(backed), unresolved, external, len(http_leaves)))
    chk("公网 SaaS **不**被报成缺口(它正确地没有 infra 对象)",
        all("是 transport:http 但落不到" not in line or
            not any(name in line for name in external)
            for line in api.graph_findings()), external)

    print("── ④ 自环不是关系 ────────────────────────────────────────")
    chk("checked_via 没有自环",
        all(e["src"] != e["dst"] for e in edges if e["rel"] == "checked_via"),
        [e for e in edges if e["rel"] == "checked_via" and e["src"] == e["dst"]])

    print("── ⑤ 派生 ≠ 声明 ─────────────────────────────────────────")
    chk("每条边都带 via(出处)", all(e.get("via") for e in edges))
    chk("推断出来的边自称是推断(components.layer 那条)",
        any("推断" in e["via"] for e in edges if e["rel"] == "runs_on"))
    chk("显式声明的边不自称推断(hands.machine_ref)",
        all("推断" not in e["via"] for e in edges
            if e["rel"] == "runs_on" and e["src"].startswith("hand://")))

    print("── ⑥ declared_in 拆多路径 ────────────────────────────────")
    chk("` + ` 分隔的多路径被拆开",
        api._declared_paths("a.py + b.json") == ["a.py", "b.json"],
        api._declared_paths("a.py + b.json"))
    chk("空值给空列表", api._declared_paths(None) == [])

    print("── ⑦ findings 只读且可解释 ───────────────────────────────")
    findings = api.graph_findings()
    chk("graph_findings() 跑得出来(不需要 jsonschema)", isinstance(findings, list))
    for line in findings:
        print("      · %s" % line)

    print("\ninfra edges selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


def _component_names():
    return {c["name"] for c in api._raw_model()["components"]}


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
