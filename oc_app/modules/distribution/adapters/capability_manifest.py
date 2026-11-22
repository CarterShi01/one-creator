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
        "operations": sorted(operations, key=lambda item: item["ref"]),
        # Contexture resources are opened through ``contexture_open``; their
        # logical descriptors live with Roles, not a second MCP resource plane.
        "resources": [],
    }
    source_revision = _digest({key: value for key, value in body.items() if key != "compatibility"})
    body["source_revision"] = source_revision
    return {**body, "content_digest": _digest(body)}


__all__ = ["build", "operation_ref"]
