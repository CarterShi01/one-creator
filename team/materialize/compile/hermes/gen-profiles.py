#!/usr/bin/env python3
"""Materialize the native profile distribution templates from the roster.

The roster is the neutral vertex; resources bind through selectors and are
flattened at compile time. A role's capability surface is an A2A-native descriptor
rendered into two projections: the profile's `description` (the discovery and
startup surface) and the agent card (the outward-facing card; export is identity).

Per role, into .gen/profiles/<role>/:
  · SOUL.md               ← roles/<role>.md
  · profile.yaml          ← name + description + the external-bridge marker
  · config.overrides.yaml ← model, resolved toolsets, disabled toolsets, and
                            mcp_servers resolved to capability-catalog endpoints
  · distribution.yaml     ← the native manifest
  · resources.json        ← the flattened resources, so consumers never re-parse the
                            roster
Plus .gen/roles.tsv and .gen/agent-cards/<role>.json.

A `hand: hermes` profile is resident-capable; other hands' profiles are
cross-hand projection descriptions. Re-runnable: .gen/ is rebuilt from scratch.

Usage: python3 gen-profiles.py [<roster.yaml>]
"""
import json
import os
import shutil
import sys

import yaml

TEAM = os.path.dirname(os.path.abspath(__file__))      # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres
import manifest as mf   # the unified Manifest IR; this file is the profile line's producer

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


# For an http leaf MCP the gateway can aggregate, the hand-side URL is rewritten to
# a per-profile gateway route: the hand consumes a narrowed, aggregated view instead
# of the upstream directly, credentials stay at the gateway, and usage lands in the
# ledger. The list, host and port have one source in roster_resolver.
def _mcp_cfg(t, name=None, role=None, n_http=1):
    """A capability-catalog endpoint → an mcp_servers entry in the profile config.

    The runtime splits by transport: stdio takes command + args (the endpoint is a
    command string, split on spaces), http/streamable takes a url, and sse takes a
    url plus `transport: sse`. Writing a url unconditionally makes a stdio entry fail
    to parse as a URL, so this projects per transport."""
    ep = (t.get("endpoint") or "").strip()
    if t.get("transport") == "stdio":
        parts = ep.split()
        return {"command": parts[0], "args": parts[1:]} if len(parts) > 1 else {"command": ep}
    # a rerouted http leaf points the hand at the gateway route, never the upstream
    if role and name in rres.GATEWAY_ROUTED and t.get("transport") == "http":
        return {"url": rres.gateway_url(role, name, n_http)}
    cfg = {"url": ep}
    if t.get("transport") == "sse":
        cfg["transport"] = "sse"
    return cfg


