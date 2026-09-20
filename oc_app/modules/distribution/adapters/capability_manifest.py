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


def _connector_operation_ref(connector: str, wire_name: str) -> str:
    def segment(value: str) -> str:
        return str(value).strip().lower().replace("_", "-").replace("/", "-")

    if not connector or not wire_name or any(char in wire_name for char in "*?["):
        raise ValueError(f"connector operation must be an exact name: {connector}:{wire_name}")
    return f"connector://{segment(connector)}/operation/{segment(wire_name)}"


def _connector_projection(team_api) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Project Team-owned external MCP bindings without exposing secrets."""
    servers: list[dict[str, object]] = []
    connectors: list[dict[str, object]] = []
    grants: dict[str, dict[str, dict[str, str]]] = {}
    for role in team_api.list_roster()["roles"]:
        for connector, names in (role.get("mcp_grants") or {}).items():
            exact = grants.setdefault(str(connector), {})
            for name in names or ():
                ref = _connector_operation_ref(str(connector), str(name))
                exact[ref] = {"ref": ref, "wire_name": str(name), "primitive": "tool"}
    for item in team_api.list_resources()["resources"]:
        labels = item.get("labels") or {}
        if (labels.get("kind") or item.get("kind")) != "mcp":
            continue
        name = str(item["name"])
        safe_name = name.replace("/", "-")
        mcp = item.get("mcp") or item
        identity = str(mcp.get("identity") or "none")
        servers.append({
            "ref": f"mcp-server://team/{safe_name}", "protocol": "mcp",
            "transports": [str(mcp.get("transport") or "stdio")],
            "endpoint_template": str(mcp.get("endpoint") or ""),
            "auth": {"methods": [identity], "secret_refs": [] if identity in ("", "none", "tailnet")
                     else [f"identity://{identity}"]},
        })
        connectors.append({
            "ref": f"team://resource/{safe_name}", "server": f"mcp-server://team/{safe_name}",
            "description": str(item.get("description") or ""),
            "operations": [grants.get(name, {})[ref] for ref in sorted(grants.get(name, {}))],
        })
    return sorted(servers, key=lambda item: item["ref"]), sorted(connectors, key=lambda item: item["ref"])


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
    connector_servers, connectors = _connector_projection(compiled.index.channels.team_api)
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
        }, *connector_servers],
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
