#!/usr/bin/env python3
"""manifest.py — 统一中间表示(Manifest IR;ADR 0036 两线汇流)。

team 编译器的【IR 层】:把"选谁(substrate selector)"和"怎么落地(projector)"切开。
两条线产同一个 Manifest:
  · manifest_for_profile(role)        —— profile 线(看板/work):带 identity(SOUL/Card/路由串)+ enforcement
  · manifest_for_scope(project, hand) —— equip 线(咨询/装备):无 identity,纯 resources

下游(Phase 2 projector)只认 Manifest、不认它来自哪条线:project(manifest, engine) → 各平台原生位
(L2 手 ruler 兜底 self;Hermes self/gen-profiles)。本层平台无关、确定性、可对拍(manifest.schema.json)。

CLI:
  python3 manifest.py --profile <role> [<roster.yaml>]   # 打印某角色的 Manifest
  python3 manifest.py --scope <project> [hand]            # 打印某 scope 的 Manifest
  python3 manifest.py --selftest
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = _HERE                                            # 向上找 team/(深度无关)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("resolve", "assemble", "render"):           # materialize 各阶段供兄弟 import
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres

SCHEMA = "oc.manifest/1"


def engine_for_hand(hand):
    """hand 标签 → 引擎键。none/未声明 = Hermes(脑侧原生);其余 hand 值即引擎键(claude-code/codex)。"""
    return "hermes" if hand in (None, "none", "hermes") else hand


def _mcp_entry(name, registry=None):
    """资源名 → MCP 端点条目(transport/endpoint/identity),派生自 resources.yaml(tools_view)。"""
    t = rres.tools_view(registry).get(name, {}) or {}
    return {"name": name, "transport": t.get("transport"),
            "endpoint": t.get("endpoint"), "identity": t.get("identity")}


def _resources_block(skills, mcp_names, plugins=None, toolsets=None, registry=None,
                     commands=None, hooks=None):
    return {
        "skills": sorted(skills or []),
        "plugins": sorted(plugins or []),
        "toolsets": list(toolsets or []),   # toolset 顺序非字典序无意义,保留 resolve 的 sorted
        "mcp": [_mcp_entry(n, registry) for n in sorted(mcp_names or [])],
        # flat-artifact-kinds:command/hook 仅 hand-global 线(manifest_for_hand)填;profile/scope 恒空。
        "commands": sorted(commands or []),
        "hooks": sorted(hooks or []),
    }


def _a2a_skills_from_resources(res, registry=None):
    """ADR 0045/P5:从绑定的能力资源派生 A2A AgentSkill[](让 A2A 卡的 discovery 面真实反映装备)。
    源=绑定的 skill 资源;id/name=资源名,description=资源 description(P1 改名),tags=[skill, division?]。
    ★只喂 A2A 卡(discovery/peer 面),不进 Hermes 原生路由串★——路由面保持 summary-only,
    免动路由准确率(team-roster §197 教训:盲改 description 降分;路由准确率门需 live LLM 跑,不在沙箱)。"""
    reg = registry or rres.load_resources()
    desc_by = rres.skill_descriptions(reg)
    div_by = {r.get("name"): (r.get("labels") or {}).get("division") for r in reg.get("resources", [])}
    out = []
    for name in res.get("skill", []) or []:
        tags = ["skill"] + ([div_by[name]] if div_by.get(name) else [])
        out.append({"id": name, "name": name, "description": desc_by.get(name, ""), "tags": tags})
    return out


def manifest_for_profile(role, roster, registry=None):
    """profile 线:一个角色 → Manifest(identity + enforcement + resources;target=该角色的引擎)。
    携带 gen-profiles/projector 物化所需的全部输入(SOUL 源、路由串、A2A Card、disabled、routing_scope)。"""
    defaults = roster.get("defaults", {}) or {}
    name = role.get("name")
    labels = rres.effective_labels(role, defaults)
    hand = labels.get("hand")
    res = rres.resolve_resources(role, roster, registry)
    description = (role.get("description") or "").strip()
    # P5:A2A 卡 skills[] 从 bind ⋈ resources 派生(不在 roster 硬存);路由串=description 本体
    card_skills = _a2a_skills_from_resources(res, registry)
    routes = (role.get("routes") or "").strip()
    routing_scope = None
    if routes:
        routing_scope = sorted(n for n in rres.roles_matching(roster, routes) if n != name)
    return {
        "schema": SCHEMA,
        "line": "profile",
        "target": {"engine": engine_for_hand(hand), "hand": hand, "project": labels.get("project")},
        "identity": {
            "name": name,
            "soul_src": os.path.join("core", "roles", f"{name}.md"),
            "model": role.get("model") or defaults.get("model"),
            "external_bridge": hand not in (None, "none", "hermes"),
            "routing_description": rres.render_hermes_description(description),   # = description 本体
            "agent_card": rres.render_agent_card(name, description, skills=card_skills, labels=labels),   # 派生 skills → A2A 卡真实反映 bind
        },
        "enforcement": {
            # disabled_toolsets 已移出 roster/IR:Hermes toolset 收窄归 render/hermes/toolset-policy.yaml
            # (hand-specific 归 adapter,flat-artifact-kinds;gen-profiles 按角色名直接读)。
            "routing_scope": routing_scope,
        },
        "resources": _resources_block(res["skill"], res["mcp"], res["cc-plugin"], res.get("toolset", []), registry),
    }


def manifest_for_scope(project=None, hand=None, role=None, scope_select=None, subset=None,
                       roster=None, registry=None):
    """equip 线:一个作用域 → Manifest(无 identity,纯 resources)。
    候选源:scope_select(组织树子树 scope_resources)| project(project_resources)。
    subset = equip 推荐挑出的最小子集 {skills:[...], tools:[...]}(None=全候选)。"""
    roster = roster if roster is not None else rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    if scope_select:
        r = rres.scope_resources(roster, scope_select, role)
        skills, mcp_names, plugins = r["skills"], r["tools"], r.get("plugins", [])
    else:
        r = rres.project_resources(roster, project, role)
        skills, mcp_names, plugins = r["skills"], r["tools"], []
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
        "enforcement": {"routing_scope": None},
        "resources": _resources_block(skills, mcp_names, plugins, [], registry),
    }


def manifest_for_hand(hand, roster=None, registry=None):
    """hand-global 线(flat-artifact-kinds §5.3):一只手 → Manifest(无 identity;
    resources.commands/hooks 由 render/emit.py 按 hand-global 作用域填 —— = command/hook 打平进 IR 的载体)。
    skill/mcp/cc-plugin 走 profile/scope 线(per-role/scope),不在此;故此处 skills/mcp/plugins 恒空。"""
    sys.path.insert(0, os.path.join(TEAM, "materialize", "render"))
    import emit  # hand-global 解析 + capability-matrix 策略层
    reg = registry if registry is not None else rres.load_resources()
    cmds = [r["name"] for r in emit.commands_for_hand(hand, reg)]
    hks = [h["name"] for h in emit.hooks_for_hand(hand, reg)]
    return {
        "schema": SCHEMA,
        "line": "hand",
        "target": {"engine": engine_for_hand(hand), "hand": hand, "project": None},
        "identity": None,
        "enforcement": {"routing_scope": None},
        "resources": _resources_block([], [], [], [], reg, commands=cmds, hooks=hks),
    }


# ── 便捷取值(下游不必各自解构)──
def manifest_skills(m):
    return list(m["resources"]["skills"])


def manifest_mcp_names(m):
    return [e["name"] for e in m["resources"]["mcp"]]


def selftest():
    errs = []
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    reg = rres.load_resources()

    # profile 线:dev(工程 CC)应带 identity + 工程 skill;cto(hand:none)→ engine=hermes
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
        errs.append(f"cto(hand:none) target.engine 应=hermes,实={mc['target']['engine']}")
    if mc["identity"]["external_bridge"]:
        errs.append("cto external_bridge 应=False(hand:none)")

    # scope 线:notebook-manager 含 notebook-gardening、idea-factory 不含(= projector 旧断言)
    m1 = manifest_for_scope(project="notebook-manager")
    m2 = manifest_for_scope(project="idea-factory")
    if "notebook-gardening" not in manifest_skills(m1):
        errs.append("scope(notebook-manager) 应含 notebook-gardening")
    if "notebook-gardening" in manifest_skills(m2):
        errs.append("scope(idea-factory) 不应含 notebook-gardening")
    if m1["identity"] is not None:
        errs.append("scope 线 identity 应为 None")

    # subset 收窄
    m3 = manifest_for_scope(project="notebook-manager", subset={"skills": ["notebook-gardening"], "tools": []})
    if manifest_skills(m3) != ["notebook-gardening"]:
        errs.append(f"subset 收窄失败:{manifest_skills(m3)}")

    # hand-global 线(flat-artifact-kinds):command/hook 进 IR;skill/mcp/plugin 恒空
    mh = manifest_for_hand("claude-code", roster, reg)
    if mh["line"] != "hand" or mh["identity"] is not None:
        errs.append("manifest_for_hand:line 应=hand 且 identity=None")
    if "work" not in mh["resources"]["commands"]:
        errs.append(f"manifest_for_hand(cc).commands 应含 work:{mh['resources']['commands']}")
    if "session-start" not in mh["resources"]["hooks"]:
        errs.append(f"manifest_for_hand(cc).hooks 应含 session-start:{mh['resources']['hooks']}")
    if mh["resources"]["skills"] or mh["resources"]["mcp"]:
        errs.append("manifest_for_hand:skill/mcp 应恒空(它们走 profile/scope 线)")
    # profile/scope 线不得带 command/hook(打平不泄漏进 per-role/scope)
    if md["resources"].get("commands") or md["resources"].get("hooks"):
        errs.append("profile 线 resources.commands/hooks 应恒空")

    # schema 一致性(若 jsonschema 在)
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
