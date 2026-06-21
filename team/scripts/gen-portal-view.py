#!/usr/bin/env python3
"""gen-portal-view.py — 生成 webui Team 资源门户用的 portal.json(design/team-portal-ui.md)。

门户是 resource-centric:中心=资源,角色=消费者。前端**零绑定逻辑**——所有 selector/继承
解析在 gen 期(Python 才有 roster_v2 绑定引擎)跑完,产出扁平 portal.json 给前端只渲染。
同 gen-roster-view.py 原则(避免声明↔现实漂移):webui 永不在 JS 复刻 v2 绑定。

P1 范围(资源库存):resources[](含反向依赖 consumers + health 徽章)· roles[] · marketplaces · stats。
P2/P3 再加 matrix(资源×角色三态)· pipeline(真相源→手血缘)· planes。

跟 brain-mcp/team_tools 与 gen-roster-view 同源:都经 roster_v2,座舱/webui/门户看同一份解析。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import roster_v2 as rv2  # noqa: E402


def build():
    roster = rv2.load_roster(os.path.join(TEAM, "roster.yaml"))
    reg = rv2.load_resources()
    resources = reg.get("resources", []) or []
    marketplaces = reg.get("marketplaces", {}) or {}
    roles = [r for r in roster.get("roles", []) or [] if isinstance(r, dict) and r.get("name")]

    # ── 角色视图 + 每角色解析出的资源(经 selector/继承引擎)──
    # 三态来源:direct=角色自己的 bind(name 级);inherited=组级 bindings 就近覆盖得到。
    role_views, consumers, c_direct, c_inherit = [], {}, {}, {}
    for r in roles:
        rv = rv2.role_view(r, roster)
        res = rv2.resolve_resources(r, roster, reg)
        direct = set()                                   # (kind,name) 来自角色 bind
        for item in (r.get("bind") or []):
            for kind, nm in rv2._as_refs(item, reg):
                direct.add((kind, nm))
        role_views.append({
            "name": rv["name"], "division": rv.get("division"), "tier": rv.get("tier"),
            "autonomy": rv.get("autonomy"), "hand": rv.get("hand"),
            "is_orchestrator": rv.get("is_orchestrator", False),
            "does": rv.get("description", ""),
            "resources": {k: res.get(k, []) for k in rv2.RESOURCE_KINDS},
        })
        for kind, names in res.items():
            for n in names:
                consumers.setdefault((kind, n), []).append(rv["name"])
                (c_direct if (kind, n) in direct else c_inherit).setdefault((kind, n), []).append(rv["name"])

    # ── 资源视图 + 反向依赖(consumers)+ health 徽章 ──
    res_views = []
    for x in resources:
        name, kind = x.get("name"), x.get("kind")
        cons = sorted(consumers.get((kind, name), []))
        does = (x.get("does") or "").strip()
        health = []
        # 孤儿:可绑定类(skill/plugin)无任何角色消费(cli=ambient/toolset 不算孤儿)
        if kind in ("skill", "plugin") and not cons:
            health.append("orphan")
        if not does:
            health.append("no_desc")
        res_views.append({
            "name": name, "kind": kind, "labels": x.get("labels") or {}, "does": does,
            "marketplace": x.get("marketplace"), "url": x.get("url"), "license": x.get("license"),
            "category": x.get("category"), "endpoint": x.get("endpoint"), "note": x.get("note"),
            "consumers": cons, "consumer_count": len(cons), "health": health,
            "consumers_direct": sorted(c_direct.get((kind, name), [])),       # L2 三态:role.bind
            "consumers_inherited": sorted(c_inherit.get((kind, name), [])),   # L2 三态:组级 binding 继承
        })

    # 描述完全相同(潜在重复)→ 标 dup
    by_desc = {}
    for rv in res_views:
        if rv["does"]:
            by_desc.setdefault(rv["does"], []).append(rv["name"])
    dup = {n for v in by_desc.values() if len(v) > 1 for n in v}
    for rv in res_views:
        if rv["name"] in dup:
            rv["health"].append("dup_desc")

    from collections import Counter
    kinds = Counter(rv["kind"] for rv in res_views)
    stats = {
        "resources": len(res_views), "roles": len(role_views),
        "by_kind": dict(kinds), "marketplaces": len(marketplaces),
        "orphans": sum(1 for rv in res_views if "orphan" in rv["health"]),
        "no_desc": sum(1 for rv in res_views if "no_desc" in rv["health"]),
    }
    return {
        "schema": "portal/v1", "team": roster.get("team", "team"),
        "stats": stats, "resources": res_views, "roles": role_views,
        "marketplaces": marketplaces,
    }


def main():
    out = build()
    gen = os.path.join(TEAM, ".gen")
    os.makedirs(gen, exist_ok=True)
    path = os.path.join(gen, "portal.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    s = out["stats"]
    print(f"✓ wrote {os.path.relpath(path, TEAM)} — {s['resources']} resources "
          f"({s['by_kind']}) · {s['roles']} roles · {s['orphans']} orphans · {s['no_desc']} no-desc")


if __name__ == "__main__":
    main()
