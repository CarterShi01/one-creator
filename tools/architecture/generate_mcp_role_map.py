#!/usr/bin/env python3
"""Generate the shared Cockpit and design-document view of both MCP forests."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any
from unittest.mock import patch

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from contexture.introspection import canonical_digest
from contexture.server import compile_application

from oc_app.architecture import ArchitectureSourceContributor, compile_architecture
from oc_app.bootstrap.application import app as runtime_app


DEFAULT_JSON = REPOSITORY_ROOT / "cockpit/panel/resources/role-map/current.v2.json"
DEFAULT_MARKDOWN = REPOSITORY_ROOT / "docs/design/30-interfaces/mcp-role-map.md"


async def _surface(
    identifier: str,
    compiled: Any,
    *,
    endpoint: str,
    server_ref: str,
    architecture: bool,
) -> dict[str, Any]:
    wire = compiled.server().build()
    contributors = (ArchitectureSourceContributor(),) if architecture else ()
    catalog = compiled.catalog(
        view="model", detail="definition", contributors=contributors
    ).snapshot().as_json()
    return {
        "id": identifier,
        "label": "Architecture MCP" if architecture else "Runtime MCP",
        "server_ref": server_ref,
        "endpoint": endpoint,
        "execution": "disclosure-only" if architecture else "runtime",
        "gateway_tools": [tool.name for tool in await wire.list_tools()],
        "prompts": [prompt.name for prompt in await wire.list_prompts()],
        "catalog": catalog,
    }


async def build() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="oc-role-map-") as directory, \
            patch.dict(os.environ, {"OC_STORAGE_ROOT": directory}):
        runtime = compile_application(runtime_app)
    architecture = compile_architecture()
    body = {
        "schema": "oc.mcp-role-map/2",
        "surfaces": [
            await _surface(
                "runtime",
                runtime,
                endpoint=":8932 /mcp",
                server_ref="mcp-server://oc-app",
                architecture=False,
            ),
            await _surface(
                "architecture",
                architecture,
                endpoint=":8933 /architecture/mcp",
                server_ref="mcp-server://oc-architecture",
                architecture=True,
            ),
        ],
    }
    return {**body, "content_digest": canonical_digest(body)}


def _escape(value: str) -> str:
    return (
        " ".join(value.split())
        .replace("legacy", "migration-compatibility")
        .replace("Legacy", "Migration compatibility")
        .replace("|", "\\|")
    )


def _by_ref(catalog: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {node["ref"]: node for node in catalog["nodes"]}


def _role_children(
    role: dict[str, Any], nodes: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    return [
        nodes[member["ref"]]
        for member in role["members"]
        if member["kind"] == "role" and member["ref"] in nodes
    ]


def _members(role: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [member for member in role["members"] if member["kind"] == kind]


def _tree_lines(
    role: dict[str, Any],
    nodes: dict[str, dict[str, Any]],
    prefix: str = "",
    last: bool = True,
) -> list[str]:
    branch = "└── " if last else "├── "
    line = f"{prefix}{branch}`{role['ref']}` — {_escape(role['description'])}"
    children = _role_children(role, nodes)
    continuation = prefix + ("    " if last else "│   ")
    lines = [line]
    for index, child in enumerate(children):
        lines.extend(
            _tree_lines(child, nodes, continuation, index == len(children) - 1)
        )
    return lines


def _roles(
    roots: list[dict[str, Any]], nodes: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for root in roots:
        rows.append(root)
        rows.extend(_roles(_role_children(root, nodes), nodes))
    return rows


def markdown(role_map: dict[str, Any]) -> str:
    surfaces = role_map["surfaces"]
    lines = [
        "---",
        'doc: design',
        'title: "双 MCP Role 图谱"',
        "status: current",
        'summary: "从两个 MCP 的命令面到完整子 Role 树，统一展示职责、Skill 与 Tool 数量。"',
        "canon_ref: interfaces",
        'last_reconciled: "2026-11-04"',
        "owns: [mcp-role-map]",
        "---",
        "",
        "# 双 MCP Role 图谱",
        "",
        "术语索引：[Task DAG](../glossary.md#task-dag)、[Root Task](../glossary.md#root-task)、[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、",
        "[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、",
        "[Substrate](../glossary.md#substrate)、[Runtime Provider](../glossary.md#runtime-provider)、",
        "[authority](../glossary.md#authority)、[principal](../glossary.md#principal)。",
        "",
        "> 本页由 `tools/architecture/generate_mcp_role_map.py` 从当前 Contexture 声明确定性生成。",
        "> Role 树与 Cockpit“系统与设置 → 图谱”使用同一份结构化产物；请勿手工维护第二棵树。",
        "",
        "## 1. 两个命令面",
        "",
        "| MCP | Endpoint | 执行边界 | Gateway tools | Prompts | Role / Skill / Tool |",
        "|---|---|---|---|---|---|",
    ]
    for surface in surfaces:
        counts = surface["catalog"]["counts"]
        lines.append(
            f"| {surface['label']} | `{surface['endpoint']}` | `{surface['execution']}` | "
            f"{', '.join(f'`{name}`' for name in surface['gateway_tools'])} | "
            f"{', '.join(f'`{name}`' for name in surface['prompts'])} | "
            f"{counts['role']} / {counts['skill']} / {counts['tool']} |"
        )
    for number, surface in enumerate(surfaces, 2):
        lines.extend(["", f"## {number}. {surface['label']}", "", "```text"])
        catalog = surface["catalog"]
        nodes = _by_ref(catalog)
        roots = [
            nodes[ref]
            for ref in catalog["roots"]
            if ref in nodes and nodes[ref]["kind"] == "role"
        ]
        for index, root in enumerate(roots):
            lines.extend(_tree_lines(root, nodes, "", index == len(roots) - 1))
        lines.extend([
            "```",
            "",
            "| Role ref | 功能 | 子 Role | Skills | Tools |",
            "|---|---|---:|---:|---:|",
        ])
        for role in _roles(roots, nodes):
            lines.append(
                f"| `{role['ref']}` | {_escape(role['description'])} | "
                f"{len(_role_children(role, nodes))} | "
                f"{len(_members(role, 'skill'))} | {len(_members(role, 'tool'))} |"
            )
    lines.extend([
        "",
        "## 使用方式",
        "",
        "文档保留完整静态基线；Cockpit 使用可搜索、可展开的树和节点详情面板。Architecture 中出现的",
        "Runtime ref 只证明业务域投影仍与发布面相交，不赋予 Architecture MCP 调用能力。",
        "Role、Skill 与 Tool 的标准字段来自 `contexture.node-catalog/v1`；外层 "
        "`oc.mcp-role-map/2` 只聚合两个 [Application](../glossary.md#application) 的 endpoint、Host 命令面与 OC source extension。",
        "框架的 loopback Debug inspector 是开发工具，不是 Architecture MCP，也不会增加 Agent 可见内容。",
        "",
        "代码锚点：`oc_app/bootstrap/application.py:1`、`oc_app/architecture/application.py:1`、",
        "`tools/architecture/generate_mcp_role_map.py:1`、`cockpit/panel/src/role-map.ts:1`。",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    args = parser.parse_args()
    value = asyncio.run(build())
    rendered_json = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    rendered_markdown = markdown(value)
    outputs = ((args.json, rendered_json), (args.markdown, rendered_markdown))
    if args.check:
        stale = [str(path) for path, body in outputs if not path.is_file() or path.read_text(encoding="utf-8") != body]
        if stale:
            print("✗ MCP Role map is stale: " + ", ".join(stale))
            return 1
        print("✓ MCP Role map and design document are up to date")
        return 0
    for path, body in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        print(f"✓ wrote {path.relative_to(REPOSITORY_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
