#!/usr/bin/env python3
"""Offline selftest for brain-mcp team tools (slice 4) -- reads the REAL
team/roster.yaml (default OC_TEAM_DIR = ../team). The old governance
checklist has been retired; this test only covers roster/manifest
behavior."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ -> brain-mcp root (so `import _paths` resolves)
import _paths  # noqa: F401,E402  (restructure: puts subdirectories on sys.path)
import team_tools as TEAM  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    # --- roster ---
    # Expected counts are derived live from roster.yaml (this prevents
    # hardcoded drift: the test automatically tracks role
    # additions/removals instead of needing a manual number update each
    # time, while still catching real inconsistency between
    # roster_query / team_manifest / role_names, or between any of them
    # and the file itself).
    import yaml
    _team_dir = os.environ.get("OC_TEAM_DIR", os.path.join(HERE, "..", "..", "team"))
    with open(os.path.join(_team_dir, "core", "roster.yaml"), encoding="utf-8") as _rf:
        N = len(yaml.safe_load(_rf).get("roles", []))
    allr = TEAM.roster_query()
    check(f"roster_query() 计数 == roster.yaml 角色数({N})", allr.get("count") == N, str(allr.get("count")))
    cto = TEAM.roster_query(role="cto")
    check("roster_query(role=cto) 返完整记录(ADR 0034:spawn 删,编排者=有 kanban-orchestrator 能力)",
          cto.get("division") == "leadership" and cto.get("is_orchestrator") is True,
          str({"division": cto.get("division"), "is_orchestrator": cto.get("is_orchestrator")}))
    eng = TEAM.roster_query(division="engineering")
    check("roster_query(division=engineering) 有角色", eng.get("count", 0) > 0,
          str(eng.get("count")))

    # project_roster: global roles (whose project defaults to "*") must
    # be included in a project's scope -- don't accidentally trim them. A
    # regression once checked only for an empty project string to mean
    # "global," but v2's actual default is "*", which made
    # team_surface(<proj>) return empty and silently emptied the routing
    # surface for /work plan and consultation.
    full_r = TEAM.project_roster(None)
    oc_r = TEAM.project_roster("one-creator")
    # Robust check: global roles (project in {*, empty}) must all
    # appear in project_roster(<proj>) -- don't accidentally trim them;
    # roles scoped to a different project (e.g. mongolist@monge-ai)
    # correctly shouldn't appear. Avoid a hardcoded tolerance for this,
    # since that would be fragile against future changes in
    # project-scoped role counts.
    _proj = lambda r: (r.get("project") or "*").strip()
    global_names = {r["name"] for r in full_r if _proj(r) in ("", "*")}
    oc_names = {r["name"] for r in oc_r}
    check("project_roster(<proj>) 含全部全局角色(project='*' 算全局,非误剪)",
          global_names <= oc_names and len(oc_r) > 10,
          f"全局 {len(global_names)} ⊆ one-creator {len(oc_r)}(full={len(full_r)});缺={sorted(global_names - oc_names)[:5]}")
    check("project_roster 含 cto(全局编排器进路由面)", any(r["name"] == "cto" for r in oc_r))

    # scoped_roster: narrows the routing roster to an org-tree subtree (team_surface scope; flat storage plus scoped routing scales past 100+ roles).
    eng_sub = TEAM.scoped_roster(None, "division ~ engineering")
    gtm_sub = TEAM.scoped_roster(None, "division ~ gtm-marketing")
    check("scoped_roster(division ~ engineering) 收窄 < 全量", 0 < len(eng_sub) < len(full_r),
          f"{len(eng_sub)}/{len(full_r)}")
    check("scoped_roster 子树跨部门隔离(eng ∩ gtm = ∅)",
          set(r["name"] for r in eng_sub).isdisjoint(r["name"] for r in gtm_sub))
    check("scoped_roster 子树只含该部门(engineering*)",
          all((r.get("division") or "").startswith("engineering") for r in eng_sub))
    try:
        TEAM.scoped_roster(None, "division ~~~ bad"); _bad = False
    except ValueError:
        _bad = True
    check("scoped_roster 非法 selector 明确报错(不静默返全量)", _bad)

    names = TEAM.roster_role_names()
    check(f"roster_role_names 含 cto/dev/qa,共 {N}",
          len(names) == N and {"cto", "dev", "qa"} <= set(names), str(len(names)))

    # --- invariant: roster.yaml's defaults (hand: claude-code) must be
    # resolved into every role ---
    # (a real regression: execution roles rely on inheriting this
    # default, and roster_query once returned hand=null for them)
    hands = {r["name"]: r.get("hand") for r in allr["roles"]}
    nnull = sum(1 for v in hands.values() if v is None)
    check("defaults 已解析:执行角色 hand=claude-code(非 null)",
          hands.get("dev") == "claude-code" and hands.get("qa") == "claude-code" and nnull == 0,
          f"dev={hands.get('dev')} null数={nnull}")
    check("脑侧 hand=none 角色(显式覆盖默认):cto/team-consult/team-discuss",
          hands.get("cto") == "hermes" and hands.get("team-consult") == "hermes"
          and hands.get("team-discuss") == "hermes",
          f"cto={hands.get('cto')} team-consult={hands.get('team-consult')} team-discuss={hands.get('team-discuss')}")

    # --- tools / team_manifest / executor mapping ---
    th = TEAM._load_tools()
    thn = th.get("tools") or {}
    check("tools_view(派生自 capability catalog,ADR 0036)读到 a-browser/lark", "a-browser" in thn and "lark" in thn,
          str(list(thn.keys())[:4]))
    mani = TEAM.team_manifest()
    check(f"team_manifest roles=={N}(== roster.yaml)", mani["super_team"]["roles"] == N,
          str(mani["super_team"]["roles"]))
    check("team_manifest 默认执行器=claude-code",
          mani["super_team"]["default_executor"] == "claude-code")
    check("team_manifest 有 tool a-browser",
          any(t["name"] == "a-browser" for t in mani["tools"]))
    check("team_manifest 有 executors(claude-code/codex)",
          {"claude-code", "codex"} <= {e["name"] for e in mani["executors"]},
          str([e["name"] for e in mani["executors"]]))
    check("team_manifest 无 governance 字段(已退役)", "governance" not in mani)

    # identity and lifecycle are kept separate: CTO is assigned to the Hermes hand, but doesn't appear in the external card-pull surface.
    check("role_hand(dev)=claude-code",
          TEAM.role_hand("dev") == "claude-code", str(TEAM.role_hand("dev")))
    check("role_hand(cto)=hermes",
          TEAM.role_hand("cto") == "hermes", str(TEAM.role_hand("cto")))
    check("external_executor(cto)=None(resident run 需明确触发)",
          TEAM.external_executor("cto") is None, str(TEAM.external_executor("cto")))
    rfe = TEAM.roles_for_hand("claude-code")
    check("roles_for_hand(claude-code) 含 dev 不含 cto", "dev" in rfe and "cto" not in rfe,
          f"{len(rfe)} roles")
    # Codex seats (dev-codex/code-reviewer-codex) were added to the
    # roster; the old "must be empty" assertion was updated to match
    # reality. Root cause of the staleness: roster changes don't trigger
    # the brain-mcp CI path, so this had silently rotted until it was
    # noticed and fixed while touching brain-mcp for an unrelated
    # change.
    rfx = TEAM.roles_for_hand("codex")
    check("roles_for_hand(codex) 含 dev-codex 不含 cto", "dev-codex" in rfx and "cto" not in rfx,
          f"{len(rfx)} roles")
    check("roles_for_hand(hermes) 含 cto",
          "cto" in TEAM.roles_for_hand("hermes"))

    # consult (the read-only decision-support surface): recommended roles plus gaps (gate_risk has since been removed).
    c = TEAM.consult("市场调研和竞品分析")
    # market-researcher was merged into researcher (a role-count consolidation from 29 to 27); research intents now route to researcher.
    check("consult 调研意图→researcher 居前",
          c.get("recommended_roles") and c["recommended_roles"][0]["name"] == "researcher",
          str([x["name"] for x in c.get("recommended_roles", [])][:3]))
    check("consult 不再返回 gate_risk(已移除)", "gate_risk" not in c)
    check("consult ascii 乱码→无匹配 + gap 提示(能力缺口)",
          (lambda r: not r.get("recommended_roles") and bool(r.get("gap")))(
              TEAM.consult("zzzqqq xxyy wwjj kkpp")))
    check("consult 空问题→error", "error" in TEAM.consult(""))

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp team slice: roster + manifest + hand→执行器映射 sound.")


if __name__ == "__main__":
    main()
