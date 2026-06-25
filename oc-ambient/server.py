#!/usr/bin/env python3
"""oc-ambient — 把 founder-ambient 的物理世界状态暴露成 MCP *resources*(消费层)。

为什么独立于 brain-mcp:ambient = 感知/状态面(person/workspaces/portfolio),刷新走 Hermes cron;
brain-mcp = 执行面(kanban/memory),热路径。两者正交,各自 MCP 端点(brain :8930 / ambient :8933)。
任何 MCP 客户端(CC/Codex/Hermes,见 [[im-info-gateway-topology]])`read_resource("amb://person")` 即拿当前状态。
只读:resource 不写;observed 的写在 founder-ambient/scripts/refresh.py(adapter→derived)。

框架/传输与 brain-mcp 一致:FastMCP + Streamable HTTP(私域 tailnet,无公网无 token)。
跑:OC_MCP_TRANSPORT=streamable-http OC_MCP_PORT=8933 python oc-ambient/server.py
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path

# 复用 founder-ambient 的路径/schema 单一真相源(别在这重拼)
FA = Path(__file__).resolve().parent.parent / "founder-ambient" / "scripts"
sys.path.insert(0, str(FA))
import _lib  # noqa: E402

from mcp.server.fastmcp import FastMCP  # noqa: E402

_HOST = os.environ.get("OC_MCP_HOST", "127.0.0.1")
_PORT = int(os.environ.get("OC_MCP_PORT", "8933"))      # brain-mcp=8930;ambient=8933
mcp = FastMCP("oc-ambient", host=_HOST, port=_PORT)


def read_domain(domain: str) -> dict:
    """合并视图:observed(derived) 覆盖 declared(优先级 observed>declared,见 SCHEMA.md)。"""
    spec = _lib.domains().get(domain)
    if not spec:
        return {"error": f"unknown domain '{domain}'", "known": list(_lib.domains())}
    state = _lib.load_state(domain)
    return {"domain": domain, "kind": spec.get("kind"), "state": state or {},
            "empty": not state, "note": "" if state else "无真实数据(账号/采集未接,见 founder-ambient/README)"}


def read_situational() -> dict:
    return _lib.load_yaml(_lib.rel("situational/situational.local.yaml")) or {
        "empty": True, "note": "reflect 尚未产出(跑 scripts/reflect.py)"}


# —— 注册 resources(FastMCP 原生 resource 原语,非 tool)——
@mcp.resource("amb://person")
def r_person() -> str:
    return json.dumps(read_domain("person"), ensure_ascii=False, indent=2)


@mcp.resource("amb://relations")
def r_relations() -> str:
    return json.dumps(read_domain("relations"), ensure_ascii=False, indent=2)


@mcp.resource("amb://workspaces")
def r_workspaces() -> str:
    return json.dumps(read_domain("workspaces"), ensure_ascii=False, indent=2)


@mcp.resource("amb://portfolios")
def r_portfolios() -> str:
    return json.dumps(read_domain("portfolios"), ensure_ascii=False, indent=2)


@mcp.resource("amb://situational")
def r_situational() -> str:
    """态势 digest + context_for_brain —— ambient-officer 读这个出规划提案。"""
    return json.dumps(read_situational(), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    transport = os.environ.get("OC_MCP_TRANSPORT", "stdio")
    if transport == "streamable-http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run()
