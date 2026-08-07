"""brain-mcp · projection/adapters/memory — 记忆只读适配器(FIELD-MAP §1.8)。

真相源:**项目**记忆,经 `brain-mcp/domains/memory/memory_tools.py` 读。

⚠ **只调 `list_()`,绝不调 `read()`/`search()`。** 快照是 metadata-only(ADR 0062):
**记忆正文永不进快照**。这里只出索引(名字/路径/时间)。

⚠ **只出项目维度,不出 profile 维度**(线 B 简报 §2 更正):`memory_tools.list_()` 还会返回
`global`(`MEMORY.md`/`USER.md`/`global-notes.md` 的文件名+字节数)——那是策展快照,不在本线范围,
本模块**不取用它**,只投影 `projects`。

这解掉一个表面上的矛盾:ADR 0063 说面板可以改 memory,而 0062 说快照不许带记忆正文——
两者并存的方式是「**快照给索引,编辑走意图**」:你在面板上提交的是一条写意图(含新内容),
私域校验后经既有写入路径应用;面板从不需要先把旧正文拉到公网。
"""
import os

import _repo
import egress as W


def _tools():
    _repo.ensure_brain_mcp()
    import memory_tools as M
    return M


def index(slug=None):
    """记忆索引——**只有名字与大小,没有正文**。

    ⚠ **源不在 ≠ 源为空**:记忆根不存在(本机无 hermes-home)时**抛错**,
    让 probe 标 `ok:false`,而不是安静地返回空列表。
    安静的空 = "以为在感知、其实探头死了"(ADR 0059 `gateway_scrape` 死件的同型)。
    """
    M = _tools()
    res = M.list_(slug=slug) or {}
    root = res.get("root")
    if root and not os.path.isdir(root):
        raise FileNotFoundError(f"记忆根不存在:{root}")
    items = list(res.get("projects") or [])
    return W.index(items)
