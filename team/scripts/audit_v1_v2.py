#!/usr/bin/env python3
"""audit_v1_v2.py — v1 roster.yaml ↔ v2 roster.v2.yaml 资源等价审计(契约 #3:翻译不丢/不加资源)。

对每个角色,分别按 v1 规则和 v2 selector 解析出 {skill, mcp, plugin, toolset} 集合,逐 kind diff。
v1 plugins 规则:hand!=none 时 = role.plugins ∪ defaults.plugins ∪ division_plugins[division];hand==none 时 = ∅。
"""
import os
import sys

import yaml

import roster_v2 as v2

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)


def v1_resources(role, defaults, div_plugins):
    hand = role.get("hand", defaults.get("hand"))
    division = role.get("division")
    skills = set(role.get("skills") or [])
    mcp = set(role.get("mcp") or [])
    toolset = set(role.get("toolsets") or [])
    plugin = set()
    if hand not in (None, "none"):
        plugin |= set(role.get("plugins") or [])
        plugin |= set(defaults.get("plugins") or [])
        plugin |= set(div_plugins.get(division, []) or [])
    return {"skill": skills, "mcp": mcp, "plugin": plugin, "toolset": toolset}


def main():
    v1 = yaml.safe_load(open(os.path.join(TEAM, "roster.yaml"), encoding="utf-8"))
    v1_def = v1.get("defaults", {}) or {}
    div_plugins = v1_def.get("division_plugins", {}) or {}
    v1_roles = {r["name"]: r for r in v1.get("roles", [])}

    v2roster = yaml.safe_load(open(os.path.join(TEAM, "roster.v2.yaml"), encoding="utf-8"))
    v2_roles = {r["name"]: r for r in v2roster.get("roles", [])}

    only_v1 = set(v1_roles) - set(v2_roles)
    only_v2 = set(v2_roles) - set(v1_roles)
    errs = []
    if only_v1:
        errs.append(f"v2 缺角色: {sorted(only_v1)}")
    if only_v2:
        errs.append(f"v2 多角色: {sorted(only_v2)}")

    diffs = 0
    for name in sorted(set(v1_roles) & set(v2_roles)):
        a = v1_resources(v1_roles[name], v1_def, div_plugins)
        b = v2.resolve_resources(v2_roles[name], v2roster)
        bset = {k: set(v) for k, v in b.items()}
        for kind in v2.RESOURCE_KINDS:
            if a[kind] != bset[kind]:
                diffs += 1
                missing = a[kind] - bset[kind]   # v1 有 v2 没有 = 丢功能(危险)
                extra = bset[kind] - a[kind]     # v2 有 v1 没有 = 多给
                msg = f"  ✗ {name}.{kind}:"
                if missing:
                    msg += f" 丢={sorted(missing)}"
                if extra:
                    msg += f" 多={sorted(extra)}"
                print(msg)

    # 路由面恒等:summary == v1 description(本次翻译保路由零漂移)
    route_drift = 0
    for name in sorted(set(v1_roles) & set(v2_roles)):
        v1_desc = (v1_roles[name].get("description") or "").strip()
        v2_summary = (v2_roles[name].get("descriptor", {}) or {}).get("summary", "").strip()
        if v1_desc != v2_summary:
            route_drift += 1
            print(f"  ✗ {name}.summary 与 v1 description 不一致(路由漂移)")

    print("=== audit v1 ↔ v2 ===")
    print(f"角色:v1={len(v1_roles)} v2={len(v2_roles)} 交集={len(set(v1_roles)&set(v2_roles))}")
    if errs:
        for e in errs:
            print("  ✗", e)
    print(f"资源 diff={diffs} · 路由漂移={route_drift}")
    if errs or diffs or route_drift:
        print("FAIL")
        return 1
    print("✓ PASS:27 角色资源集 v1≡v2,路由面逐字恒等(契约 #3 + #10 翻译零漂移)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
