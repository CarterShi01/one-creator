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

    print("── ② 六种边的**派生**都还在(在合成 fixture 上验,不在活数据上)──")
    # ⚠️ 这一段 2026-08-11 改过判据。原来断言"活数据里六种边都在",而
    #    活数据会变:上游 ADR 0113 的 storage custody 删掉 `kanban-db` /
    #    `hermes-kanban` 之后,`depends_on` 与 `checked_via` 在真声明里**归零**,
    #    于是这份闸红了 —— 但派生逻辑一行没坏。
    #    **断言"数据长什么样"是脆的;要断言的是"派生认不认得这种边"。**
    fixture_kinds = _fixture_kinds()
    for rel in ("runs_on", "depends_on", "exposes", "declared_by",
                "checked_via", "backed_by"):
        chk("能派生出 %s 边" % rel, rel in fixture_kinds, sorted(fixture_kinds))
    kinds = {e["rel"] for e in edges}
    print("      活数据当前有的边:%s" % ", ".join(sorted(kinds)))
    chk("活数据至少有结构性的三种(runs_on/declared_by/backed_by)",
        {"runs_on", "declared_by", "backed_by"} <= kinds, sorted(kinds))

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
    chk("typed authority URI 不伪装成 repo file",
        api._declared_target("storage://provider.hermes.home/cron/jobs.json")
        == "storage://provider.hermes.home/cron/jobs.json")
    chk("缺席的 gitignored 目录仍识别为 gitignored",
        api._is_gitignored("notebook"))

    print("── ⑦ bridge 端口解析 ─────────────────────────────────────")
    component_names = _component_names()
    chk("Dify 2280 落到 l3-bridge",
        api._resolve_backing("http://172.18.0.1:2280/mcp", component_names)[0]
        == "infra://l3-bridge")
    chk("Top3 8100 落到 l3-bridge-top3",
        api._resolve_backing("http://172.18.0.1:8100/mcp", component_names)[0]
        == "infra://l3-bridge-top3")

    print("── ⑧ findings 只读且可解释 ───────────────────────────────")
    findings = api.graph_findings()
    chk("graph_findings() 跑得出来(不需要 jsonschema)", isinstance(findings, list))
    for line in findings:
        print("      · %s" % line)

    print("\ninfra edges selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


def _component_names():
    return {c["name"] for c in api._raw_model()["components"]}


def _fixture_kinds():
    """在一份**合成声明**上跑 `edges()`,回答"派生认不认得这六种边"。

    与活数据分开的理由见 ②:活数据里某种边归零是**声明的正常演化**,
    不是派生坏了。两件事混在一条断言里,真坏了反而分不出来。
    """
    import json                                                    # noqa: PLC0415
    import shutil                                                  # noqa: PLC0415
    import tempfile                                                # noqa: PLC0415
    import yaml                                                    # noqa: PLC0415

    root = tempfile.mkdtemp(prefix="oc-edges-")
    try:
        def dump(stem, payload):
            with open(os.path.join(root, "%s.yaml" % stem), "w", encoding="utf-8") as fh:
                yaml.safe_dump(payload, fh, allow_unicode=True)

        dump("machines", {"schema_version": 1, "machines": [
            {"name": "m1", "layer": "host", "declared_in": "docker-compose.yml"}]})
        dump("hands", {"schema_version": 1, "hands": [
            {"name": "h1", "machine_ref": "machine://m1", "declared_in": "CLAUDE.md"}]})
        dump("components", {"schema_version": 1, "components": [
            # backed_by 的落点:主机名要与 catalog 的 endpoint 一致
            {"name": "c-svc", "layer": "compose", "declared_in": "docker-compose.yml",
             "surfaces": ["x://y"], "depends_on_refs": ["infra://c-data"],
             "doctor": {"check": "container:oc-c-svc"}},
            {"name": "c-data", "layer": "data-store",
             "doctor": {"check": "backup-age:c-data:1"}},
            # checked_via:借 c-data 的备份检查(自环会被过滤,所以要借别人的)
            {"name": "c-borrow", "layer": "data-store",
             "doctor": {"check": "backup-age:c-data:24"}},
        ]})
        catalog = os.path.join(root, "catalog.yaml")
        with open(catalog, "w", encoding="utf-8") as fh:
            json.dump({"resources": [
                {"name": "cap1", "mcp": {"transport": "http",
                                         "endpoint": "http://c-svc:1234/mcp"}}]}, fh)
        return {e["rel"] for e in api.edges(root, catalog)}
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
