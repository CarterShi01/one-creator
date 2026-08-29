#!/usr/bin/env python3
"""Generate agentgateway's per-profile narrowed config from the roster.

A single gateway endpoint flattens every leaf tool behind it into one list for
every client, which degrades model routing. The fix is aggregate plus
per-consumer filter: each profile's bound leaf MCP subset gets its own path
route `/<profile>/mcp` exposing only the tools it should see. The narrowing
truth source is the profile's resolve_resources(mcp) — the gateway never keeps a
second list.

Excluded from the gateway: substrate MCPs (marked `substrate: true`, such as the
remote hand bridges) and the OC App control plane, which has its own
endpoints. The gateway aggregates leaf service MCPs only.

Usage:
  generate_gateway_config.py [--out <path>]   # prints to stdout
  generate_gateway_config.py --selftest
"""
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
GATEWAY = os.path.join(REPO, "substrate", "tool_access", "gateway")
sys.path.insert(0, REPO)
from oc_app.capabilities.team.declarations import profile_descriptors  # noqa: E402
from oc_app.capabilities.team.tools import ROUTES, allow_lists  # noqa: E402


def team_profile_views():
    """Plain gateway input projected from Team's typed public declarations."""
    return [profile.to_dict() for profile in profile_descriptors()]


def leaf_mcp_endpoints(_registry=None):
    """{connector: endpoint} for the leaves this gateway fronts.

    The set is whatever Team wrote a Tool for. A connector with no wrapper is
    not reachable through the gateway by definition, so there is nothing to
    route; a connector that has to run beside the working tree never gets one.
    """
    return dict(ROUTES)


def _glob_pred(glob):
    """Tool-name glob to a CEL predicate: exact uses `==`, `*` uses anchored matches."""
    if "*" not in glob:
        return f'mcp.tool.name == "{glob}"'
    import re
    rx = "^" + re.escape(glob).replace(r"\*", ".*") + "$"
    return f'mcp.tool.name.matches("{rx}")'


def _mcp_authz_rules(sub, allow):
    """Build route-level mcpAuthorization.rules. Enforcement happens per route, not
    per target, so each target needs its own clause keyed on mcp.tool.target:
    allow-all is `target == X`, narrowed is `target == X && (predicates)`, and an
    empty list emits nothing, denying that server. Rules are an allowlist, so any
    target meant to survive must have a clause."""
    rules = []
    for m in sub:
        a = allow.get(m)                       # None = allow all / [globs] = narrow / [] = deny all
        if a is None:
            rules.append(f'mcp.tool.target == "{m}"')
        elif a:
            preds = " || ".join(_glob_pred(g) for g in a)
            rules.append(f'mcp.tool.target == "{m}" && ({preds})')
        # a == [] means deny all: emit no clause
    return rules


def gateway_route_path(profile, leaf=None, n_http=1):
    """One target per route, always. Several targets on one route make the
    gateway prefix every tool name with `<target>_`, which drifts the tool keys
    and breaks every allow-list and telemetry key downstream. So a profile with
    one leaf gets `/<profile>` and two or more get `/<profile>/<leaf>`."""
    return f"/{profile}" if n_http <= 1 else f"/{profile}/{leaf}"


def build_config(roster, registry=None, admin_addr="0.0.0.0:15000", port=3000):
    """Compile the roster into an agentgateway config.

    A route always has exactly one target: multiple targets make agentgateway
    force a `<target>_` tool-name prefix, which drifts the tool keys. So a
    profile with one http leaf gets `/<profile>`, keeping existing consumers
    working, and two or more get per-leaf `/<profile>/<leaf>` routes. The path
    rule has a single source of truth in gateway_route_path, shared with
    Agent Profile and Distribution. Each leaf's allow-list rides its own route."""
    leaf = leaf_mcp_endpoints()
    ALLOW = allow_lists()
    routes = []
    for role in roster:
        name = role["name"]
        bound = role.get("mcp", [])
        sub = [m for m in bound if m in leaf]    # Leaf services only; substrate and control plane are already excluded
        if not sub:
            continue
        allow = ALLOW.get(name, {})
        for m in sub:                            # One target per route: no prefix, no key drift
            route = {
                "matches": [{"path": {"pathPrefix": gateway_route_path(name, m, len(sub))}}],
                "backends": [{"mcp": {"targets": [{"name": m, "mcp": {"host": leaf[m]}}]}}],
            }
            if allow.get(m) is not None:         # A narrowed leaf carries tool-level authz on its own route
                route["policies"] = {"mcpAuthorization": {"rules": _mcp_authz_rules([m], allow)}}
            routes.append(route)
    # Static, non-profile routes from static-routes.yaml: shelf, workflow
    # consumers, and external contract paths. These must live as code: a route
# that exists only in a hand-edited config.yaml is erased on regeneration.
    sr_path = os.path.join(GATEWAY, "static-routes.yaml")
    if os.path.isfile(sr_path):
        routes += (yaml.safe_load(open(sr_path, encoding="utf-8")) or {}).get("routes", [])
    return {
        "config": {"adminAddr": admin_addr},
        "binds": [{"port": port, "listeners": [{"protocol": "HTTP", "routes": routes}]}],
    }


