"""Cockpit adapter for principal-scoped seat presence.

Reads through the Activity domain, which owns presence. The shape stays the one
the snapshot contract already publishes (`runner_id`, `online`) — this adapter
feeds an existing panel section, and changing its field names would be a contract
break dressed up as a refactor. The richer projection reaches the cockpit through
its own section instead.
"""
import os
import _repo


def nodes(principal=None, limit=100):
    _repo.ensure_brain_mcp()
    import activity_runtime as A
    owner = str(principal or os.environ.get("OC_MCP_PRINCIPAL") or "founder")
    return A.list_nodes(owner, limit=limit)
