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
sys.path.insert(0, os.path.join(REPO, "team", "materialize", "resolve"))
import roster_resolver as rres  # noqa: E402


def leaf_mcp_endpoints(registry):
    """{mcp_name: http_endpoint} —— 仅【可经 gateway 聚合的 leaf 服务件】:
    kind==mcp · transport==http(stdio MCP 如 notion/team-ops 不能当 host URL,走 client 直连,不进 gateway)·
    非 substrate(底座如远程手桥)· 非控制面 brain-mcp。"""
    out = {}
    for r in registry.get("resources", []):
        if r.get("kind") != "mcp" or r.get("substrate"):
            continue
        if r.get("transport") != "http":          # gateway 只聚合 http remote;stdio 走直连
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
    """roster → agentgateway 配置:每 profile 一条 path 路由(/<profile>/mcp),targets=其 bound leaf 子集。
    若该 profile 任一 bound mcp 带工具 allow-list(resolve_mcp_allow),emit route 级 mcpAuthorization 收窄到工具级。"""
    leaf = leaf_mcp_endpoints(registry)
    routes = []
    for role in roster.get("roles", []):
        name = role.get("name")
        bound = rres.resolve_resources(role, roster, registry).get("mcp", [])
        sub = [m for m in bound if m in leaf]    # 只取 leaf 服务件(底座/控制面已排除)
        if not sub:
            continue
        route = {
            "matches": [{"path": {"pathPrefix": f"/{name}"}}],
            "backends": [{"mcp": {"targets": [
                {"name": m, "mcp": {"host": leaf[m]}} for m in sub
            ]}}],
        }
        allow = rres.resolve_mcp_allow(role, roster)
        if any(allow.get(m) is not None for m in sub):   # 有 target 被收窄 → 加工具级 authz
            route["policies"] = {"mcpAuthorization": {"rules": _mcp_authz_rules(sub, allow)}}
        routes.append(route)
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
    chk("生成 ≥1 条 per-profile 路由", len(routes) >= 1)
    # info-interaction-officer 绑了 lark/notion/oc-workflows(oc-inbound 已随 ADR 0044 退役)→ 应有它的收窄路由
    off = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/info-interaction-officer"), None)
    chk("officer 有收窄路由", off is not None)
    if off:
        tnames = sorted(t["name"] for t in off["backends"][0]["mcp"]["targets"])
        chk("officer 路由只含它 bound 的 http leaf(lark/oc-workflows;notion=stdio 不进)",
            set(tnames) <= {"lark", "oc-workflows"} and "lark" in tnames and "notion" not in tnames)
    # 底座(a-browser substrate)+ 控制面 brain-mcp 不进任何路由 target
    all_targets = {t["name"] for r in routes for t in r["backends"][0]["mcp"]["targets"]}
    chk("底座 a-browser(substrate)不进 gateway", "a-browser" not in all_targets)
    chk("控制面 brain-mcp 不进 gateway", "brain-mcp" not in all_targets)
    # 每条路由有唯一 path
    paths = [r["matches"][0]["path"]["pathPrefix"] for r in routes]
    chk("path 唯一(每 profile 一个收窄视图)", len(paths) == len(set(paths)))
    # 工具级收窄(ADR 0047):frontend 绑 playwright 带 allow → route 级 mcpAuthorization(spike 实证 route 级 enforce);
    # qa 绑 playwright 无 allow → 不加(全放,向后兼容)。规则按 server 区分(mcp.tool.target)+ 工具名(mcp.tool.name)。
    fe = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/frontend"), None)
    qa = next((r for r in routes if r["matches"][0]["path"]["pathPrefix"] == "/qa"), None)
    if fe:
        rules = fe.get("policies", {}).get("mcpAuthorization", {}).get("rules", [])
        chk("frontend(playwright 带 allow)→ route 级 mcpAuthorization 工具级收窄",
            bool(rules) and all("mcp.tool.target" in r for r in rules)
            and any("mcp.tool.name" in r for r in rules))
    if qa:
        chk("qa(playwright 无 allow)→ 不加 mcpAuthorization(全放·向后兼容)", "policies" not in qa)
    print("\n" + ("== gen-gateway-config selftest PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        sys.exit(_selftest())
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
