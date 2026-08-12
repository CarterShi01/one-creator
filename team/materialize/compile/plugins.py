#!/usr/bin/env python3
"""The (kind × hand) materializer.

Division of labour: ruler projects standard content atoms (skill/mcp/rules); this
materializer handles real materialization for the hand-specific kinds ruler
cannot project — cc-plugin through `claude plugin marketplace add` plus
`claude plugin install`, pure CLI, no LLM, no cost gate.

Single source: the batch installer, the projector's self_supplement, and any
future per-enable path all share `plan_cc_plugins` instead of each inlining the
same logic. Plan and apply are separate: plan is a pure, unit-testable function,
apply really runs the CLI.

CLI:
  python3 materialize.py --emit-install-team <resources.json> <catalog>   # print bash lines
  python3 materialize.py --apply <resources.json> <catalog> <config_dir>  # really run claude plugin ...
  python3 materialize.py --selftest
"""
import json
import os
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
REPO = os.path.dirname(TEAM)
RESOURCES = os.path.join(REPO, "capability", "core", "catalog.yaml")


def load_marketplaces(resources_yaml=None):
    """cc-plugin install sources (OC alias → {type, repo, name?}). A marketplace is a
    Claude Code-specific mechanism and lives in hands.yaml's claude-code entry, not
    in the general capability catalog."""
    p = os.path.join(TEAM, "core", "hands.yaml")   # hands.yaml lives in core/, the declaration layer
    d = yaml.safe_load(open(p, encoding="utf-8")) or {}
    return ((d.get("hands") or {}).get("claude-code") or {}).get("marketplaces", {}) or {}


def plan_cc_plugins(plugin_names, marketplaces):
    """A cc-plugin list plus the marketplace directory →
    {marketplace_add:[repo], install:[spec], skillkit:[repo]}. A pure function
    that touches neither network nor disk."""
    adds, installs, skillkit, seen = [], [], [], set()
    for entry in plugin_names or []:
        mkt, plugin = (entry.split("/", 1) + [None])[:2] if "/" in entry else (entry, None)
        if mkt == "official":
            # the official source is supposed to be automatically available, but some
            # versions do not register it, so add it explicitly
            if "official" not in seen:
                adds.append("anthropics/claude-plugins-official"); seen.add("official")
            if plugin:
                installs.append(f"{plugin}@claude-plugins-official")
            continue
        spec = marketplaces.get(mkt, {})
        if spec.get("type") == "github":
            market = spec.get("name", mkt)   # the name it actually registers under, not the OC alias
            if mkt not in seen:
                adds.append(spec["repo"]); seen.add(mkt)
            if plugin:
                installs.append(f"{plugin}@{market}")
        elif spec.get("type") == "skillkit":
            skillkit.append(spec["repo"])
    return {"marketplace_add": adds, "install": installs, "skillkit": skillkit}


# ── The (kind × hand) dispatch table ──────────────────────────────────────
# Only cc-plugin × claude-code has a real entry today; others are added when a
# real resource for them appears.
def materialize_plan(resources, engine, marketplaces):
    """The materialization plan for hand-specific kinds ruler cannot project,
    dispatched by (kind × hand). Returns {kind: plan}; empty means no such
    resources, or that hand has no materializer for them."""
    plan = {}
    if engine == "claude-code":
        cc = resources.get("cc-plugin") or []
        if cc:
            plan["cc-plugin"] = plan_cc_plugins(cc, marketplaces)
    # other kinds get an entry only once a real resource and a materializer for
    # that hand both exist
    return plan


