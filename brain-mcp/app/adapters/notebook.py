"""brain-mcp · projection/adapters/notebook -- a read-only adapter over the knowledge
base.

Source of truth: the notebook (a plain-md knowledge base), read through
`brain-mcp/domains/notebook/`.

Same rule as memory: only `list_()` is ever called, never `read()`. The snapshot carries
only the index, never body content.
"""
import os

import _repo
import egress as W


def _tools():
    _repo.ensure_brain_mcp()
    import notebook_tools as N
    return N


def index(limit=100):
    """The knowledge base index. Source-missing is not the same as source-empty: if the directory doesn't exist, this raises, and probe marks it ok:false (same as memory)."""
    N = _tools()
    res = N.list_(limit=limit) or {}
    root = res.get("root")
    if root and not os.path.isdir(root):
        raise FileNotFoundError(f"notebook 目录不存在:{root}")
    return W.index(res.get("files") or [], limit=limit)
