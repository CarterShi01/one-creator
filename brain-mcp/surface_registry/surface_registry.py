"""One registration graph projected to FastMCP and Client Manifest.

Existing capability modules keep their ``register(mcp)`` API. ``RegistryMCP``
is the compatibility registrar: every tool/resource declaration becomes a typed
registry entry and is projected to the real FastMCP instance.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _digest(value: object) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value)).hexdigest()


def _kebab(value: str) -> str:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", value)
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return value or "unnamed"


def _module_owner(module: str, wire_name: str) -> str:
    leaf = (module or "").split(".")[-1]
    for suffix in ("_resources_api", "_resource_api", "_tools", "_api", "_read"):
        if leaf.endswith(suffix):
            leaf = leaf[:-len(suffix)]
            break
    return _kebab(leaf or wire_name.split("_", 1)[0])


@dataclass(frozen=True)
class SurfaceEntry:
    ref: str
    primitive: str
    source: str
    wire_name: str | None = None
    uri_template: str | None = None
    input_schema: Mapping[str, object] = field(default_factory=dict)
    result_schema: Mapping[str, object] = field(default_factory=dict)
    media_type: str | None = None
    risk: str = "read-only"
    approval: str = "none"

    def __post_init__(self) -> None:
        if self.primitive not in ("tool", "resource", "resource-template"):
            raise ValueError(f"unknown MCP primitive: {self.primitive}")
        if self.primitive == "tool" and not self.wire_name:
            raise ValueError("tool entry requires wire_name")
        if self.primitive != "tool" and not self.uri_template:
            raise ValueError("resource entry requires uri_template")
        if not re.fullmatch(r"[a-z][a-z0-9-]*://[^?#]+", self.ref):
            raise ValueError(f"invalid logical ref: {self.ref}")
        object.__setattr__(self, "input_schema", dict(self.input_schema))
        object.__setattr__(self, "result_schema", dict(self.result_schema))


class LogicalBindingResolver:
    """Resolve live wire declarations against the additive Domain catalog."""

    def __init__(self, catalog_path: Path | None = None):
        if catalog_path is None:
            brain = Path(__file__).resolve().parents[1]
            catalog_path = brain.parent / ".gen" / "domain-surfaces.v2.json"
        self.catalog_path = catalog_path
        self.operations: dict[str, dict[str, object]] = {}
        self.resources: dict[str, dict[str, object]] = {}
        if catalog_path.is_file():
            document = json.loads(catalog_path.read_text(encoding="utf-8"))
            if document.get("schema") != "oc.domain-surface-catalog/2":
                raise ValueError("unsupported DomainSurface catalog")
            for domain in document.get("domains") or ():
                for item in domain.get("operations") or ():
                    name = str(item.get("source_name") or "")
                    if name and name not in self.operations:
                        self.operations[name] = item
                for item in domain.get("resources") or ():
                    uri = str(item.get("uri_template") or "")
                    if uri:
                        self.resources[uri] = item
            self.source_revision = str(document.get("content_digest") or "")
        else:
            self.source_revision = ""

    def tool(self, name: str, module: str) -> tuple[str, str, str]:
        item = self.operations.get(name)
        if item:
            return (str(item["ref"]), str(item.get("risk") or "read-only"),
                    str(item.get("approval") or "none"))
        owner = _module_owner(module, name)
        return (f"application://{owner}/operation/{_kebab(name)}",
                "controlled-write", "runtime-policy")

    def resource(self, uri: str, module: str, name: str) -> str:
        item = self.resources.get(uri)
        if item:
            return str(item["ref"])
        owner = _module_owner(module, name)
        return f"application://{owner}/resource/{_kebab(uri)}"


class SurfaceRegistry:
    def __init__(self, *, principal: str = "", role: str = "",
                 resolver: LogicalBindingResolver | None = None):
        self.principal = principal
        self.role = role
        self.resolver = resolver or LogicalBindingResolver()
        self._entries: list[SurfaceEntry] = []
        self._keys: set[tuple[str, str]] = set()

    @property
    def entries(self) -> tuple[SurfaceEntry, ...]:
        return tuple(self._entries)

    @property
    def tool_names(self) -> frozenset[str]:
        return frozenset(entry.wire_name for entry in self._entries
                         if entry.primitive == "tool" and entry.wire_name)

    def add(self, entry: SurfaceEntry) -> SurfaceEntry:
        key = (entry.primitive, entry.wire_name or entry.uri_template or "")
        if key in self._keys:
            raise ValueError(f"duplicate MCP surface binding: {key}")
        if any(existing.ref == entry.ref and existing.primitive == entry.primitive
               for existing in self._entries):
            raise ValueError(f"duplicate logical surface ref: {entry.ref}")
        self._keys.add(key)
        self._entries.append(entry)
        return entry

    def validate(self, *, expected_tools: set[str] | frozenset[str] | None = None) -> None:
        if expected_tools is not None and self.tool_names != frozenset(expected_tools):
            missing = sorted(set(expected_tools) - set(self.tool_names))
            extra = sorted(set(self.tool_names) - set(expected_tools))
            raise ValueError(f"registry/wire mismatch missing={missing} extra={extra}")


def _tool_from_manager(mcp: object, name: str):
    manager = getattr(mcp, "_tool_manager", None)
    tools = getattr(manager, "_tools", {}) if manager is not None else {}
    return tools.get(name) if isinstance(tools, dict) else None


def _resource_from_manager(mcp: object, uri: str):
    manager = getattr(mcp, "_resource_manager", None)
    if manager is None:
        return None, "resource-template" if "{" in uri else "resource"
    templates = getattr(manager, "_templates", {})
    resources = getattr(manager, "_resources", {})
    if isinstance(templates, dict) and uri in templates:
        return templates[uri], "resource-template"
    if isinstance(resources, dict) and uri in resources:
        return resources[uri], "resource"
    return None, "resource-template" if "{" in uri else "resource"


def _fallback_schema(fn) -> dict[str, object]:
    properties: dict[str, object] = {}
    required = []
    for name, parameter in inspect.signature(fn).parameters.items():
        if name in ("self", "cls", "ctx"):
            continue
        annotation = parameter.annotation
        kind = {str: "string", int: "integer", float: "number", bool: "boolean",
                dict: "object", list: "array"}.get(annotation, "string")
        properties[name] = {"type": kind}
        if parameter.default is inspect.Parameter.empty:
            required.append(name)
    out: dict[str, object] = {"type": "object", "properties": properties}
    if required:
        out["required"] = required
    return out


class RegistryMCP:
    """FastMCP-compatible facade that makes Registry the registration seam."""

    def __init__(self, mcp: object, registry: SurfaceRegistry):
        self._mcp = mcp
        self.registry = registry

    def tool(self, *args, **kwargs):
        project = self._mcp.tool(*args, **kwargs)

        def decorate(fn):
            registered = project(fn)
            name = str(kwargs.get("name") or fn.__name__)
            tool = _tool_from_manager(self._mcp, name)
            input_schema = getattr(tool, "parameters", None) or _fallback_schema(fn)
            metadata = getattr(tool, "fn_metadata", None)
            result_schema = getattr(metadata, "output_schema", None) or {}
            ref, risk, approval = self.registry.resolver.tool(name, fn.__module__)
            self.registry.add(SurfaceEntry(
                ref=ref, primitive="tool", source=fn.__module__, wire_name=name,
                input_schema=input_schema, result_schema=result_schema,
                risk=risk, approval=approval,
            ))
            return registered
        return decorate

    def resource(self, uri: str, *args, **kwargs):
        project = self._mcp.resource(uri, *args, **kwargs)

        def decorate(fn):
            registered = project(fn)
            resource, primitive = _resource_from_manager(self._mcp, uri)
            input_schema = getattr(resource, "parameters", None) or _fallback_schema(fn)
            media_type = (getattr(resource, "mime_type", None)
                          or kwargs.get("mime_type") or "text/plain")
            ref = self.registry.resolver.resource(uri, fn.__module__, fn.__name__)
            self.registry.add(SurfaceEntry(
                ref=ref, primitive=primitive, source=fn.__module__,
                uri_template=uri, input_schema=input_schema,
                media_type=str(media_type),
            ))
            return registered
        return decorate

    def __getattr__(self, name: str) -> Any:
        return getattr(self._mcp, name)


__all__ = [
    "LogicalBindingResolver", "RegistryMCP", "SurfaceEntry", "SurfaceRegistry",
    "_digest",
]
