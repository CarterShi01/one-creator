"""brain-mcp · projection/adapters/team — team 只读适配器(FIELD-MAP §1.8)。

真相源:`team/core/*.yaml`,经 `brain-mcp/native/team/team_tools.py` 读。

**只出索引**(角色名/花名册条目),不出 skill 正文、不出 prompt。
面板要改 team 是靠写【意图】到 bus 的 cockpit 分支,由私域校验后经 team yaml 既有写入路径应用
(ADR 0063 裁决 D),不是靠先把正文显示出来。
"""
import _repo
import egress as W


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
