#!/usr/bin/env python3
"""Vendor-free SurfaceRegistry and Client Manifest contract tests."""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: E402,F401

from surface_registry import RegistryMCP, SurfaceRegistry  # noqa: E402
from surface_client_manifest import build_client_manifest  # noqa: E402


class _Tool:
    def __init__(self):
        self.parameters = {"type": "object", "properties": {"value": {"type": "string"}},
                           "required": ["value"]}
        self.fn_metadata = type("Metadata", (), {"output_schema": {"type": "object"}})()


class _Resource:
    parameters = {"type": "object", "properties": {"project": {"type": "string"}}}
    mime_type = "application/json"


class _Manager:
    def __init__(self):
        self._tools = {}
        self._templates = {}
        self._resources = {}


class FakeMCP:
    def __init__(self):
        self._tool_manager = _Manager()
        self._resource_manager = _Manager()

    def tool(self, *args, **kwargs):
        def decorate(fn):
            self._tool_manager._tools[kwargs.get("name") or fn.__name__] = _Tool()
            return fn
        return decorate

    def resource(self, uri, *args, **kwargs):
        def decorate(fn):
            self._resource_manager._templates[uri] = _Resource()
            return fn
        return decorate


def chk(label, cond, detail=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else f" | {detail!r}"))
    if not cond:
        raise AssertionError(label)


def main():
    registry = SurfaceRegistry(principal="founder", role="cockpit")
    mcp = RegistryMCP(FakeMCP(), registry)

    @mcp.tool()
    def project_upsert(value: str) -> dict:
        return {"value": value}

    @mcp.tool()
    def work_next(value: str) -> dict:
        return {"value": value}

    @mcp.resource("project://{project}")
    def project_resource(project: str):
        return project

    registry.validate(expected_tools={"project_upsert", "work_next"})
    manifest = build_client_manifest(registry)
    chk("manifest schema", manifest["schema"] == "oc.mcp-client-manifest/1")
    refs = {item["wire_name"]: item["ref"] for item in manifest["operations"]}
    chk("Domain operation resolves through DomainSurface",
        refs["project_upsert"] == "domain://project/operation/upsert", refs)
    chk("application operation receives a stable fallback ref",
        refs["work_next"].startswith("application://"), refs)
    chk("Domain resource resolves by URI",
        manifest["resources"][0]["ref"] == "domain://project/resource/project-project")
    chk("manifest contains no secret value", "token=" not in json.dumps(manifest).lower())
    connector_refs = {item["ref"] for item in manifest["connectors"]}
    chk("Team MCP connectors are projected", "team://resource/brain-mcp" in connector_refs,
        sorted(connector_refs))
    chk("deterministic manifest",
        manifest["content_digest"] == build_client_manifest(registry)["content_digest"])
    try:
        registry.add(registry.entries[0])
    except ValueError:
        print("  ✓ duplicate wire/ref fails closed")
    else:
        raise AssertionError("duplicate entry accepted")
    print("SurfaceRegistry selftest: all green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
