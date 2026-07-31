#!/usr/bin/env python3
"""gen-gateway-config.py — 从 roster 生成 agentgateway per-profile 收窄配置(E3 / ADR 0047)。

问题:gateway 单端点把背后所有 leaf 工具铺平喂每个 client → LLM 退化(l2-platforms §4)。
解(业界 aggregate + per-consumer filter):每个 profile 的 **bound leaf MCP 子集** → 一条 path 路由
`/<profile>/mcp`,只暴露它该看的工具。收窄真相源 = profile 的 resolve_resources(mcp),不在 gateway 另立名单。

不进 gateway 的:① 底座 MCP(resources.yaml `substrate: true`,如远程手桥 a-browser/a-win)②
brain-mcp 控制面(:8930/:8932,另端点)。gateway 只聚合【leaf 服务件 MCP】。

用法:
  gen-gateway-config.py [--roster <path>] [--out <path>]   # 生成;默认打印到 stdout
  gen-gateway-config.py --selftest
"""
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(REPO, "team"))   # ADR 0055:走 materialize 公共门,不深捅内部
from materialize import api  # noqa: E402
rres = api.resolver


def leaf_mcp_endpoints(registry):
    """{mcp_name: http_endpoint} —— 仅【可经 gateway 聚合的 leaf 服务件】:
    kind==mcp · transport==http(stdio MCP 如 notion/team-ops 不能当 host URL,走 client 直连,不进 gateway)·
    非 substrate(底座如远程手桥)· 非控制面 brain-mcp。"""
    out = {}
    for r in registry.get("resources", []):
        if r.get("kind") != "mcp":
            continue
        if r.get("transport") != "http":          # gateway 只聚合 http remote;stdio 走直连
            continue
        if (r.get("labels") or {}).get("substrate"):  # 远程手桥等底座由 client 直连,不展开成 leaf route
            continue
        ep, name = r.get("endpoint"), r.get("name")
        if ep and name and name != "brain-mcp":
            out[name] = ep
    return out


def _glob_pred(glob):
    """工具名 glob → CEL 谓词(精确=`==`,带 `*`=锚定 matches)。"""
    if "*" not in glob:
        return f'mcp.tool.name == "{glob}"'
    import re
    rx = "^" + re.escape(glob).replace(r"\*", ".*") + "$"
    return f'mcp.tool.name.matches("{rx}")'


def _mcp_authz_rules(sub, allow):
    """route 级 mcpAuthorization.rules(spike 实证:route 级 enforce、per-target 不 enforce)。
    每个 target 一条子句,按 server 区分(mcp.tool.target):全放=`target==X`;收窄=`target==X && (谓词 OR)`;
    []空=不出子句(=该 server 全禁)。allowlist 语义:有 rules 就只显示匹配的,故每个要保留的 target 都得有子句。"""
    rules = []
    for m in sub:
        a = allow.get(m)                       # None=全放 / [globs]=收窄 / []=全禁
        if a is None:
            rules.append(f'mcp.tool.target == "{m}"')
        elif a:
            preds = " || ".join(_glob_pred(g) for g in a)
            rules.append(f'mcp.tool.target == "{m}" && ({preds})')
        # a == [] → 全禁:不出子句
    return rules


def build_config(roster, registry, admin_addr="0.0.0.0:15000", port=3000):
    """roster → agentgateway 配置(ADR 0060 命名纪律:路由**永远单 target**)。
    多 target 一条路由 = agentgateway 强制 `<target>_` 工具名前缀(2026-07-03 实证)= 工具键漂移。故:
    单 http leaf 的 profile → `/<profile>`(兼容既有消费者,含外部 /cto);
    ≥2 个 → `/<profile>/<leaf>` per-leaf 路由。路径规则单一真相源 = rres.gateway_route_path
    (gen-profiles / install-team 5d 同源)。allow-list(resolve_mcp_allow)按 leaf 挂到它自己的路由。"""
    leaf = leaf_mcp_endpoints(registry)
    routes = []
    for role in roster.get("roles", []):
        name = role.get("name")
        bound = rres.resolve_resources(role, roster, registry).get("mcp", [])
        sub = [m for m in bound if m in leaf]    # 只取 leaf 服务件(底座/控制面已排除)
        if not sub:
            continue
        allow = rres.resolve_mcp_allow(role, roster)
        for m in sub:                            # 单 target 一条路由(零前缀零漂移)
            route = {
                "matches": [{"path": {"pathPrefix": rres.gateway_route_path(name, m, len(sub))}}],
                "backends": [{"mcp": {"targets": [{"name": m, "mcp": {"host": leaf[m]}}]}}],
            }
            if allow.get(m) is not None:         # 该 leaf 被收窄 → 工具级 authz 挂它自己的路由
                route["policies"] = {"mcpAuthorization": {"rules": _mcp_authz_rules([m], allow)}}
            routes.append(route)
    # 非 profile 的静态路由(static-routes.yaml:tier-0 货架/workflow 消费/外部契约 path,如 /cto)。
    # 教训(2026-07-03):/cto 曾只活在手编 config.yaml 里,重生成即被冲掉断了 workflow 消费者 —— 静态路由必须 as-code。
    sr_path = os.path.join(HERE, "static-routes.yaml")
    if os.path.isfile(sr_path):
        routes += (yaml.safe_load(open(sr_path, encoding="utf-8")) or {}).get("routes", [])
    return {
        "config": {"adminAddr": admin_addr},
        "binds": [{"port": port, "listeners": [{"protocol": "HTTP", "routes": routes}]}],
    }