def tier0_shelf(resources, hand):
    """The tier-0 shared shelf: resources with tier 0 whose hand label is '*' or this
    hand, grouped by kind. A pure function. Semantics: installed at the hand's global
    scope for profile-less use, and never part of any per-role profile."""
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
    tools = rres.tools_view()   # derived from the capability catalog
    reg = rres.load_resources()
    # Toolset narrowing for this hand's roles comes from the hand's own policy file:
    #   hand-specific narrowing belongs to the adapter and never enters the neutral
    #   roster. role → disabled toolsets; unlisted means nothing disabled.
    _tp = os.path.join(TEAM, "materialize", "compile", "hermes", "toolset-policy.yaml")
    toolset_policy = ((yaml.safe_load(open(_tp, encoding="utf-8")) or {}).get("roles", {})
                      if os.path.isfile(_tp) else {})

    for d in (GEN, CARDS):
        if os.path.isdir(d):
            shutil.rmtree(d)
    os.makedirs(CARDS, exist_ok=True)

    n = ext = 0
    rows = []  # name|hand: the installer's role list truth source
    for r in roster.get("roles", []):
        role = r.get("name")
        soul_src = os.path.join(TEAM, "core", "roles", f"{role}.md")
        if not role or not os.path.isfile(soul_src):
            continue

        # materialized through the Manifest IR; this file is the profile line's self renderer
        m = mf.manifest_for_profile(r, roster, reg)
        ident = m["identity"]
        labels = rres.effective_labels(r, defaults)    # tier goes into roles.tsv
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

        # profile.yaml: the routing surface, a projection of the rendered description
        prof = {
            "name": role,
            "description": desc,
            "description_auto": False,
            "external_bridge": bool(is_external),
        }
        with open(os.path.join(d, "profile.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(prof, f, allow_unicode=True, sort_keys=False)

        # Config overrides, merged into the native config by the installer.
        # disabled_toolsets comes from the hand's policy file by role name (unlisted
        # means nothing disabled) and is not a roster field.
        _disabled = list(toolset_policy.get(role) or [])
        # The provider may keep its upstream native capabilities, but an OC Role must
        # not gain a second Card/DAG authority. Disabled here in the projector so
        # adding a Role cannot forget to configure it.
        if hand == "hermes":
            _disabled = sorted(set(_disabled + ["kanban"]))
        # this profile's bound http leaf count, which decides the gateway path shape
        _nhttp = sum(1 for _m in res["mcp"] if _m in tools and tools[_m].get("transport") == "http")
        _mcp = {name: _mcp_cfg(tools[name], name, role, _nhttp) for name in res["mcp"] if name in tools}
        cfg = {"model": {"default": ident["model"]}}
        # Write mcp_servers only when non-empty. The installer merges this key by
        #   whole replacement, not by merge, so emitting an empty mapping erases the
        #   profile's native mcp_servers entirely. A role that binds no mcp wants an
        #   ordinary profile driven from the command line, and this generator should
        #   not touch its mcp surface at all.
        if _mcp:
            cfg["mcp_servers"] = _mcp
        if _disabled:                       # write only when non-empty
            cfg["agent"] = {"disabled_toolsets": _disabled}
        # Write toolsets only when non-empty. An empty list means "only what is
        # listed", which is a zero-tool trap, so the key is omitted instead.
        if res.get("toolset"):
            cfg["toolsets"] = res["toolset"]
        with open(os.path.join(d, "config.overrides.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)

        # distribution.yaml
        dist = dict(name=role, description=desc, **DIST_TMPL)
        with open(os.path.join(d, "distribution.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(dist, f, allow_unicode=True, sort_keys=False)

        # resources.json: the flattened resources, so consumers never re-parse the roster
        with open(os.path.join(d, "resources.json"), "w", encoding="utf-8") as f:
            json.dump({"skills": res["skill"], "plugins": res["cc-plugin"], "mcp": res["mcp"], "toolsets": res["toolset"]},
                      f, ensure_ascii=False, indent=2)

        # the A2A agent card: the outward-facing card, export is identity
        card = ident["agent_card"]
        with open(os.path.join(CARDS, f"{role}.json"), "w", encoding="utf-8") as f:
            json.dump(card, f, ensure_ascii=False, indent=2)

        rows.append(f"{role}|{hand}")
        n += 1
        ext += is_external

    with open(os.path.join(os.path.dirname(GEN), "roles.tsv"), "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + ("\n" if rows else ""))

    # The tier-0 shared shelf: per-hand global defaults installed at the hand's
    # global scope, so a hand used bare (with no profile) still has default
    # skills/mcp/plugins. Never part of a per-role profile — those come from binds at
    # tier > 0. This only computes each hand's shelf list for the installer.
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
        {"name": "bound-skill", "labels": {"kind": "skill", "hand": "*"}},  # no tier: not on the shelf, it comes through a bind
    ]
    assert tier0_shelf(R, "claude-code") == {"skills": ["all-skill"], "mcp": ["cc-mcp"], "plugins": []}
    assert tier0_shelf(R, "codex") == {"skills": ["all-skill"], "mcp": [], "plugins": []}
    assert tier0_shelf(R, "hermes") == {"skills": ["all-skill"], "mcp": [], "plugins": []}
    print("✓ tier0_shelf:hand=* 进所有手 · hand=cc 只进 cc · 非 tier:0 不进货架(ADR 0051)")

    # ── Gateway route rewriting, with both generators sharing one source ──
    LARK = {"transport": "http", "endpoint": "http://lark-mcp:3000/mcp"}
    # one http leaf → /<profile>/mcp, keeping existing consumers working
    assert _mcp_cfg(LARK, "lark", "info-interaction-officer", 1) == \
        {"url": rres.gateway_url("info-interaction-officer")}
    assert rres.gateway_url("info-interaction-officer").endswith("/info-interaction-officer/mcp")
    # two or more → /<profile>/<leaf>/mcp, each route single-target; several targets
    # force a tool-name prefix and drift every key
    assert _mcp_cfg(LARK, "lark", "frontend", 2) == \
        {"url": f"http://{rres.GATEWAY_HOST}:{rres.GATEWAY_PORT}/frontend/lark/mcp"}
    # not on the list: keep connecting directly to upstream
    assert "not-yet-verified" not in rres.GATEWAY_ROUTED
    assert _mcp_cfg(LARK, "not-yet-verified", "frontend") == {"url": "http://lark-mcp:3000/mcp"}
    # on the list but missing role context: fall back to direct connection rather
    # than producing a half-built URL
    assert _mcp_cfg(LARK, "lark", None) == {"url": "http://lark-mcp:3000/mcp"}
    # both generators share one source: the gateway port here must match the other generator's default
    _gw = open(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..",
               "external", "gateway", "agentgateway", "gen-gateway-config.py")).read()
    assert f"port={rres.GATEWAY_PORT}" in _gw, "网关端口在两生成器间漂移(ADR 0060 同源不变式)"
    assert "gateway_route_path" in _gw, "gen-gateway-config 未消费 rres 路径规则(ADR 0060 同源不变式)"
    # every list member must really be an http leaf, or it becomes a dead entry
    _tv = rres.tools_view()
    for _n in rres.GATEWAY_ROUTED:
        assert _tv.get(_n, {}).get("transport") == "http", f"GATEWAY_ROUTED 含非 http leaf:{_n}"
    print("✓ ADR 0060:单 leaf=/<p> · 多 leaf=/<p>/<leaf>(单 target 零前缀)· 名单外直连 · 端口/路径规则同源 · 名单皆 http")
    print("== gen-profiles selftest PASS ==")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
    else:
        args = [a for a in sys.argv[1:] if not a.startswith("-")]
        main(args[0] if args else None)
