"""brain-mcp · projection/adapters/team — read-only adapter over team data.

Source of truth: `team/core/*.yaml`, read through
`brain-mcp/domains/team/team_tools.py`.

Outputs a shallow roster plus the four declared lenses of
`team/.gen/views/portal.json`. Responsibilities, resource inventories, and
resolved bindings belong to the Team declaration; prompts, notes,
candidates, suggestions, conversations, and credentials never leave it.
"""
import json
import os
import tempfile

import _repo
import egress as W


_PORTAL = os.path.join(_repo.REPO, "team", ".gen", "portal.json")


def _tools():
    _repo.ensure_brain_mcp()
    import team_tools as T
    return T


def roster():
    """Roster index: role names plus their queryable shallow fields."""
    T = _tools()
    try:
        rows = T.roster_query()
    except Exception:
        rows = T.roster_role_names()
    if isinstance(rows, dict):
        rows = rows.get("roles") or rows.get("roster") or []
    return W.index(rows)


def role_names():
    T = _tools()
    names = T.roster_role_names()
    if isinstance(names, dict):
        names = names.get("roles") or []
    return [str(n)[:200] for n in (names or [])]


def portal():
    """The four-lens resource portal. A missing build artifact is a Team-source failure, not something to fall back to a shallow count for."""
    path = os.environ.get("OC_TEAM_PORTAL", _PORTAL)
    if not os.path.isfile(path):
        raise RuntimeError("team/.gen/views/portal.json 不存在 —— 先运行 team/views/gen_portal.py")
    with open(path, encoding="utf-8") as stream:
        return W.team_portal(json.load(stream))


def view():
    """Atomic Team projection: roster and portal must both succeed together."""
    return {"roster": roster(), "portal": portal()}


def selftest():
    """Portal construction and missing-artifact behavior. Doesn't depend on whether the workspace `.gen` directory actually exists."""
    fixture = {
        "stats": {"roles": 1, "resources": 1, "by_kind": {"skill": 1}},
        "roles": [{"name": "dev", "division": "engineering", "hand": "claude-code",
                   "does": "实现", "resources": {"skill": ["coding"]}}],
        "resources": [{"name": "coding", "kind": "skill", "consumers": ["dev"]}],
        "health": {"orphans": [], "thin_roles": [], "no_desc": [], "dup_desc": []},
        "suggestions": [{"body": "绝不出境"}],
    }
    handle, path = tempfile.mkstemp(prefix="oc-team-portal-", suffix=".json")
    os.close(handle)
    old = os.environ.get("OC_TEAM_PORTAL")
    try:
        with open(path, "w", encoding="utf-8") as stream:
            json.dump(fixture, stream, ensure_ascii=False)
        os.environ["OC_TEAM_PORTAL"] = path
        out = portal()
        assert set(out) == set(W.TEAM_PORTAL_KEYS)
        assert out["roles"][0]["name"] == "dev"
        assert "suggestions" not in out

        os.environ["OC_TEAM_PORTAL"] = path + ".missing"
        try:
            portal()
        except RuntimeError:
            pass
        else:
            raise AssertionError("portal 缺失必须失败,不许回退浅层 roster")
        return True
    finally:
        if old is None:
            os.environ.pop("OC_TEAM_PORTAL", None)
        else:
            os.environ["OC_TEAM_PORTAL"] = old
        try:
            os.unlink(path)
        except OSError:
            pass