def apply_cc_plugins(plan, config_dir):
    """Really materialize cc-plugins into config_dir: marketplace add plus plugin
    install. Pure CLI (git clone plus writing config), no LLM, no cost gate.
    Returns {marketplace_add:[{repo,rc}], install:[{spec,rc,err}], skillkit:[repo]}."""
    env = {**os.environ, "CLAUDE_CONFIG_DIR": config_dir}
    out = {"marketplace_add": [], "install": [], "skillkit": list(plan.get("skillkit", []))}
    for repo in plan.get("marketplace_add", []):
        r = subprocess.run(["claude", "plugin", "marketplace", "add", repo],
                           env=env, capture_output=True, text=True)
        out["marketplace_add"].append({"repo": repo, "rc": r.returncode})
    for spec in plan.get("install", []):
        r = subprocess.run(["claude", "plugin", "install", spec],
                           env=env, capture_output=True, text=True)
        out["install"].append({"spec": spec, "rc": r.returncode,
                               "err": ("" if r.returncode == 0 else (r.stderr or r.stdout or "")[-200:])})
    return out


def _emit_install_team(res_json, res_yaml):
    """Print the command lines the installer's bash consumes."""
    plugs = (json.load(open(res_json, encoding="utf-8")) or {}).get("plugins", []) or []
    plan = plan_cc_plugins(plugs, load_marketplaces(res_yaml))
    for repo in plan["marketplace_add"]:
        print(f"MARKETPLACE {repo}")
    for spec in plan["install"]:
        print(f"INSTALL {spec}")
    for repo in plan["skillkit"]:
        print(f"SKILLKIT {repo}")


def _selftest():
    mkts = {"superpowers": {"type": "github", "repo": "obra/superpowers", "name": "superpowers"},
            "anthropics-skills": {"type": "github", "repo": "anthropics/skills", "name": "anthropics-skills"},
            "marketingskills": {"type": "skillkit", "repo": "coreyhaines31/marketingskills"}}
    # the official source's registered name, plus github alias→real name, plus skillkit
    p = plan_cc_plugins(["official/commit-commands", "superpowers/superpowers",
                         "anthropics-skills/document-skills", "marketingskills"], mkts)
    ok = True

    def chk(name, cond):
        nonlocal ok
        print(("✓" if cond else "✗"), name)
        ok = ok and cond
    chk("official → marketplace anthropics/claude-plugins-official", "anthropics/claude-plugins-official" in p["marketplace_add"])
    chk("official install spec @claude-plugins-official", "commit-commands@claude-plugins-official" in p["install"])
    chk("github 别名 superpowers → repo obra/superpowers", "obra/superpowers" in p["marketplace_add"])
    chk("github install spec=plugin@注册名(不带 mkt 前缀)", "superpowers@superpowers" in p["install"])
    chk("marketplace 去重(seen)", p["marketplace_add"].count("anthropics/claude-plugins-official") == 1)
    chk("skillkit 分流", "coreyhaines31/marketingskills" in p["skillkit"])
    # (kind×hand) dispatch: a non-CC hand or no cc-plugin resources yields empty
    chk("materialize_plan codex 手 → 空(无 cc-plugin 物化器)", materialize_plan({"cc-plugin": ["x"]}, "codex", mkts) == {})
    chk("materialize_plan cc 手无 cc-plugin → 空", materialize_plan({"cc-plugin": []}, "claude-code", mkts) == {})
    chk("materialize_plan cc 手有 cc-plugin → 出 cc-plugin 计划",
        "cc-plugin" in materialize_plan({"cc-plugin": ["official/commit-commands"]}, "claude-code", mkts))
    print("\n" + ("== materialize selftest PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        sys.exit(_selftest())
    if a and a[0] == "--emit-install-team" and len(a) >= 3:
        _emit_install_team(a[1], a[2]); sys.exit(0)
    if a and a[0] == "--apply" and len(a) >= 4:
        res, ry, cfg = a[1], a[2], a[3]
        plugs = (json.load(open(res, encoding="utf-8")) or {}).get("plugins", []) or []
        plan = plan_cc_plugins(plugs, load_marketplaces(ry))
        print(json.dumps(apply_cc_plugins(plan, cfg), ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__); sys.exit(2)
