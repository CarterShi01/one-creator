"""brain-mcp · projection/adapters/team — team 只读适配器(FIELD-MAP §1.8)。

真相源:`team/core/*.yaml`,经 `brain-mcp/domains/team/team_tools.py` 读。

输出浅层 roster + `team/.gen/portal.json` 的四个已声明镜头。职责、资源清单和 resolve 后的
绑定关系属于 Team 声明;prompt / note / candidates / suggestions / 对话 / 凭据不出境。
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
    """花名册索引:角色名 + 可查询到的浅层字段。"""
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
    """资源门户四镜头。生成物缺失是 Team 源失败,不回退成浅层计数。"""
    path = os.environ.get("OC_TEAM_PORTAL", _PORTAL)
    if not os.path.isfile(path):
        raise RuntimeError("team/.gen/portal.json 不存在 —— 先运行 team materialize portal generator")
    with open(path, encoding="utf-8") as stream:
        return W.team_portal(json.load(stream))


def view():
    """Team 原子投影:roster 与 portal 必须一起成功。"""
    return {"roster": roster(), "portal": portal()}


def selftest():
    """Portal 构造与缺失行为。测试不依赖工作区 `.gen` 是否存在。"""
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
