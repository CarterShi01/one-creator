#!/usr/bin/env python3
"""gen-profiles.py — 从 roster v2 物化 NATIVE Hermes profile 分发样板(ADR 0034 元模型 v2)。

v2 起:roster 是中立顶点,资源经 selector 绑定+编译期压平(roster_resolver.resolve_resources);
role 能力面是 A2A-native descriptor,这里渲染成两份投影:
  · profile.yaml.description  = render_hermes_description(descriptor)  ← 原生 kanban_decompose 路由面
  · .gen/agent-cards/<role>.json = render_agent_card(...)             ← A2A 对外名片(导出=恒等)

每个角色产出 .gen/profiles/<role>/:
  · SOUL.md             ← roles/<role>.md
  · profile.yaml        ← name + description(渲染串)+ external_bridge marker
  · config.overrides.yaml ← model + toolsets(resolved)+ agent.disabled_toolsets + mcp_servers(resolved→resources.yaml 端点)
  · distribution.yaml   ← native manifest
  · resources.json      ← 压平后的 {skills,mcp,plugins,toolsets}(install-team / cc-adapter 消费,不再 re-parse roster)
另:.gen/roles.tsv(name|hand,install-team 角色清单)· .gen/agent-cards/<role>.json

hand != none → external_bridge(human-driven CC);handoff dispatcher 据此分流。可重跑(从头重建 .gen/)。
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

GEN = os.path.join(TEAM, ".gen", "profiles")
CARDS = os.path.join(TEAM, ".gen", "agent-cards")

DIST_TMPL = {
    "version": "0.1.0",
    "hermes_requires": ">=0.13.0",
    "author": "one-creator",
    "license": "MIT",
    "distribution_owned": ["SOUL.md", "skills/"],
}


# ADR 0060:gateway 可聚合的 http leaf MCP,手侧 URL 改写成 per-profile 网关路由
# `http://<host>:<port>/<profile>/mcp`(手经 agentgateway 收窄+聚合视图消费,不再直连
# upstream;凭证集中网关、进 ADR 0059 用量账本)。**灰度先行**:只有列进 GATEWAY_ROUTED
# 的名字现在改道,验证一个加一个(lark 已端到端验证:直连/经网关 tools 数一致=24)。
# HOST/PORT 与 gen-gateway-config.build_config(port=3000)同源——两生成器一致性 CI 门待加
# (ADR 0060 后续动作),现阶段单点常量 + 本注释锚定。
GATEWAY_ROUTED = {"lark"}
GATEWAY_HOST = "agentgateway"   # docker service 名(hermes-agent 容器内可解析)
GATEWAY_PORT = 3000


def _mcp_cfg(t, name=None, role=None):
    """resources.yaml 端点 → Hermes profile config.yaml 的 mcp_servers 条目。
    Hermes 按 transport 分:stdio = command + args(端点是命令串,空格切分);
    http/streamable = url;sse = url + transport: sse(见 vendor mcp_tool.py / native-mcp.md)。
    旧实现无脑写 url,stdio 会当 URL 解析失败 → 这里按 transport 正确投影。"""
    ep = (t.get("endpoint") or "").strip()
    if t.get("transport") == "stdio":
        parts = ep.split()
        return {"command": parts[0], "args": parts[1:]} if len(parts) > 1 else {"command": ep}
    # ADR 0060 灰度:改道的 http leaf → 手连 per-profile 网关路由,不写 upstream。
    if role and name in GATEWAY_ROUTED and t.get("transport") == "http":
        return {"url": f"http://{GATEWAY_HOST}:{GATEWAY_PORT}/{role}/mcp"}
    cfg = {"url": ep}
    if t.get("transport") == "sse":
        cfg["transport"] = "sse"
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
    tools = rres.tools_view()   # ADR 0036:派生自 resources.yaml(取代 tools.yaml 端点表)
    reg = rres.load_resources()
    # Hermes 纯脑角色 toolset 收窄:源 = render/hermes/toolset-policy.yaml(镜像 CC tool-policy;hand-specific
    #   收窄归 adapter,不进中立 roster —— flat-artifact-kinds)。role → 禁用 toolset 列表;未列 = 不禁用。
    _tp = os.path.join(TEAM, "materialize", "compile", "hermes", "toolset-policy.yaml")
    toolset_policy = ((yaml.safe_load(open(_tp, encoding="utf-8")) or {}).get("roles", {})
                      if os.path.isfile(_tp) else {})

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
        _disabled = toolset_policy.get(role) or []
        cfg = {
            "model": {"default": ident["model"]},
            "mcp_servers": {
                name: _mcp_cfg(tools[name], name, role) for name in res["mcp"] if name in tools
            },
        }
        if _disabled:                       # 非空才写(未列角色省略 agent.disabled_toolsets)
            cfg["agent"] = {"disabled_toolsets": _disabled}
        # ★toolsets 非空才写(规则#3 全开)；空列表 = 规则#1「只给列的」= 零工具陷阱 → 省略 key。
        # kind 收敛后 res["toolset"] 恒空(toolset 已非资源 kind),此处天然不写。
        if res.get("toolset"):
            cfg["toolsets"] = res["toolset"]
        # 路由 scope(可选):编排者角色声明 `routes: <selector>`(组织树某子树)→ 物化成
        # kanban.routing_scope 名单,喂给 hermes-patch 0002(native decompose 只在该子树里路由)。
        # 自动去掉自己防自环;未声明 routes = 不写 = native 全表(向后兼容)。组织树语义只在这翻译,
        # Hermes 只收到一个名字数组。
        if m["enforcement"]["routing_scope"]:
            cfg["kanban"] = {"routing_scope": m["enforcement"]["routing_scope"]}
        with open(os.path.join(d, "config.overrides.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)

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

    # ── ADR 0060:gateway 路由改写 + 两生成器同源 ──
    LARK = {"transport": "http", "endpoint": "http://lark-mcp:3000/mcp"}
    # 改道名单内 + http + 有 role → 手连 per-profile 网关路由(不写 upstream)
    assert _mcp_cfg(LARK, "lark", "info-interaction-officer") == \
        {"url": f"http://{GATEWAY_HOST}:{GATEWAY_PORT}/info-interaction-officer/mcp"}
    # 名单外 → 保持直连 upstream(灰度不外溢到别的 http leaf)
    assert _mcp_cfg(LARK, "playwright", "frontend") == {"url": "http://lark-mcp:3000/mcp"}
    # 名单内但缺 role 上下文 → 安全回退直连,绝不产半截 URL
    assert _mcp_cfg(LARK, "lark", None) == {"url": "http://lark-mcp:3000/mcp"}
    # 两生成器同源:gen-profiles 写的网关端口必须 == gen-gateway-config.build_config 默认端口
    _gw = open(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..",
               "external", "gateway", "agentgateway", "gen-gateway-config.py")).read()
    assert f"port={GATEWAY_PORT}" in _gw, "网关端口在两生成器间漂移(ADR 0060 同源不变式)"
    print("✓ ADR 0060:名单内 http leaf→网关路由 · 名单外/无 role 保持直连 · 两生成器端口同源")
    print("== gen-profiles selftest PASS ==")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
    else:
        args = [a for a in sys.argv[1:] if not a.startswith("-")]
        main(args[0] if args else None)