def _selftest():
    # 用真 roster:有 leaf mcp 的 profile 各出一条收窄路由,且不含底座(a-browser substrate)/brain-mcp
    roster = rres.load_roster(os.path.join(REPO, "team", "core", "roster.yaml"))
    reg = rres.load_resources()
    cfg = build_config(roster, reg)
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n); ok = ok and c
    routes = cfg["binds"][0]["listeners"][0]["routes"]
    chk("生成 ≥1 条路由", len(routes) >= 1)
    # ADR 0060 命名纪律:每条路由永远单 target(多 target=工具名强制前缀=键漂移,实证)
    chk("每条路由单 target(零前缀零漂移)",
        all(len(r["backends"][0]["mcp"]["targets"]) == 1 for r in routes))
    # officer 单 http leaf(lark)→ 兼容路径 /<profile>(notion/oc-workflows=stdio 不进)
    off = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/info-interaction-officer"), None)
    chk("officer 单 leaf → /<profile> 兼容路径,target=lark",
        off is not None and off["backends"][0]["mcp"]["targets"][0]["name"] == "lark")
    # frontend 绑 playwright+context7(2 个 http leaf)→ per-leaf 路由
    fe_pw = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/frontend/playwright"), None)
    fe_c7 = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/frontend/context7"), None)
    chk("frontend ≥2 leaf → per-leaf 路由(/frontend/playwright + /frontend/context7)",
        fe_pw is not None and fe_c7 is not None)
    # 底座(a-browser substrate)+ 控制面 brain-mcp 不进任何路由 target
    all_targets = {t["name"] for r in routes for t in r["backends"][0]["mcp"]["targets"]}
    chk("a-browser(substrate)不进现有路由", "a-browser" not in all_targets)
    chk("控制面 brain-mcp 不进 gateway", "brain-mcp" not in all_targets)
    # 静态路由(非 profile 契约,如 workflow 消费的 /cto)必须存活于生成结果(2026-07-03 教训:曾被重生成冲掉)
    chk("/cto 静态路由在(static-routes.yaml 合并)",
        any(r["matches"][0]["path"]["pathPrefix"] == "/cto" for r in routes))
    # 每条路由有唯一 path
    paths = [r["matches"][0]["path"]["pathPrefix"] for r in routes]
    chk("path 唯一", len(paths) == len(set(paths)))
    # 工具级收窄(ADR 0047):playwright 的 allow 挂在 frontend 自己的 per-leaf 路由;context7 无 allow 不挂;
    # qa 的 playwright 无 allow → 不加(全放,向后兼容)。
    if fe_pw:
        rules = fe_pw.get("policies", {}).get("mcpAuthorization", {}).get("rules", [])
        chk("frontend/playwright(带 allow)→ 工具级 mcpAuthorization",
            bool(rules) and all("mcp.tool.target" in r for r in rules)
            and any("mcp.tool.name" in r for r in rules))
    if fe_c7:
        chk("frontend/context7(无 allow)→ 不加 authz(全放)", "policies" not in fe_c7)
    qa_pw = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/qa/playwright"), None)
    if qa_pw:
        chk("qa/playwright(无 allow)→ 不加 authz(全放·向后兼容)", "policies" not in qa_pw)
    print("\n" + ("== gen-gateway-config selftest PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


def _check(config_path):
    """--check:on-disk config.yaml 必须 == 按当前 roster 重新生成的结果(漂移即红;CI 用)。"""
    want = yaml.safe_dump(build_config(rres.load_roster(os.path.join(REPO, "team", "core", "roster.yaml")),
                                       rres.load_resources()), allow_unicode=True, sort_keys=False)
    have = open(config_path, encoding="utf-8").read() if os.path.isfile(config_path) else ""
    if yaml.safe_load(have) == yaml.safe_load(want):
        print(f"✓ {config_path} 与 roster 同步(ADR 0060 路由面无漂移)")
        return 0
    print(f"✗ {config_path} 与 roster 漂移 —— 重跑 gen-gateway-config.py --out {config_path} 并 restart oc-agentgateway")
    return 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        sys.exit(_selftest())
    if a and a[0] == "--check":
        sys.exit(_check(a[1] if len(a) > 1 else os.path.join(HERE, "config.yaml")))
    roster_path = os.path.join(REPO, "team", "core", "roster.yaml")
    out = None
    i = 0
    while i < len(a):
        if a[i] == "--roster":
            roster_path = a[i + 1]; i += 2
        elif a[i] == "--out":
            out = a[i + 1]; i += 2
        else:
            i += 1
    cfg = build_config(rres.load_roster(roster_path), rres.load_resources())
    text = yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False)
    if out:
        open(out, "w", encoding="utf-8").write(text)
        print(f"# wrote {out}  ({len(cfg['binds'][0]['listeners'][0]['routes'])} per-profile 收窄路由)")
    else:
        sys.stdout.write(text)
