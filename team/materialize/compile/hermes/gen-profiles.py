#!/usr/bin/env python3
"""gen-profiles.py — 从 roster v2 物化 NATIVE Hermes profile 分发样板(ADR 0034 元模型 v2)。

v2 起:roster 是中立顶点,资源经 selector 绑定+编译期压平(roster_resolver.resolve_resources);
role 能力面是 A2A-native descriptor,这里渲染成两份投影:
  · profile.yaml.description  = render_hermes_description(descriptor)  ← Hermes Role 发现/启动面
  · .gen/agent-cards/<role>.json = render_agent_card(...)             ← A2A 对外名片(导出=恒等)

每个角色产出 .gen/profiles/<role>/:
  · SOUL.md             ← roles/<role>.md
  · profile.yaml        ← name + description(渲染串)+ external_bridge marker
  · config.overrides.yaml ← model + toolsets(resolved)+ agent.disabled_toolsets + mcp_servers(resolved→capability catalog 端点)
  · distribution.yaml   ← native manifest
  · resources.json      ← 压平后的 {skills,mcp,plugins,toolsets}(install-team / cc-adapter 消费,不再 re-parse roster)
另:.gen/roles.tsv(name|hand,install-team 角色清单)· .gen/agent-cards/<role>.json

`hand: hermes` 是 resident-capable profile；其他 Hand 的 profile 是跨 Hand 投影描述。可重跑(从头重建 .gen/)。
用法:python3 gen-profiles.py [<roster.yaml>]   # 默认 team/roster.yaml
"""
import json
import os
import shutil
import sys

import yaml

TEAM = os.path.dirname(os.path.abspath(__file__))      # 向上找 team/(深度无关:render/hermes/ 下)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres
import manifest as mf   # ADR 0036:统一 Manifest IR(profile 线生产者)

GEN_ROOT = os.environ.get("OC_TEAM_GEN_DIR") or os.path.join(TEAM, ".gen")
GEN = os.path.join(GEN_ROOT, "profiles")
CARDS = os.path.join(GEN_ROOT, "agent-cards")

DIST_TMPL = {
    "version": "0.1.0",
    "hermes_requires": ">=0.13.0",
    "author": "one-creator",
    "license": "MIT",
    "distribution_owned": ["SOUL.md", "skills/"],
}


# ADR 0060:gateway 可聚合的 http leaf MCP,手侧 URL 改写成 per-profile 网关路由
# (手经 agentgateway 收窄+聚合视图消费,不再直连 upstream;凭证集中网关、进 ADR 0059
# 用量账本)。名单/host/port 单一真相源 = roster_resolver(CC 侧 install-team 5d 同源消费)。
def _mcp_cfg(t, name=None, role=None, n_http=1, allow=None):
    """capability catalog 端点 → Hermes profile config.yaml 的 mcp_servers 条目。
    Hermes 按 transport 分:stdio = command + args(端点是命令串,空格切分);
    http/streamable = url;sse = url + transport: sse(见 vendor mcp_tool.py / native-mcp.md)。
    旧实现无脑写 url,stdio 会当 URL 解析失败 → 这里按 transport 正确投影。"""
    ep = (t.get("endpoint") or "").strip()
    if t.get("transport") == "stdio":
        parts = ep.split()
        cfg = {"command": parts[0], "args": parts[1:]} if len(parts) > 1 else {"command": ep}
        if allow is not None:
            cfg["tools"] = {"include": sorted(allow)}
        return cfg
    # ADR 0060 灰度:改道的 http leaf → 手连网关路由(单/多 leaf 路径规则见 rres.gateway_route_path),不写 upstream。
    if role and name in rres.GATEWAY_ROUTED and t.get("transport") == "http":
        cfg = {"url": rres.gateway_url(role, name, n_http)}
        if allow is not None:
            cfg["tools"] = {"include": sorted(allow)}
        return cfg
    cfg = {"url": ep}
    if t.get("transport") == "sse":
        cfg["transport"] = "sse"
    if allow is not None:
        cfg["tools"] = {"include": sorted(allow)}
    return cfg


def tier0_shelf(resources, hand):
    """tier-0 共享货架(ADR 0051):labels.tier==0 且 hand∈{'*',该手} 的资源,按 kind 分组排序。
    纯函数(可 selftest)。语义:装手全局作用域、供 profile-less 裸用、★不进任何 per-role profile。"""
    KIND2KEY = {"skill": "skills", "mcp": "mcp", "cc-plugin": "plugins"}
    shelf = {"skills": [], "mcp": [], "plugins": []}
    for x in resources:
        lab = x.get("labels", {}) or {}
        if lab.get("tier") != 0 or lab.get("hand", "*") not in ("*", hand):
            continue
        key = KIND2KEY.get(lab.get("kind"))
        if key:
            shelf[key].append(x.get("name"))
    return {k: sorted(v) for k, v in shelf.items()}


