#!/usr/bin/env python3
"""Check the Infra relation projection. See
docs/design/70-operations/operations.md §1.

    python3 oc_app/tests/check_infra_edges.py

`DECLARATIONS.edges()` unifies relations that are scattered across fields and strings into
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

from oc_app.modules.operations.adapters import declarations as decl   # noqa: E402
from oc_app.modules.operations.adapters.declarations import (        # noqa: E402
    OperationsDeclarationRepository)

DECLARATIONS = OperationsDeclarationRepository()

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def main():
    print("── ① 不依赖 jsonschema ────────────────────────────────────")
    chk("api 未把 jsonschema 拉进来(投影走 _raw_model,不走 model)",
        "jsonschema" not in sys.modules)
    edges = DECLARATIONS.edges()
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

    print("── ③ 网关路由表是 backed_by 的判据 ───────────────────────")
    routed = DECLARATIONS.gateway_capabilities()
    backed = {e["src"] for e in edges if e["rel"] == "backed_by"}
    names = {"capability://%s" % n for n, _ in routed}
    chk("backed_by 只从网关路由过的 target 来(不凭空造能力)",
        backed <= names, sorted(backed - names))
    chk("同一能力被多个 profile 路由时只算一次(问的是它落在哪,不是有几道门)",
        len(routed) == len({n for n, _ in routed}),
        [n for n, _ in routed])

    unit_names = _unit_names()
    unresolved = [n for n, ep in routed
                  if decl.resolve_backing(ep, unit_names)[1] == "unresolved"]
    external = [n for n, ep in routed
                if decl.resolve_backing(ep, unit_names)[1] == "external"]
    chk("每条路由要么落到对象、要么判定为公网 SaaS、要么被报成缺口",
        len(backed) + len(unresolved) + len(external) == len(routed),
        (len(backed), unresolved, external, len(routed)))
    chk("公网 SaaS **不**被报成缺口(它正确地没有 infra 对象)",
        all("落不到任何 infra 对象" not in line
            or not any(name in line for name in external)
            for line in DECLARATIONS.findings()), external)
    chk("落不到对象的路由**要**被报成缺口(网关转给没人声明的主机 = 无期望态的服务)",
        all(any(name in line for line in DECLARATIONS.findings()) for name in unresolved),
        unresolved)
    chk("`.cloud` 公网 SaaS 与其他公网域名一样不要求自有 infra 对象",
        decl.resolve_backing("https://service.example.cloud/mcp", unit_names)[1]
        == "external")

    print("── ④ 自环不是关系 ────────────────────────────────────────")
    chk("checked_via 没有自环",
        all(e["src"] != e["dst"] for e in edges if e["rel"] == "checked_via"),
        [e for e in edges if e["rel"] == "checked_via" and e["src"] == e["dst"]])

    print("── ⑤ 派生 ≠ 声明 ─────────────────────────────────────────")
    chk("每条边都带 via(出处)", all(e.get("via") for e in edges))
    chk("推断出来的边自称是推断(deployed_units.layer 那条)",
        any("推断" in e["via"] for e in edges if e["rel"] == "runs_on"))
    chk("runs_on 明确标注它来自 deployed_units.layer 推断",
        all("推断" in e["via"] for e in edges if e["rel"] == "runs_on"))

    print("── ⑥ declared_in 拆多路径 ────────────────────────────────")
    chk("` + ` 分隔的多路径被拆开",
        decl.declared_paths("a.py + b.json") == ["a.py", "b.json"],
        decl.declared_paths("a.py + b.json"))
    chk("空值给空列表", decl.declared_paths(None) == [])
    chk("typed authority URI 不伪装成 repo file",
        decl.declared_target("storage://provider.hermes.home/cron/jobs.json")
        == "storage://provider.hermes.home/cron/jobs.json")
    chk("缺席的 gitignored 目录仍识别为 gitignored",
        decl.is_gitignored("substrate/inference/router/auths/oc-probe-missing"))

    print("── ⑦ bridge 端口解析 ─────────────────────────────────────")
    unit_names = _unit_names()
    chk("Dify 2280 落到 l3-bridge",
        decl.resolve_backing("http://172.18.0.1:2280/mcp", unit_names)[0]
        == "deployed-unit://core/l3-bridge")
    chk("Top3 8100 落到 l3-bridge-top3",
        decl.resolve_backing("http://172.18.0.1:8100/mcp", unit_names)[0]
        == "deployed-unit://core/l3-bridge-top3")
    chk("gateway 的 Docker host 8931 落到 Windows browser bridge",
        decl.resolve_backing("http://host.docker.internal:8931/mcp", unit_names)[0]
        == "deployed-unit://core/bridge-socat-browser")
    chk("gateway 的 Docker host 8951 落到 Windows UI bridge",
        decl.resolve_backing("http://host.docker.internal:8951/mcp", unit_names)[0]
        == "deployed-unit://core/bridge-socat-win")
    chk("gateway 的 Docker host 8971 落到 Windows CU bridge",
        decl.resolve_backing("http://host.docker.internal:8971/mcp", unit_names)[0]
        == "deployed-unit://core/bridge-socat-cu")

    print("── ⑧ findings 只读且可解释 ───────────────────────────────")
    findings = DECLARATIONS.findings()
    chk("graph_findings() 跑得出来(不需要 jsonschema)", isinstance(findings, list))
    for line in findings:
        print("      · %s" % line)

    print("\ninfra edges selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


def _unit_names():
    return {c["name"] for c in DECLARATIONS.raw()["deployed_units"]}


def _fixture_kinds():
    """Run `edges()` over a synthetic declaration, answering whether the derivation
    recognizes all six edge kinds.

    Separate from live data because an edge kind dropping to zero there is normal
    declaration evolution, not a broken derivation. Merged into one assertion, a
    real break would be indistinguishable.
    """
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
        dump("deployed_units", {"schema_version": 1, "deployed_units": [
            # where backed_by lands: the hostname must match the gateway route's host
            {"name": "c-svc", "layer": "compose", "declared_in": "docker-compose.yml",
             "surfaces": ["x://y"], "depends_on_refs": ["deployed-unit://core/c-data"],
             "doctor": {"check": "container:oc-c-svc"}},
            {"name": "c-data", "layer": "data-store",
             "doctor": {"check": "backup-age:c-data:1"}},
            # checked_via: borrow another object's backup check (self-loops are filtered out)
            {"name": "c-borrow", "layer": "data-store",
             "doctor": {"check": "backup-age:c-data:24"}},
        ]})
        gateway = os.path.join(root, "gateway.yaml")
        with open(gateway, "w", encoding="utf-8") as fh:
            yaml.safe_dump({"binds": [{"listeners": [{"routes": [
                {"backends": [{"mcp": {"targets": [
                    {"name": "cap1", "mcp": {"host": "http://c-svc:1234/mcp"}}]}}]}]}]}]}, fh)
        return {e["rel"] for e in OperationsDeclarationRepository(core=root, gateway_config=gateway).edges()}
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
