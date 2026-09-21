#!/usr/bin/env python3
"""Generate the shared Cockpit and design-document view of both MCP forests."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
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

from contexture.core.model.role import Role
from contexture.server import compile_application

from oc_app.architecture import compile_architecture
from oc_app.architecture.sources import BY_KEY, NODE_SOURCE_KEYS
from oc_app.bootstrap.application import app as runtime_app


DEFAULT_JSON = REPOSITORY_ROOT / "cockpit/panel/resources/role-map/current.v1.json"
DEFAULT_MARKDOWN = REPOSITORY_ROOT / "docs/design/30-interfaces/mcp-role-map.md"


def _stable(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _stable(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [_stable(item) for item in value]
    # JSON has one number type.  JavaScript necessarily parses ``10.0`` as
    # ``10`` before Panel verifies the digest, so canonicalize integral floats
    # here as well.  Upstream MCP schemas are allowed to contain either form.
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _digest(value: Any) -> str:
    body = json.dumps(
        _stable(value), ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(body).hexdigest()


def _source_cards(ref: str) -> list[dict[str, str]]:
    return [
        {
            "key": contract.key,
            "owner": contract.owner,
            "classification": contract.classification,
            "source": contract.source,
        }
        for key in NODE_SOURCE_KEYS.get(ref, ())
        if (contract := BY_KEY.get(key)) is not None
    ]


def _member(
    index: Any, disclosure: Any, node: Any, *, architecture: bool
) -> dict[str, Any]:
    ref = index.ref_of(node)
    body: dict[str, Any] = {
        "ref": ref,
        "name": node.name,
        "kind": node.kind,
        "description": node.description,
        "uses": list(node.uses),
    }
    if node.kind == "skill":
        # A Skill's instructions are its one complete procedure. Cockpit is a
        # human disclosure surface for the same compiled graph, so dropping
        # this text here would turn the detail page into a misleading catalog
        # summary rather than the capability that the agent actually opens.
        body["instructions"] = node.instructions
    if node.kind == "tool" and not architecture:
        body["read_only"] = bool(node.read_only)
        body["input_schema"] = disclosure.schema_of(node)
    sources = _source_cards(ref) if architecture else []
    if sources:
        body["sources"] = sources
    return body


def _role(
    index: Any, disclosure: Any, role: Role, *, architecture: bool
) -> dict[str, Any]:
    ref = index.ref_of(role)
    sources = _source_cards(ref) if architecture else []
    active = disclosure.open(ref)
    return {
        "ref": ref,
        "name": role.name,
        "description": role.description,
        "instructions": active["instructions"],
        "pre_process": active.get("pre_process"),
        "post_process": active.get("post_process"),
        "uses": list(role.uses),
        "sources": sources,
        "roles": [
            _role(index, disclosure, child, architecture=architecture)
            for child in role.members()
            if isinstance(child, Role)
            and disclosure.model_can_see(index.ref_of(child))
        ],
        "skills": [
            _member(index, disclosure, skill, architecture=architecture)
            for skill in role.skills
        ],
        "tools": [
            _member(index, disclosure, tool, architecture=architecture)
            for tool in role.tools
        ],
    }


async def _surface(
    identifier: str,
    compiled: Any,
    *,
    endpoint: str,
    server_ref: str,
    architecture: bool,
) -> dict[str, Any]:
    wire = compiled.server().build()
    nodes = [
        (ref, node) for ref, node in compiled.index.walk()
        if compiled.disclosure.model_can_see(ref)
    ]
    counts = {
        kind: sum(1 for _ref, node in nodes if node.kind == kind)
        for kind in ("role", "skill", "tool")
    }
    return {
        "id": identifier,
        "label": "Architecture MCP" if architecture else "Runtime MCP",
        "server_ref": server_ref,
        "endpoint": endpoint,
        "execution": "disclosure-only" if architecture else "runtime",
        "gateway_tools": [tool.name for tool in await wire.list_tools()],
        "prompts": [prompt.name for prompt in await wire.list_prompts()],
        "counts": counts,
        "roots": [
            _role(compiled.index, compiled.disclosure, root, architecture=architecture)
            for root in compiled.disclosure.roots
            if isinstance(root, Role)
        ],
    }


async def build() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="oc-role-map-") as directory, \
            patch.dict(os.environ, {"OC_STORAGE_ROOT": directory}):
        runtime = compile_application(runtime_app)
    architecture = compile_architecture()
    body = {
        "schema": "oc.mcp-role-map/1",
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
    return {**body, "content_digest": _digest(body)}


def _escape(value: str) -> str:
    return (
        " ".join(value.split())
        .replace("legacy", "migration-compatibility")
        .replace("Legacy", "Migration compatibility")
        .replace("|", "\\|")
    )


def _tree_lines(role: dict[str, Any], prefix: str = "", last: bool = True) -> list[str]:
    branch = "└── " if last else "├── "
    line = f"{prefix}{branch}`{role['ref']}` — {_escape(role['description'])}"
    children = role["roles"]
    continuation = prefix + ("    " if last else "│   ")
    lines = [line]
    for index, child in enumerate(children):
        lines.extend(_tree_lines(child, continuation, index == len(children) - 1))
    return lines


def _roles(roots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for root in roots:
        rows.append(root)
        rows.extend(_roles(root["roles"]))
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
        'last_reconciled: "2026-09-08"',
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
        counts = surface["counts"]
        lines.append(
            f"| {surface['label']} | `{surface['endpoint']}` | `{surface['execution']}` | "
            f"{', '.join(f'`{name}`' for name in surface['gateway_tools'])} | "
            f"{', '.join(f'`{name}`' for name in surface['prompts'])} | "
            f"{counts['role']} / {counts['skill']} / {counts['tool']} |"
        )
    for number, surface in enumerate(surfaces, 2):
        lines.extend(["", f"## {number}. {surface['label']}", "", "```text"])
        roots = surface["roots"]
        for index, root in enumerate(roots):
            lines.extend(_tree_lines(root, "", index == len(roots) - 1))
        lines.extend([
            "```",
            "",
            "| Role ref | 功能 | 子 Role | Skills | Tools |",
            "|---|---|---:|---:|---:|",
        ])
        for role in _roles(roots):
            lines.append(
                f"| `{role['ref']}` | {_escape(role['description'])} | "
                f"{len(role['roles'])} | {len(role['skills'])} | {len(role['tools'])} |"
            )
    lines.extend([
        "",
        "## 使用方式",
        "",
        "文档保留完整静态基线；Cockpit 使用可搜索、可展开的树和节点详情面板。Architecture 中出现的",
        "Runtime ref 只证明业务域投影仍与发布面相交，不赋予 Architecture MCP 调用能力。",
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