def main(roster_path=None):
    roster = rres.load_roster(roster_path or os.path.join(TEAM, "core", "roster.yaml"))
    defaults = roster.get("defaults", {}) or {}
    tools = rres.tools_view()   # ADR 0036:派生自 capability catalog(取代 tools.yaml 端点表)
    reg = rres.load_resources()
    # Hermes Hand 角色 toolset 收窄:源 = compile/hermes/toolset-policy.yaml(镜像 CC tool-policy;hand-specific
    #   收窄归 adapter,不进中立 roster —— flat-artifact-kinds)。role → 禁用 toolset 列表;未列 = 不禁用。
    _tp = os.path.join(TEAM, "materialize", "compile", "hermes", "toolset-policy.yaml")
    toolset_policy = ((yaml.safe_load(open(_tp, encoding="utf-8")) or {}).get("roles", {})
                      if os.path.isfile(_tp) else {})
    _rp = os.path.join(TEAM, "materialize", "compile", "hermes", "runtime-policy.yaml")
    runtime_policy = ((yaml.safe_load(open(_rp, encoding="utf-8")) or {}).get("roles", {})
                      if os.path.isfile(_rp) else {})

    for d in (GEN, CARDS):
        if os.path.isdir(d):
            shutil.rmtree(d)
    os.makedirs(CARDS, exist_ok=True)

    n = ext = 0
    rows = []  # name|hand —— install-team 角色清单真相源
    for r in roster.get("roles", []):
        role = r.get("name")
        soul_src = os.path.join(TEAM, "core", "roles", f"{role}.md")
        if not role or not os.path.isfile(soul_src):
            continue

        # ADR 0036:经 Manifest IR 物化(gen-profiles = profile 线的 self/Hermes 渲染器)。
        m = mf.manifest_for_profile(r, roster, reg)
        ident = m["identity"]
        labels = rres.effective_labels(r, defaults)    # tier 给 roles.tsv
        hand = m["target"]["hand"]
        is_external = ident["external_bridge"]
        res = {"skill": m["resources"]["skills"], "mcp": mf.manifest_mcp_names(m),
               "cc-plugin": m["resources"]["plugins"], "toolset": m["resources"]["toolsets"]}
        desc = ident["routing_description"]

        d = os.path.join(GEN, role)
        os.makedirs(os.path.join(d, "skills"), exist_ok=True)

        # SOUL.md = persona
        soul = open(soul_src, encoding="utf-8").read().rstrip() + "\n"
        open(os.path.join(d, "SOUL.md"), "w", encoding="utf-8").write(soul)

        # profile.yaml — ★路由面(render_hermes_description 的投影)
        prof = {
            "name": role,
            "description": desc,
            "description_auto": False,
            "external_bridge": bool(is_external),
        }
        with open(os.path.join(d, "profile.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(prof, f, allow_unicode=True, sort_keys=False)

        # config overrides(install-team merge 进 native config.yaml)
        # disabled_toolsets 源 = toolset-policy.yaml(按角色名;未列=不禁用),非 roster 字段(已移出中立 roster)。
        _disabled = list(toolset_policy.get(role) or [])
        # Hermes Provider 可以保留上游原生能力，但 OC Role 不得获得第二份
        # Card/DAG authority。统一在投影器禁用，避免新增 Role 忘记单独配置。
        if hand == "hermes":
            _disabled = sorted(set(_disabled + ["kanban"]))
        # ADR 0060:该 profile bound 的 http leaf 总数(决定网关路径形状:1→/<role>,≥2→/<role>/<leaf>)
        _nhttp = sum(1 for _m in res["mcp"] if _m in tools and tools[_m].get("transport") == "http")
        _allow = rres.resolve_mcp_allow(r, roster)
        # allow=[] 必须 fail closed：Hermes 的 include=[] 语义是“不启用过滤”，不能写成空列表。
        _mcp = {
            name: _mcp_cfg(tools[name], name, role, _nhttp, _allow.get(name))
            for name in res["mcp"]
            if name in tools and _allow.get(name, None) != []
        }
        cfg = {"model": {"default": ident["model"]}}
        # ★mcp_servers 非空才写(同下面 toolsets 的「零工具陷阱」)。install-team 合并这个键用的是
        #   **整体替换**(`cfg['mcp_servers'] = ov['mcp_servers']`),不是 merge —— 写出空映射会把
        #   profile 原生 config.yaml 里的 mcp_servers **整个抹掉**。未绑 mcp 的角色(project-learner /
        #   cto / 各 notebook-* 等)要的就是一个**普通 hermes profile**,外部经 `hermes -p <role> chat`
        #   命令行驱动,不需要也不该由本器去动它的 mcp 面。
        if _mcp:
            cfg["mcp_servers"] = _mcp
        if _disabled:                       # 非空才写(未列角色省略 agent.disabled_toolsets)
            cfg["agent"] = {"disabled_toolsets": _disabled}
        # ★toolsets 非空才写(规则#3 全开)；空列表 = 规则#1「只给列的」= 零工具陷阱 → 省略 key。
        # kind 收敛后 res["toolset"] 恒空(toolset 已非资源 kind),此处天然不写。
        if res.get("toolset"):
            cfg["toolsets"] = res["toolset"]
        _role_runtime = runtime_policy.get(role) or {}
        _mcp_headers = _role_runtime.get("mcp_headers") or {}
        for _server, _headers in _mcp_headers.items():
            if _server not in _mcp:
                raise ValueError("Hermes runtime mcp_headers 引用了未绑定 MCP:%s/%s" % (
                    role, _server))
            if not isinstance(_headers, dict) or not _headers:
                raise ValueError("Hermes runtime mcp_headers 必须是非空映射:%s/%s" % (
                    role, _server))
            _mcp[_server]["headers"] = {
                str(key): str(value) for key, value in _headers.items()
            }
        _plugins = sorted(set(_role_runtime.get("plugins") or []))
        if _plugins:
            cfg["plugins"] = {"enabled": _plugins}
        _api_toolsets = list(_role_runtime.get("api_server_toolsets") or [])
        if _api_toolsets:
            cfg["platform_toolsets"] = {"api_server": _api_toolsets}
        with open(os.path.join(d, "config.overrides.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)

        # Profile-local trusted plugins are declared by the Hermes adapter policy, not as
        # portable Team resources. Copy their source into the distribution so install-team
        # can install them only for this profile.
        if _plugins:
            plugin_root = os.path.join(TEAM, "materialize", "compile", "hermes", "plugins")
            out_plugins = os.path.join(d, "plugins")
            os.makedirs(out_plugins, exist_ok=True)
            for plugin in _plugins:
                src = os.path.join(plugin_root, plugin)
                if not os.path.isdir(src):
                    raise ValueError("Hermes runtime plugin 不存在:%s" % plugin)
                shutil.copytree(
                    src,
                    os.path.join(out_plugins, plugin),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                )

        # distribution.yaml
        dist = dict(name=role, description=desc, **DIST_TMPL)
        with open(os.path.join(d, "distribution.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(dist, f, allow_unicode=True, sort_keys=False)

        # resources.json — 压平资源(install-team/cc-adapter 消费,不再 re-parse roster)
        with open(os.path.join(d, "resources.json"), "w", encoding="utf-8") as f:
            json.dump({"skills": res["skill"], "plugins": res["cc-plugin"], "mcp": res["mcp"], "toolsets": res["toolset"]},
                      f, ensure_ascii=False, indent=2)

        # A2A Agent Card(对外名片,导出=恒等;= manifest.identity.agent_card)
        card = ident["agent_card"]
        with open(os.path.join(CARDS, f"{role}.json"), "w", encoding="utf-8") as f:
            json.dump(card, f, ensure_ascii=False, indent=2)

        rows.append(f"{role}|{hand}")
        n += 1
        ext += is_external

    with open(os.path.join(os.path.dirname(GEN), "roles.tsv"), "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + ("\n" if rows else ""))

    # tier-0 共享货架(ADR 0051):per-hand 的全局默认资源,装【手全局作用域】(CC ~/.claude/ 等),
    # 供手【裸用(无 profile)】时有默认 skill/mcp/plugin。★不进任何 per-role profile(那是 tier>0 经 bind);
    # 这里只算"每只手的货架"清单 → install-team/apply 据此装到手全局 dir。命中 = labels.tier==0 且 hand∈{'*',该手}。
    HANDS_GEN = os.path.join(os.path.dirname(GEN), "hands")
    if os.path.isdir(HANDS_GEN):
        shutil.rmtree(HANDS_GEN)
    _labels = yaml.safe_load(open(os.path.join(TEAM, "core", "labels.yaml"), encoding="utf-8")) or {}
    all_hands = [h for h in (((_labels.get("dimensions") or {}).get("hand") or {}).get("values") or []) if h != "*"]
    shelf_summary = []
    for hand in all_hands:
        shelf = tier0_shelf(reg.get("resources", []), hand)
        hd = os.path.join(HANDS_GEN, hand)
        os.makedirs(hd, exist_ok=True)
        out = {"hand": hand, "scope": "hand-global", **shelf}
        with open(os.path.join(hd, "global-resources.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        shelf_summary.append(f"{hand}:{sum(len(shelf[k]) for k in shelf)}")

    print(f"gen-profiles(v2/ADR 0034): 生成 {n} 个 profile distribution(其中 {ext} 个 external_bridge)"
          f" + {n} 张 A2A Agent Card → .gen/profiles/<role>/ + .gen/agent-cards/ + .gen/roles.tsv")
    print(f"tier-0 共享货架(ADR 0051)→ .gen/hands/<hand>/global-resources.json [{' '.join(shelf_summary)}]")


def _selftest():
    R = [
        {"name": "all-skill", "labels": {"kind": "skill", "hand": "*", "tier": 0}},
        {"name": "cc-mcp", "labels": {"kind": "mcp", "hand": "claude-code", "tier": 0}},
        {"name": "bound-skill", "labels": {"kind": "skill", "hand": "*"}},  # tier 未设 → 不进货架(经 bind)
    ]
    assert tier0_shelf(R, "claude-code") == {"skills": ["all-skill"], "mcp": ["cc-mcp"], "plugins": []}
    assert tier0_shelf(R, "codex") == {"skills": ["all-skill"], "mcp": [], "plugins": []}
    assert tier0_shelf(R, "hermes") == {"skills": ["all-skill"], "mcp": [], "plugins": []}
    print("✓ tier0_shelf:hand=* 进所有手 · hand=cc 只进 cc · 非 tier:0 不进货架(ADR 0051)")

    # ── ADR 0060:gateway 路由改写 + 两生成器同源(名单/host/port/路径规则 真相源=roster_resolver)──
    LARK = {"transport": "http", "endpoint": "http://lark-mcp:3000/mcp"}
    # 单 http leaf 的 profile → /<profile>/mcp(兼容既有消费者)
    assert _mcp_cfg(LARK, "lark", "info-interaction-officer", 1) == \
        {"url": rres.gateway_url("info-interaction-officer")}
    assert rres.gateway_url("info-interaction-officer").endswith("/info-interaction-officer/mcp")
    # ≥2 个 http leaf → /<profile>/<leaf>/mcp(per-leaf 单 target;多 target=工具名强制前缀=键漂移,实证 47 工具全带前缀)
    assert _mcp_cfg(LARK, "lark", "frontend", 2) == \
        {"url": f"http://{rres.GATEWAY_HOST}:{rres.GATEWAY_PORT}/frontend/lark/mcp"}
    # 名单外 → 保持直连 upstream(灰度不外溢到没验证过的 http leaf)
    assert "not-yet-verified" not in rres.GATEWAY_ROUTED
    assert _mcp_cfg(LARK, "not-yet-verified", "frontend") == {"url": "http://lark-mcp:3000/mcp"}
    # 名单内但缺 role 上下文 → 安全回退直连,绝不产半截 URL
    assert _mcp_cfg(LARK, "lark", None) == {"url": "http://lark-mcp:3000/mcp"}
    # 两生成器同源:roster_resolver 的网关端口必须 == gen-gateway-config.build_config 默认端口
    _gw = open(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..",
               "external", "gateway", "agentgateway", "gen-gateway-config.py")).read()
    assert f"port={rres.GATEWAY_PORT}" in _gw, "网关端口在两生成器间漂移(ADR 0060 同源不变式)"
    assert "gateway_route_path" in _gw, "gen-gateway-config 未消费 rres 路径规则(ADR 0060 同源不变式)"
    # 名单成员必须真是 http leaf(防手滑把 stdio 名加进名单变哑弹)
    _tv = rres.tools_view()
    for _n in rres.GATEWAY_ROUTED:
        assert _tv.get(_n, {}).get("transport") == "http", f"GATEWAY_ROUTED 含非 http leaf:{_n}"
    print("✓ ADR 0060:单 leaf=/<p> · 多 leaf=/<p>/<leaf>(单 target 零前缀)· 名单外直连 · 端口/路径规则同源 · 名单皆 http")

    # oc-cockpit 的业务写门只有在 shell/file 不可用时才是不可绕过的结构事实。
    _runtime = yaml.safe_load(open(os.path.join(
        TEAM, "materialize", "compile", "hermes", "runtime-policy.yaml"), encoding="utf-8")) or {}
    _cockpit = ((_runtime.get("roles") or {}).get("oc-cockpit") or {})
    assert _cockpit.get("api_server_toolsets") == ["clarify"], \
        "oc-cockpit API Server 只能启用 clarify；MCP server 由平台默认附加"
    assert _cockpit.get("plugins") == ["oc-business-approval"]
    assert ((_cockpit.get("mcp_headers") or {}).get("brain-mcp") or {}) == {
        "X-OC-Principal": "${OC_COCKPIT_PRINCIPAL}",
        "X-OC-Face": "public",
        "X-OC-Hand": "hermes",
    }
    print("✓ oc-cockpit ceiling:clarify + Brain MCP；无 shell/file 旁路；原生业务审批插件已启用")
    print("== gen-profiles selftest PASS ==")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
    else:
        args = [a for a in sys.argv[1:] if not a.startswith("-")]
        main(args[0] if args else None)
