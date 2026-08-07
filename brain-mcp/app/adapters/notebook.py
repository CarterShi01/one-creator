"""brain-mcp · projection/adapters/notebook — 知识库只读适配器(FIELD-MAP §1.6)。

真相源:notebook(plain-md 知识库),经 `brain-mcp/domains/notebook/` 读。

⚠ 同 memory:**只调 `list_()`,不调 `read()`**。快照只带索引,不带正文。
"""
import os

import _repo
import egress as W


def _tools():
    _repo.ensure_brain_mcp()
    import notebook_tools as N
    return N


def index(limit=100):
    """知识库索引。**源不在 ≠ 源为空**:目录不存在就抛,由 probe 标 `ok:false`(同 memory)。"""
    N = _tools()
    res = N.list_(limit=limit) or {}
    root = res.get("root")
    if root and not os.path.isdir(root):
        raise FileNotFoundError(f"notebook 目录不存在:{root}")
    return W.index(res.get("files") or [], limit=limit)
