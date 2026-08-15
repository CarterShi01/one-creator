"""McpClientManifest projection from SurfaceRegistry."""
from __future__ import annotations

from surface_registry import SurfaceRegistry, _digest


def build_client_manifest(registry: SurfaceRegistry) -> dict[str, object]:
    operations = []
    resources = []
    for entry in sorted(registry.entries,
                        key=lambda item: (item.primitive, item.wire_name or item.uri_template or "")):
        if entry.primitive == "tool":
            operations.append({
                "ref": entry.ref,
                "server": "mcp-server://brain",
                "primitive": "tool",
                "wire_name": entry.wire_name,
                "input_schema": dict(entry.input_schema),
                "input_schema_digest": _digest(entry.input_schema),
                "result_schema": dict(entry.result_schema),
                "result_schema_digest": _digest(entry.result_schema),
                "risk": entry.risk,
                "approval": entry.approval,
            })
        else:
            resources.append({
                "ref": entry.ref,
                "server": "mcp-server://brain",
                "primitive": entry.primitive,
                "uri_template": entry.uri_template,
                "input_schema": dict(entry.input_schema),
                "input_schema_digest": _digest(entry.input_schema),
                "media_type": entry.media_type,
            })
    body = {
        "schema": "oc.mcp-client-manifest/1",
        "source_revision": registry.resolver.source_revision or "runtime",
        "compatibility": {"min_reader": 1, "max_reader": 1},
        "surface": {"principal": registry.principal, "role": registry.role},
        "servers": [{
            "ref": "mcp-server://brain",
            "protocol": "mcp",
            "transports": ["streamable-http", "stdio"],
            "endpoint_template": "${OC_BRAIN}/mcp",
            "auth": {"methods": ["bearer", "private-network"],
                     "secret_refs": ["env://OC_TOKEN"]},
        }],
        "operations": operations,
        "resources": resources,
    }
    return {**body, "content_digest": _digest(body)}


__all__ = ["build_client_manifest"]
