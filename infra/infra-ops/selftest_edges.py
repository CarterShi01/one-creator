#!/usr/bin/env python3
"""Behavioural gate over the Infra relation projection. See
docs/design/6-infra/infra.md §3.

    python3 infra/infra-ops/selftest_edges.py

`api.edges()` unifies relations that are scattered across fields and strings into
triples. This gate watches five things:

    1. no jsonschema needed  — the projection must not be blocked by a validator
                               that is not installed on every machine
    2. all six edge kinds     — one missing means a class of relation is invisible
                                again
    3. transport is the criterion — stdio ⇒ no backed_by; http ⇒ must land on an
                                object or be judged public SaaS
    4. a self-loop is not a relation — a probe checking its own object is not
                                       borrowing another object's check
    5. derived ≠ declared     — every edge carries `via`, so an inferred edge never
                                poses as a declared one

Read-only: writes no file, changes no declaration; `graph_findings()` reports
drift and never repairs.

stdlib + PyYAML.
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
    # Assert what the derivation recognizes, not what the live data looks like.
    #    Asserting "all six edge kinds appear in live data" is brittle: when
    #    upstream declarations legitimately drop the last user of an edge kind, the
    #    gate goes red while the derivation is perfectly fine.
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

    # The stdio counter-example used to be read from Team's catalog. That document
    # is gone and `_catalog_http_leaves()` answers with nothing until capabilities
    # get a source again, so this section is vacuous on live data — the fixture in
    # section ② is what still proves the derivation works.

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
        api._is_gitignored("external/router/cli-proxy-api/auths/oc-probe-missing"))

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
    """Run `edges()` over a synthetic declaration, answering whether the derivation
    recognizes all six edge kinds.

    Separate from live data because an edge kind dropping to zero there is normal
    declaration evolution, not a broken derivation. Merged into one assertion, a
    real break would be indistinguishable.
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
            # where backed_by lands: the hostname must match the catalog endpoint
            {"name": "c-svc", "layer": "compose", "declared_in": "docker-compose.yml",
             "surfaces": ["x://y"], "depends_on_refs": ["infra://c-data"],
             "doctor": {"check": "container:oc-c-svc"}},
            {"name": "c-data", "layer": "data-store",
             "doctor": {"check": "backup-age:c-data:1"}},
            # checked_via: borrow another object's backup check (self-loops are filtered out)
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
