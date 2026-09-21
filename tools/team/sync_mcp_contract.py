#!/usr/bin/env python3
"""Freeze one MCP tool contract and generate exact Contexture proxy Tools."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import importlib
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

import httpx2
from mcp import ClientSession
from mcp import StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from oc_app.platform.connectors.agent_gateway.contracts import contract_digest  # noqa: E402


EXTERNAL_MCP = ROOT / "oc_app/capabilities/team/external_mcp"
CONTRACTS = EXTERNAL_MCP / "contracts"
GENERATED = EXTERNAL_MCP / "generated"
def _class_name(name: str, used: set[str]) -> str:
    candidate = "".join(part[:1].upper() + part[1:] for part in re.split(r"[^A-Za-z0-9]+", name) if part)
    if not candidate or candidate[0].isdigit():
        candidate = "Mcp" + candidate
    base = candidate
    index = 2
    while candidate in used:
        candidate = f"{base}{index}"
        index += 1
    used.add(candidate)
    return candidate


def generate_module(binding_id: str, payload: dict[str, Any]) -> str:
    """Generate one proxy class per native tool from the frozen contract."""

    lines = [
        '"""Generated from an MCP tools/list contract.  DO NOT EDIT."""',
        "",
        "from __future__ import annotations",
        "",
        "from typing import Any",
        "",
        "from oc_app.capabilities.team.external_mcp.tool import ExternalMcpTool",
        "",
        f"CONTRACT_DIGEST = {payload['digest']!r}",
        "",
    ]
    names: list[str] = []
    used: set[str] = set()
    for tool in payload["tools"]:
        wire = str(tool["name"])
        cls = _class_name(wire, used)
        names.append(cls)
        schema = tool.get("inputSchema") or {"type": "object"}
        if schema.get("type") not in (None, "object"):
            raise ValueError(f"{wire}: MCP tool inputSchema is not an object")
        read_only = bool((tool.get("annotations") or {}).get("readOnlyHint", False))
        lines.extend([
            f"class {cls}(ExternalMcpTool):",
            f"    binding_id = {binding_id!r}",
            f"    wire_name = {wire!r}",
            f"    input_schema = {schema!r}",
            "",
            "    def __init__(self) -> None:",
            f"        super().__init__(description={str(tool.get('description') or '')!r}, read_only={read_only!r})",
            "",
        ])
        lines.extend([
            "    async def invoke(self, **arguments: Any) -> Any:",
            "        return await self._call(arguments)",
            "",
            "",
        ])
    tuple_body = ", ".join(names) + ("," if len(names) == 1 else "")
    lines.extend([
        f"TOOLS = ({tuple_body})",
        "",
        f"__all__ = [{', '.join(repr(name) for name in [*names, 'TOOLS', 'CONTRACT_DIGEST'])}]",
        "",
    ])
    return "\n".join(lines)


def _contract_payload(binding_id: str, initialized: Any, tools: Any) -> dict[str, Any]:
    initialize = initialized.model_dump(mode="json", by_alias=True, exclude_none=True)
    rows = []
    for model in tools.tools:
        raw = model.model_dump(mode="json", by_alias=True, exclude_none=True)
        rows.append({key: raw[key] for key in (
            "name", "description", "inputSchema", "outputSchema", "annotations"
        ) if key in raw})
    payload = {
        "schema": "oc.mcp-contract/1",
        "bindingId": binding_id,
        "capturedAt": datetime.now(timezone.utc).isoformat(),
        "protocolVersion": initialize.get("protocolVersion", ""),
        "serverInfo": initialize.get("serverInfo") or {},
        "tools": sorted(rows, key=lambda item: item["name"]),
    }
    payload["digest"] = contract_digest(payload)
    return payload


async def capture(url: str, *, binding_id: str, host_header: str = "",
                  token_env: str = "") -> dict[str, Any]:
    headers = {}
    if host_header:
        headers["Host"] = host_header
    if token_env:
        token = os.environ.get(token_env, "").strip()
        if not token:
            raise ValueError(f"required token environment variable is not set: {token_env}")
        headers["Authorization"] = "Bearer " + token
    client = httpx2.AsyncClient(headers=headers, timeout=60)
    try:
        async with streamable_http_client(url, http_client=client) as (read, write):
            async with ClientSession(read, write) as session:
                initialized = await session.initialize()
                tools = await session.list_tools()
                return _contract_payload(binding_id, initialized, tools)
    finally:
        await client.aclose()


async def capture_stdio(command: str, args: list[str], *, binding_id: str) -> dict[str, Any]:
    parameters = StdioServerParameters(command=command, args=args)
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            tools = await session.list_tools()
            return _contract_payload(binding_id, initialized, tools)


def _paths(binding_id: str) -> tuple[Path, Path]:
    module = binding_id.replace("-", "_").replace(".", "_")
    return CONTRACTS / f"{binding_id}.json", GENERATED / f"{module}.py"


def _schema_gate(binding_id: str, payload: dict[str, Any], source: str,
                 module_path: Path, *, write: bool = True) -> None:
    """Compile generated Tools through Contexture and compare exact schemas."""

    if write:
        module_path.write_text(source, encoding="utf-8")
    module_name = f"oc_app.capabilities.team.external_mcp.generated.{module_path.stem}"
    sys.modules.pop(module_name, None)
    module = importlib.import_module(module_name)
    from contexture.server.binding import server_binding

    by_name = {item["name"]: item for item in payload["tools"]}
    for factory in module.TOOLS:
        tool = factory()
        actual = server_binding(tool).schema
        expected = by_name[tool.name]["inputSchema"]
        if json.loads(json.dumps(actual, sort_keys=True)) != json.loads(json.dumps(expected, sort_keys=True)):
            raise ValueError(
                f"{binding_id}:{tool.name} cannot be represented losslessly by Contexture\n"
                f"expected={json.dumps(expected, ensure_ascii=False, sort_keys=True)}\n"
                f"actual={json.dumps(actual, ensure_ascii=False, sort_keys=True)}"
            )


def main() -> int:
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--sync", action="store_true")
    action.add_argument("--check", action="store_true")
    parser.add_argument("--binding-id", required=True)
    parser.add_argument("--url", default="")
    parser.add_argument("--command", default="")
    parser.add_argument("--arg", action="append", default=[])
    parser.add_argument("--host-header", default="")
    parser.add_argument("--token-env", default="")
    args = parser.parse_args()
    snapshot_path, module_path = _paths(args.binding_id)
    if args.sync:
        if bool(args.url) == bool(args.command):
            parser.error("--sync requires exactly one of --url or --command")
        if args.url:
            payload = asyncio.run(capture(
                args.url, binding_id=args.binding_id,
                host_header=args.host_header, token_env=args.token_env,
            ))
        else:
            payload = asyncio.run(capture_stdio(
                args.command, list(args.arg), binding_id=args.binding_id,
            ))
    else:
        payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
        actual = contract_digest(payload)
        if payload.get("digest") != actual:
            raise ValueError(f"stale contract digest: {payload.get('digest')!r} != {actual}")
    source = generate_module(args.binding_id, payload)
    if args.check:
        if not module_path.is_file() or module_path.read_text(encoding="utf-8") != source:
            raise ValueError(f"generated MCP proxy is stale: {module_path.relative_to(ROOT)}")
        # The gate imports the committed module; do not rewrite it in check mode.
        _schema_gate(args.binding_id, payload, source, module_path, write=False)
    else:
        snapshot_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        _schema_gate(args.binding_id, payload, source, module_path)
        # _schema_gate wrote source before compiling it. Keep that exact file.
    print(f"{args.binding_id}: {len(payload['tools'])} tools, {payload['digest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
