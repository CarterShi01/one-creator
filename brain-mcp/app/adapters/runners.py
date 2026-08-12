"""Cockpit adapter for principal-scoped Runner Node presence."""
import os
import _repo


def nodes(principal=None, limit=100):
    _repo.ensure_brain_mcp()
    import runner_node as R
    owner = str(principal or os.environ.get("OC_MCP_PRINCIPAL") or "founder")
    return R.list_nodes(owner, limit=limit)
