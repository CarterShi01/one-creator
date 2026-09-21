"""Distribution projection for the native OC App capability surface.

Contexture deliberately exposes a fixed MCP gateway, not one wire tool per
business operation.  This module projects the compiled application graph into
Distribution's logical capability manifest without recreating a Brain-style
business gateway.  A logical operation records its Contexture ref and the one
of the two invocation doors it requires; agents discover/open the Role before
invoking it.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from typing import Any
from unittest.mock import patch

from contexture.server.application import compile_application

from oc_app.app import app


def _digest(value: object) -> str:
    body = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(body).hexdigest()


def operation_ref(contexture_ref: str) -> str:
    return f"oc-app://tool/{contexture_ref}"


def _connector_projection(index) -> list[dict[str, object]]:
    """Project bindings as OC-internal implementation equipment.

    The Hand still installs only ``mcp-server://oc-app``.  A connector points
    at the Contexture operations that proxy its binding; it never publishes a
    leaf endpoint or credential and it is never inferred from Team Resources.
    """
    from oc_app.capabilities.team.external_mcp.catalog import declared_bindings

    operations: dict[str, list[dict[str, str]]] = {}
    for ref, node in index.walk():
        binding_id = getattr(type(node), "binding_id", "")
        wire_name = (getattr(type(node), "wire_name", "")
                     or getattr(type(node), "_wire", ""))
        if binding_id and wire_name:
            operations.setdefault(str(binding_id), []).append({
                "ref": operation_ref(ref), "wire_name": str(wire_name), "primitive": "tool",
            })
    return [{
        "ref": f"team://binding/{binding.binding_id}",
        "server": "mcp-server://oc-app",
        "description": f"{binding.role_ref} via AgentGatewayChannel",
        "operations": sorted(operations.get(binding.binding_id, []), key=lambda item: item["ref"]),
        "contract_digest": binding.load_contract()["digest"],
        "route": binding.route,
    } for binding in declared_bindings()]


def build() -> dict[str, object]:
    """Return a deterministic, native-only Distribution capability manifest."""
    with tempfile.TemporaryDirectory(prefix="oc-capability-manifest-") as directory, \
            patch.dict(os.environ, {"OC_STORAGE_ROOT": directory}):
        compiled = compile_application(app)
    operations = []
    for ref, node in compiled.index.walk():
        if "/" not in ref or not hasattr(node, "read_only"):
            continue
        operations.append({
            "ref": operation_ref(ref), "contexture_ref": ref,
            "server": "mcp-server://oc-app", "primitive": "tool",
            "wire_name": "contexture_invoke_read_only" if node.read_only else "contexture_invoke",
            "read_only": bool(node.read_only),
        })
    connectors = _connector_projection(compiled.index)
    body: dict[str, Any] = {
        "schema": "oc.mcp-client-manifest/2",
        "compatibility": {"min_reader": 1, "max_reader": 1},
        "servers": [{
            "ref": "mcp-server://oc-app", "protocol": "mcp",
            "transports": ["streamable-http"], "endpoint_template": "${OC_APP_BASE_URL}",
            "auth": {"methods": ["bearer", "private-network"], "secret_refs": ["env://OC_TOKEN"]},
        }, {
            "ref": "mcp-server://oc-architecture", "protocol": "mcp",
            "transports": ["streamable-http"],
            "endpoint_template": "${OC_ARCHITECTURE_BASE_URL}",
            "auth": {"methods": ["bearer"],
                     "secret_refs": ["env://OC_ARCHITECTURE_TOKEN"]},
        }],
        "connectors": connectors,
        "operations": sorted(operations, key=lambda item: item["ref"]),
        # Contexture resources are opened through ``contexture_open``; their
        # logical descriptors live with Roles, not a second MCP resource plane.
        "resources": [],
    }
    source_revision = _digest({key: value for key, value in body.items() if key != "compatibility"})
    body["source_revision"] = source_revision
    return {**body, "content_digest": _digest(body)}


__all__ = ["build", "operation_ref"]