def _selftest():
    # With the real roster: every profile holding a leaf mcp gets one narrowed
    # route, and neither substrate nor OC App appears
    cfg = build_config(team_profile_views())
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n); ok = ok and c
    routes = cfg["binds"][0]["listeners"][0]["routes"]
    chk("生成 ≥1 条路由", len(routes) >= 1)
    # Naming discipline: one target per route. Multiple targets force a tool-name
    # prefix, which drifts the tool keys.
    chk("每条路由单 target(零前缀零漂移)",
        all(len(r["backends"][0]["mcp"]["targets"]) == 1 for r in routes))
    # A connector reaches the gateway when Team wrote wrappers for it, and not
    # otherwise. Ten connectors the roster binds have no wrappers yet, so they
    # have no routes; `lark` is one of them, and info-interaction-officer
    # therefore has no route until somebody writes those operations down.
    routed = {r["matches"][0]["path"]["pathPrefix"].split("/")[1] for r in routes}
    chk("单 leaf → /<profile> 兼容路径",
        all(p.count("/") == 1 for p in
            (r["matches"][0]["path"]["pathPrefix"] for r in routes)
            if p.split("/")[1] not in {"frontend", "qa", "dev", "code-reviewer", "devops"}))
    # Two http leaves get per-leaf routes
    fe_pw = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/frontend/playwright"), None)
    fe_c7 = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/frontend/context7"), None)
    chk("frontend ≥2 leaf → per-leaf 路由(/frontend/playwright + /frontend/context7)",
        fe_pw is not None and fe_c7 is not None)
    # Substrate and the OC App control plane are never route targets
    all_targets = {t["name"] for r in routes for t in r["backends"][0]["mcp"]["targets"]}
    chk("a-browser(substrate)不进现有路由", "a-browser" not in all_targets)
    chk("控制面 oc-app 不进 gateway", "oc-app" not in all_targets)
    # Static contract routes must survive regeneration
    chk("/cto 静态路由在(static-routes.yaml 合并)",
        any(r["matches"][0]["path"]["pathPrefix"] == "/cto" for r in routes))
    # Every route has a unique path
    paths = [r["matches"][0]["path"]["pathPrefix"] for r in routes]
    chk("path 唯一", len(paths) == len(set(paths)))
    # Tool-level narrowing rides the leaf's own route; a leaf with no allow list
    # gets no rules, which stays permissive and backward compatible.
    if fe_pw:
        rules = fe_pw.get("policies", {}).get("mcpAuthorization", {}).get("rules", [])
        chk("frontend/playwright(带 allow)→ 工具级 mcpAuthorization",
            bool(rules) and all("mcp.tool.target" in r for r in rules)
            and any("mcp.tool.name" in r for r in rules))
    # Every route carries authz now, and the invariant is stronger than it was:
    # a profile reaches exactly the operations Team wrote a wrapper for, so
    # "bound with no allow-list" is a state that can no longer exist. The two
    # assertions this replaces asserted the opposite, which was true while an
    # allow-list was optional metadata beside a binding.
    if fe_c7:
        chk("frontend/context7 → 工具级 authz(写了几个包装就是几个)",
            "policies" in fe_c7)
    qa_pw = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/qa/playwright"), None)
    if qa_pw:
        chk("qa/playwright → 工具级 authz(不再有「全放」这个状态)", "policies" in qa_pw)
    everywhere = all("policies" in r for r in routes
                     if r["matches"][0]["path"]["pathPrefix"] not in ("/cto",))
    chk("每条 profile 路由都带 authz", everywhere)
    print("\n" + ("== gen-gateway-config selftest PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


def _check(config_path):
    """--check asserts the on-disk config.yaml equals what the current roster
    generates. Any drift is an error. Used by CI."""
    want = yaml.safe_dump(build_config(team_profile_views()), allow_unicode=True, sort_keys=False)
    have = open(config_path, encoding="utf-8").read() if os.path.isfile(config_path) else ""
    if yaml.safe_load(have) == yaml.safe_load(want):
        print(f"✓ {config_path} 与 roster 同步(ADR 0060 路由面无漂移)")
        return 0
    print(f"✗ {config_path} 与 roster 漂移 —— 重跑 generate_gateway_config.py --out {config_path} 并 restart oc-agentgateway")
    return 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        sys.exit(_selftest())
    if a and a[0] == "--check":
        sys.exit(_check(a[1] if len(a) > 1 else os.path.join(GATEWAY, "config.yaml")))
    out = a[a.index("--out") + 1] if "--out" in a else None
    cfg = build_config(team_profile_views())
    text = yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False)
    if out:
        open(out, "w", encoding="utf-8").write(text)
        print(f"# wrote {out}  ({len(cfg['binds'][0]['listeners'][0]['routes'])} per-profile 收窄路由)")
    else:
        sys.stdout.write(text)
