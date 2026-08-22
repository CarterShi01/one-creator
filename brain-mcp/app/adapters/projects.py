"""Read-only adapter for project registry snapshots.

Exposes project index, areas, and goals (metadata only, never content).
See docs/design/1-storage/repos-and-homes.md.
"""
import json
import os

import _repo
import egress as W


def _registry():
    _repo.ensure_brain_mcp()
    import projects_registry as P
    if not hasattr(P, "list_all"):
        raise RuntimeError("projects_registry.list_all not found: upstream API changed")
    return P


def index():
    """All projects' identity records. May be empty before projects are materialized."""
    P = _registry()
    return [W.project_record(r) for r in P.list_all()]


# Domain-owned derived views: normalized once, read-only.
_PROJECT_GEN = os.path.join(_repo.REPO, ".gen", "oc-app-project-declarations.v1.json")
_GOAL_GEN = os.path.join(
    _repo.REPO, ".gen", "oc-app-goal-declarations.v1.json")


def _gen(path, command):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def areas():
    """Attention quota declarations. Missing key is error, not empty array."""
    d = _gen(_GOAL_GEN, "oc_app/domains/goal/ops/generate_declaration_view.py")
    if d is None:
        raise RuntimeError(f"{_GOAL_GEN} missing: run oc_app/domains/goal/ops/generate_declaration_view.py first")
    if "areas" not in d:
        raise RuntimeError("areas key missing from view: domain layer not yet live")
    return [W.area_record(a) for a in (d.get("areas") or [])]


def goals():
    """Goal declarations. Missing key is error (layer not live), not empty array (zero goals)."""
    d = _gen(_GOAL_GEN, "oc_app/domains/goal/ops/generate_declaration_view.py")
    if d is None:
        raise RuntimeError(f"{_GOAL_GEN} missing: run oc_app/domains/goal/ops/generate_declaration_view.py first")
    if "goals" not in d:
        raise RuntimeError("goals key missing from view: goal layer not yet live")
    return [W.goal_record(g) for g in (d.get("goals") or [])]


def project_attention():
    """Projects' attention chain membership: {slug: {area, goals}}.

    Reads declarative layer, distinct from registry (physical materialization).
    """
    d = _gen(_PROJECT_GEN, "oc_app/domains/project/ops/generate_declaration_view.py") or {}
    return {p["slug"]: {"area": p.get("area") or None,
                        "goals": list(p.get("goals") or []),
                        "status": p.get("status") or "active"}
            for p in (d.get("projects") or []) if p.get("slug")}


def selftest():
    """Contract test: verify projects_registry.list_all signature and shape."""
    P = _registry()
    rows = P.list_all()
    assert isinstance(rows, list), "list_all must return list"

    out = index()
    assert all(set(r) <= set(W.PROJECT_KEYS) for r in out), "unexpected fields outside whitelist"
    assert all("slug" in r for r in out), "slug field missing"

    # Structural whitelist: content/path fields must never leak.
    dirty = {"slug": "x", "board": "x", "substrate": "t2", "memory": "CONTENT_NOT_EXPORTED",
             "local_workdir": "/home/PRIVATE_PATH", "git_remote": "git@CREDENTIAL",
             "note": "PRIVATE_METADATA"}
    picked = W.project_record(dirty)
    assert "memory" not in picked and "local_workdir" not in picked and "git_remote" not in picked, \
        "Content/paths must not leak from snapshot"
    assert "note" not in picked, "Private metadata must never leak (exposure: private)"

    # description is exposure-gated: private hides it, public exposes it.
    priv = W.project_record({"slug": "p", "description": "private project metadata"})
    assert priv["exposure"] == "private" and "description" not in priv, \
        "private project description must not leak"
    pub = W.project_record({"slug": "p", "exposure": "public",
                            "description": "public project\n  description"})
    assert pub.get("description") == "public project description", \
        f"public project must expose normalized description; got {pub.get('description')!r}"

    # Areas/goals: definition metadata exposed; budget on areas only.
    a = W.area_record({"slug": "venture", "title": "launch", "budget": 50,
                       "status": "active", "objects": ["Signal"],
                       "why": "why do this\n  if public", "standard": "what is healthy"})
    assert set(a) <= set(W.AREA_KEYS), f"unexpected fields outside AREA_KEYS: {set(a) - set(W.AREA_KEYS)}"
    assert a.get("why") == "why do this if public" and a.get("standard") == "what is healthy", \
        "area why/standard must be exposed as definition metadata"
    g = W.goal_record({"slug": "g", "title": "t", "area": "venture", "budget": 99,
                       "why": "this quarter why", "success": ["get\n real result"]})
    assert set(g) <= set(W.GOAL_KEYS), f"unexpected fields outside GOAL_KEYS: {set(g) - set(W.GOAL_KEYS)}"
    assert g.get("why") == "this quarter why" and g.get("success") == ["get real result"], \
        "goal why/success must be exposed as definition metadata"
    assert "budget" not in g, "budget lives on areas only, not goals"
    assert g.get("area") == "venture", "goal must reference area (single-valued membership)"

    for bad, label in (
        ({"slug": "a", "title": "a", "budget": 1, "status": "active"}, "Area"),
        ({"slug": "g", "title": "g", "area": "venture", "status": "active"}, "Goal"),
    ):
        try:
            W.area_record(bad) if label == "Area" else W.goal_record(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label} definition missing required field: must fail")
    return True
