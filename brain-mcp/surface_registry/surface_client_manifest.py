"""McpClientManifest projection from SurfaceRegistry."""
from __future__ import annotations

from surface_registry import SurfaceRegistry, _digest


def _connector_projection() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Project Team MCP resources into deployable bindings, never secret values."""
    try:
        import _repo
        team_api = _repo.team_public_api()
    except Exception:
        return [], []
    servers = []
    connectors = []
    operation_bindings: dict[str, list[dict[str, str]]] = {}
    for role in team_api.role_views():
        for connector, allow in (role.get("mcp_grants") or {}).items():
            for wire_name in allow or ():
                operation_bindings.setdefault(str(connector), []).append({
                    "ref": team_api.connector_operation_ref(
                        str(connector), str(wire_name)),
                    "wire_name": str(wire_name),
                    "primitive": "tool",
                })
    for item in team_api.resources():
        labels = item.get("labels") or {}
        if (labels.get("kind") or item.get("kind")) != "mcp":
            continue
        name = str(item["name"])
        logical_ref = f"team://resource/{name.replace('/', '-')}"
        server_ref = f"mcp-server://team/{name.replace('/', '-')}"
        mcp = item.get("mcp") or item
        transport = str(mcp.get("transport") or "stdio")
        endpoint = str(mcp.get("endpoint") or "")
        identity = str(mcp.get("identity") or "none")
        secret_refs = [] if identity in ("", "none", "tailnet") else [f"identity://{identity}"]
        server = {"ref": server_ref, "protocol": "mcp", "transports": [transport],
                  "endpoint_template": endpoint,
                  "auth": {"methods": [identity], "secret_refs": secret_refs}}
        servers.append(server)
        operations = {entry["ref"]: entry
                      for entry in operation_bindings.get(name, ())}
        connectors.append({"ref": logical_ref, "server": server_ref,
                           "description": str(item.get("description") or ""),
                           "operations": [operations[key] for key in sorted(operations)]})
    return (sorted(servers, key=lambda item: item["ref"]),
            sorted(connectors, key=lambda item: item["ref"]))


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
    connector_servers, connectors = _connector_projection()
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
        }, *connector_servers],
        "connectors": connectors,
        "operations": operations,
        "resources": resources,
    }
    return {**body, "content_digest": _digest(body)}


__all__ = ["build_client_manifest"]
