#!/usr/bin/env python3
"""Generate portal.json for the webui's Team resource portal.

The portal is resource-centric: resources are the center, roles are consumers.
The frontend has zero binding logic — every selector and inheritance resolution
runs at generation time in Python, and the frontend only renders the flattened
result. As with gen-roster-view: the webui never reimplements binding resolution
in JS, avoiding declaration-vs-reality drift.

Resource inventory: resources[] (with reverse dependencies and health badges),
roles[], marketplaces, stats. A later stage adds the resource×role matrix, the
truth-source-to-hand pipeline lineage, and planes.

Shares its source with brain-mcp's team tools and gen-roster-view: all three go
through roster_resolver, so the cockpit, webui and portal see one resolution.
"""
import json
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
_REPO = os.path.dirname(TEAM)
_DRAFTS = os.path.join(_REPO, "brain-mcp", "bridge", "sourcing")
if os.path.isdir(_DRAFTS):
    sys.path.insert(0, _DRAFTS)
import oc_paths  # noqa: E402  the single source for the ledger's canonical paths
import roster_resolver as rres  # noqa: E402


def _existing_runtime_field(name):
    """Keep the previous projection when a runtime source is unreachable. Unreachable is
    not the same as known-empty."""
    path = os.path.join(TEAM, ".gen", "portal.json")
    try:
        data = json.load(open(path, encoding="utf-8"))
        value = data.get(name)
        return value if isinstance(value, list) else []
    except Exception:  # noqa: BLE001
        return []


def _toks(s):
    return {t for t in re.split(r"[-_]", (s or "").lower()) if len(t) > 2}


def _usage_evidence(home, rel, skill):
    """A candidate's usage evidence: read its skill tree's native .usage.json for
    use/view counts. A candidate used N times by its own role and one never touched
    carry completely different review weight. Unavailable returns None, so it is
    not shown."""
    if "/skills/" not in "/" + rel + "/":
        return None
    try:
        skills_root = os.path.join(home, rel.split("/skills/")[0], "skills")
        data = json.load(open(os.path.join(skills_root, ".usage.json"), encoding="utf-8"))
        e = data.get(skill)
        if isinstance(e, dict):
            return int(e.get("use_count", 0)) + int(e.get("view_count", 0))
    except Exception:  # noqa: BLE001
        pass
    return None


