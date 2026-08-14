#!/usr/bin/env python3
"""The unified intermediate representation: the Manifest IR.

The team compiler's IR layer, separating "who is selected" from "how it lands".
Two lines produce the same Manifest shape:
  · manifest_for_profile(role)        — the profile line: identity (SOUL/card/
                                        routing string) plus resources
  · manifest_for_scope(project, hand) — the equip line: no identity, resources only

Downstream, the projector only knows the Manifest and not which line produced it.
This layer is platform-independent, deterministic, and checkable against
manifest.schema.json.

CLI:
  python3 manifest.py --profile <role> [<roster.yaml>]
  python3 manifest.py --scope <project> [hand]
  python3 manifest.py --selftest
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = _HERE                                            # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):           # each materialize stage, for sibling imports
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres

SCHEMA = "oc.manifest/1"


def engine_for_hand(hand):
    """The hand label → the engine key. Every Role must belong explicitly to one Hand."""
    value = str(hand or "").strip()
    if not value or value == "none":
        raise ValueError("Role 必须显式声明 hand；不再将 none/缺省值隐式映射为 Hermes")
    return value


def _mcp_entry(name, registry=None):
    """Resource name → MCP endpoint entry (transport/endpoint/identity), derived from
    the capability catalog."""
    t = rres.tools_view(registry).get(name, {}) or {}
    return {"name": name, "transport": t.get("transport"),
            "endpoint": t.get("endpoint"), "identity": t.get("identity")}


def _resources_block(skills, mcp_names, plugins=None, toolsets=None, registry=None,
                     commands=None, hooks=None):
    return {
        "skills": sorted(skills or []),
        "plugins": sorted(plugins or []),
        "toolsets": list(toolsets or []),   # order is meaningless; keep resolve's sorted result
        "mcp": [_mcp_entry(n, registry) for n in sorted(mcp_names or [])],
        # command/hook are filled only on the hand-global line; profile/scope leave them empty
        "commands": sorted(commands or []),
        "hooks": sorted(hooks or []),
    }


def _a2a_skills_from_resources(res, registry=None):
    """Derive A2A AgentSkill[] from the bound capability resources, so the A2A card's
    discovery surface really reflects what is equipped. Feeds the A2A card
    (discovery/peer surface) only, never the Hermes routing string — the routing
    surface stays summary-only, since a blind description change measurably hurts
    routing accuracy and that gate needs a live LLM run to check."""
    reg = registry or rres.load_resources()
    desc_by = rres.skill_descriptions(reg)
    div_by = {r.get("name"): (r.get("labels") or {}).get("division") for r in reg.get("resources", [])}
    out = []
    for name in res.get("skill", []) or []:
        tags = ["skill"] + ([div_by[name]] if div_by.get(name) else [])
        out.append({"id": name, "name": name, "description": desc_by.get(name, ""), "tags": tags})
    return out


def manifest_for_profile(role, roster, registry=None):
    """The profile line: one role → Manifest (identity plus resources, targeting that
    role's engine).

    Native Hermes kanban/routing_scope has retired along with the Card authority
    migration. Routing is done by Brain consuming Role descriptions and Team
    selectors, and a second DAG configuration is no longer pushed to the provider
    profile.
    """
    defaults = roster.get("defaults", {}) or {}
    name = role.get("name")
    labels = rres.effective_labels(role, defaults)
    hand = labels.get("hand")
    res = rres.resolve_resources(role, roster, registry)
    description = (role.get("description") or "").strip()
    # the A2A card's skills[] derives from bind ⋈ resources rather than being stored;
    # the routing string is the description itself
    card_skills = _a2a_skills_from_resources(res, registry)
    return {
        "schema": SCHEMA,
        "line": "profile",
        "target": {"engine": engine_for_hand(hand), "hand": hand, "project": labels.get("project")},
        "identity": {
            "name": name,
            "soul_src": os.path.join("core", "roles", f"{name}.md"),
            "model": role.get("model") or defaults.get("model"),
            "external_bridge": hand not in (None, "none", "hermes"),
            "routing_description": rres.render_hermes_description(description),   # equals description itself
            "agent_card": rres.render_agent_card(name, description, skills=card_skills, labels=labels),   # derived skills, so the card reflects bind
        },
        # Hand-specific enforcement belongs to each adapter; disabling native kanban
        # for Hermes is enforced by gen-profiles and toolset-policy, never faked as a
        # neutral IR field.
        "enforcement": {},
        "resources": _resources_block(res["skill"], res["mcp"], res["cc-plugin"], res.get("toolset", []), registry),
    }


def manifest_for_scope(project=None, hand=None, role=None, scope_select=None, subset=None,
                       roster=None, registry=None):
    """The equip line: one scope → Manifest, no identity, resources only.

    Candidates come from either an org-tree subtree selector or a project.
    `subset` is the minimal subset the equip recommender picked ({skills, tools});
    None means the full candidate set."""
    roster = roster if roster is not None else rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    if scope_select:
        r = rres.scope_resources(roster, scope_select, role)
        skills, mcp_names, plugins = r["skills"], r["tools"], r.get("plugins", [])
    else:
        r = rres.project_resources(roster, project, role)
        skills, mcp_names, plugins = r["skills"], r["tools"], []
    # The role union above answers "what does this project/org scope use?".  A
    # projection target answers the narrower question "what may this hand
    # receive?".  Intersect with the resource declarations' hand/project labels
    # so a Hermes-only control-plane MCP can never enter a Codex/Claude ruler
    # manifest merely because a global Hermes role belongs to the same project.
    if hand:
        reg = registry if registry is not None else rres.load_resources()
        permitted = {item["name"] for item in
                     rres.resources_in_scope(project=project, hand=hand, registry=reg)}
        skills = [name for name in skills if name in permitted]
        mcp_names = [name for name in mcp_names if name in permitted]
        plugins = [name for name in plugins if name in permitted]
    if subset:
        if subset.get("skills") is not None:
            skills = [s for s in skills if s in subset["skills"]]
        if subset.get("tools") is not None:
            mcp_names = [m for m in mcp_names if m in subset["tools"]]
    return {
        "schema": SCHEMA,
        "line": "scope",
        "target": {"engine": engine_for_hand(hand) if hand else None, "hand": hand, "project": project},
        "identity": None,
        "enforcement": {},
        "resources": _resources_block(skills, mcp_names, plugins, [], registry),
    }


def manifest_for_hand(hand, roster=None, registry=None):
    """The hand-global line: one hand → Manifest, no identity;
    resources.commands/hooks are filled by emit.py at hand-global scope — this is
    how commands and hooks flatten into the IR. skill/mcp/cc-plugin go through the
    profile/scope lines instead, so here they are always empty."""
    sys.path.insert(0, os.path.join(TEAM, "materialize", "compile"))
    import emit  # hand-global resolution plus the capability-matrix policy layer
    reg = registry if registry is not None else rres.load_resources()
    cmds = [r["name"] for r in emit.commands_for_hand(hand, reg)]
    hks = [h["name"] for h in emit.hooks_for_hand(hand, reg)]
    return {
        "schema": SCHEMA,
        "line": "hand",
        "target": {"engine": engine_for_hand(hand), "hand": hand, "project": None},
        "identity": None,
        "enforcement": {},
        "resources": _resources_block([], [], [], [], reg, commands=cmds, hooks=hks),
    }


# ── Convenience accessors, so consumers never destructure the shape themselves ──
def manifest_skills(m):
    return list(m["resources"]["skills"])


def manifest_mcp_names(m):
    return [e["name"] for e in m["resources"]["mcp"]]


def selftest():
    errs = []
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    reg = rres.load_resources()

    # profile line: an engineering role should carry identity plus engineering skills
    dev = rres.role_by_name(roster, "dev")
    md = manifest_for_profile(dev, roster, reg)
    if md["target"]["engine"] != "claude-code":
        errs.append(f"dev target.engine 应=claude-code,实={md['target']['engine']}")
    if "software-development" not in manifest_skills(md):
        errs.append(f"dev manifest 应含 software-development:{manifest_skills(md)}")
    if not md["identity"] or md["identity"]["name"] != "dev":
        errs.append("dev manifest 缺 identity")
    if md["identity"]["routing_description"] != rres.render_hermes_description(dev.get("description")):
        errs.append("manifest routing_description 与 description 渲染不同源")

    cto = rres.role_by_name(roster, "cto")
    mc = manifest_for_profile(cto, roster, reg)
    if mc["target"]["engine"] != "hermes":
        errs.append(f"cto(hand:hermes) target.engine 应=hermes,实={mc['target']['engine']}")
    if mc["identity"]["external_bridge"]:
        errs.append("cto external_bridge 应=False(resident Hermes Hand)")

    # scope line
    m1 = manifest_for_scope(project="one-creator")
    m2 = manifest_for_scope(project="idea-factory")
    if "notebook-gardening" not in manifest_skills(m1):
        errs.append("scope(one-creator) 应含全局 notebook-gardening")
    if "notebook-gardening" not in manifest_skills(m2):
        errs.append("scope(idea-factory) 也应含全局 notebook-gardening")
    if m1["identity"] is not None:
        errs.append("scope 线 identity 应为 None")

    # subset narrowing
    m3 = manifest_for_scope(project="one-creator", subset={"skills": ["notebook-gardening"], "tools": []})
    if manifest_skills(m3) != ["notebook-gardening"]:
        errs.append(f"subset 收窄失败:{manifest_skills(m3)}")

    # hand-global line: command/hook enter the IR; skill/mcp/plugin stay empty
    mh = manifest_for_hand("claude-code", roster, reg)
    if mh["line"] != "hand" or mh["identity"] is not None:
        errs.append("manifest_for_hand:line 应=hand 且 identity=None")
    if "do" not in mh["resources"]["commands"]:
        errs.append(f"manifest_for_hand(cc).commands 应含 do:{mh['resources']['commands']}")
    if "session-start" not in mh["resources"]["hooks"]:
        errs.append(f"manifest_for_hand(cc).hooks 应含 session-start:{mh['resources']['hooks']}")
    if mh["resources"]["skills"] or mh["resources"]["mcp"]:
        errs.append("manifest_for_hand:skill/mcp 应恒空(它们走 profile/scope 线)")
    # command/hook must never leak into the profile/scope lines
    if md["resources"].get("commands") or md["resources"].get("hooks"):
        errs.append("profile 线 resources.commands/hooks 应恒空")

    # schema consistency, when jsonschema is available
    try:
        import jsonschema
        s = json.load(open(os.path.join(_HERE, "manifest.schema.json"), encoding="utf-8"))
        for m in (md, mc, m1, mh):
            jsonschema.validate(m, s)
    except ImportError:
        pass
    except Exception as e:
        errs.append(f"manifest 不过 schema:{str(e).splitlines()[0]}")

    print("=== manifest selftest ===")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print("✓ PASS(profile 线 identity/engine + scope 线 resources/subset + 同源 + schema)")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--selftest" in args:
        sys.exit(selftest())
    if "--profile" in args:
        i = args.index("--profile")
        role_name = args[i + 1]
        path = args[i + 2] if len(args) > i + 2 else None
        roster = rres.load_roster(path or os.path.join(TEAM, "core", "roster.yaml"))
        print(json.dumps(manifest_for_profile(rres.role_by_name(roster, role_name), roster),
                         ensure_ascii=False, indent=2))
        sys.exit(0)
    if "--scope" in args:
        i = args.index("--scope")
        project = args[i + 1]
        hand = args[i + 2] if len(args) > i + 2 else None
        print(json.dumps(manifest_for_scope(project=project, hand=hand), ensure_ascii=False, indent=2))
        sys.exit(0)
    if "--hand" in args:
        i = args.index("--hand")
        hand = args[i + 1] if len(args) > i + 1 else "claude-code"
        print(json.dumps(manifest_for_hand(hand), ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__)