def _candidates(res_names):
    """Read the candidate ledger — Hermes's self-learned skills — for the webui's
    promote review: description, source, near-duplicate existing resources, and
    the promote command. The portal is read-only; a real promote still runs the
    command by hand."""
    home = oc_paths.resolve_hermes_home(TEAM)
    led = oc_paths.oc_ledger(".oc-candidates.json")
    if not os.path.isfile(led):
        return _existing_runtime_field("candidates")
    try:
        data = json.load(open(led, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return _existing_runtime_field("candidates")
    out = []
    for e in data if isinstance(data, list) else []:
        if not isinstance(e, dict) or not e.get("skill"):
            continue
        role, skill, rel = e.get("role"), e.get("skill"), e.get("path") or ""
        smd = os.path.join(home, rel, "SKILL.md")
        desc, content = "", ""
        if os.path.isfile(smd):
            try:
                txt = open(smd, encoding="utf-8").read()
                content = txt[:4000]                      # embedded at generation time, since the portal cannot reach the source directly
                if txt.startswith("---"):
                    fm = yaml.safe_load(txt.split("---", 2)[1]) or {}
                    desc = (fm.get("description") or "").strip()
            except Exception:  # noqa: BLE001
                pass
        # near-duplicate existing resources, to prevent a redundant promote
        similar = sorted(n for n in res_names if n != skill and (_toks(skill) & _toks(n)))
        out.append({
            "role": role, "skill": skill, "path": rel, "desc": desc, "content": content,
            "learned_at": e.get("learned_at"), "note": e.get("note") or "",
            "exists": os.path.isfile(smd), "similar_declared": similar[:3],
            "usage": _usage_evidence(home, rel, skill),   # usage evidence; None means no data
            "promote_cmd": f"python3 brain-mcp/offline/sourcing/promote-learned.py --role {role} --skill {skill}",
        })
    return out


def _suggestions():
    """Read the team-optimization suggestions ledger for the webui's health view — the
    counterpart to candidate skills. The ledger is written by team-builder itself,
    using an LLM judgement to produce suggestions rather than a mechanical
    generator. The portal is read-only."""
    led = oc_paths.oc_ledger(".oc-suggestions.json")
    if not os.path.isfile(led):
        return _existing_runtime_field("suggestions")
    try:
        data = json.load(open(led, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return _existing_runtime_field("suggestions")
    if isinstance(data, dict):
        data = data.get("suggestions") or data.get("items") or []
    return [e for e in (data if isinstance(data, list) else []) if isinstance(e, dict) and e.get("id")]


def _drafts():
    """The unified team-resource draft queue. A read failure keeps the previous runtime
    fields; the portal is a review projection, not a write entry point."""
    try:
        import team_drafts
        data = team_drafts.list_drafts(status="pending", include_legacy=True)
        return data.get("drafts") or []
    except Exception:  # noqa: BLE001
        return _existing_runtime_field("drafts")


def build():
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    reg = rres.load_resources()
    resources = reg.get("resources", []) or []
    marketplaces = rres.plugin_marketplaces()   # lives under hands.yaml, CC-specific
    roles = [r for r in roster.get("roles", []) or [] if isinstance(r, dict) and r.get("name")]

    # ── Role view plus each role's resolved resources ───────────────────────
    # Two sources: direct is the role's own bind; inherited comes from group
    # bindings via nearest-wins.
    role_views, consumers, c_direct, c_inherit = [], {}, {}, {}
    for r in roles:
        rv = rres.role_view(r, roster)
        res = rres.resolve_resources(r, roster, reg)
        direct = set()                                   # (kind,name) from the role's own bind
        for item in (r.get("bind") or []):
            for kind, nm in rres._as_refs(item, reg):
                direct.add((kind, nm))
        role_views.append({
            "name": rv["name"], "division": rv.get("division"), 
            "hand": rv.get("hand"),
            "is_orchestrator": rv.get("is_orchestrator", False),
            "does": rv.get("description", ""),
            "resources": {k: res.get(k, []) for k in rres.RESOURCE_KINDS},
        })
        for kind, names in res.items():
            for n in names:
                consumers.setdefault((kind, n), []).append(rv["name"])
                (c_direct if (kind, n) in direct else c_inherit).setdefault((kind, n), []).append(rv["name"])

    # ── Resource view, reverse dependencies (consumers), and health badges ───
    res_views = []
    for x in resources:
        name, kind = x.get("name"), x.get("kind")
        cons = sorted(consumers.get((kind, name), []))
        does = (x.get("description") or "").strip()   # the output key `does` is a legacy webui contract
        health = []
        # orphan: a bindable kind consumed by no role
        if kind in ("skill", "cc-plugin") and not cons:
            health.append("orphan")
        if not does:
            health.append("no_desc")
        meta = x.get("metadata") or {}
        res_views.append({
            "name": name, "kind": kind, "labels": x.get("labels") or {}, "does": does,
            "license": x.get("license"), "source": meta.get("source"), "note": meta.get("note"),
            "category": x.get("category"), "endpoint": x.get("endpoint"),
            "consumers": cons, "consumer_count": len(cons), "health": health,
            "consumers_direct": sorted(c_direct.get((kind, name), [])),       # from a role's direct bind
            "consumers_inherited": sorted(c_inherit.get((kind, name), [])),   # inherited from group bindings
        })

    # identical descriptions flag a potential duplicate
    by_desc = {}
    for rv in res_views:
        if rv["does"]:
            by_desc.setdefault(rv["does"], []).append(rv["name"])
    dup = {n for v in by_desc.values() if len(v) > 1 for n in v}
    for rv in res_views:
        if rv["name"] in dup:
            rv["health"].append("dup_desc")

    from collections import Counter
    kinds = Counter(rv["kind"] for rv in res_views)

    # ── Checkup/governance: static signals only; usage needs a live board ────
    THIN = 28
    role_names = {rv["name"] for rv in role_views}
    res_names = {rv["name"] for rv in res_views}
    thin_roles = [{"name": rv["name"], "len": len(rv["does"])} for rv in role_views
                  if rv["hand"] != "hermes" and 0 < len(rv["does"]) < THIN]
    health = {
        "orphans": [rv["name"] for rv in res_views if "orphan" in rv["health"]],
        "no_desc": [rv["name"] for rv in res_views if "no_desc" in rv["health"]],
        "dup_desc": sorted(dup),
        "thin_roles": thin_roles,
    }

    # ── Curated planes and lifecycle, with an existence check ────────────────
    PLANES = [
        ("咨询 consult", "team-consult", "直接说话 / /do", "推荐 profile/架构/缺口(只读,必要时并进 /do)"),
        ("议事 discuss", "team-discuss", "/do <一句话>", "把议题当成一种活来表达,召集多角色辩论并收敛 memo"),
        ("装备 equip", None, "/do 或 /next", "把要补的 skill/mcp/plugin 溶进当前流程一并确认"),
        ("编排 orchestrate", "cto", "/do <一句话>", "拆图派活(kanban-orchestrator 能力),但不再让人先学子命令树"),
        ("治理 team-ops", "team-builder", "team-builder chat", "管团队全生命链路(读写超集)"),
    ]
    planes = [{"plane": p, "profile": prof, "profile_exists": (prof in role_names) if prof else None,
               "entry": entry, "does": does} for (p, prof, entry, does) in PLANES]
    LIFECYCLE = [("1 澄清需求", None), ("2 搜内部", None), ("3 搜外部", "oc-discover"),
                 ("4 评估", "oss-health"), ("5 写/取", "skill-creator"), ("6 vet", "vet"),
                 ("7 装/部署", None), ("8 验证", "promptfoo"), ("9 维护/下线", None)]
    lifecycle = [{"station": s, "tool": t, "tool_exists": (t in res_names) if t else None}
                 for (s, t) in LIFECYCLE]

    # ── Candidate skills, self-learned and awaiting promote ──────────────────
    candidates = _candidates(res_names)
    # ── Team-optimization suggestions, the counterpart to candidate skills ───
    suggestions = _suggestions()
    # ── The unified resource draft queue ──────────────────────────────────
    drafts = _drafts()

    stats = {
        "resources": len(res_views), "roles": len(role_views),
        "by_kind": dict(kinds), "marketplaces": len(marketplaces),
        "orphans": len(health["orphans"]), "no_desc": len(health["no_desc"]),
        "thin_roles": len(thin_roles), "pending_promote": len(candidates),
        "pending_suggestions": len(suggestions), "pending_drafts": len(drafts),
    }
    return {
        "schema": "portal/v1", "team": roster.get("team", "team"),
        "stats": stats, "resources": res_views, "roles": role_views,
        "marketplaces": marketplaces, "health": health,
        "planes": planes, "lifecycle": lifecycle, "candidates": candidates, "drafts": drafts,
        "suggestions": suggestions,
    }


def main():
    out = build()
    gen = os.path.join(TEAM, ".gen")
    os.makedirs(gen, exist_ok=True)
    path = os.path.join(gen, "portal.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    s = out["stats"]
    print(f"✓ wrote {os.path.relpath(path, TEAM)} — {s['resources']} resources "
          f"({s['by_kind']}) · {s['roles']} roles · {s['orphans']} orphans · {s['no_desc']} no-desc")


if __name__ == "__main__":
    main()
