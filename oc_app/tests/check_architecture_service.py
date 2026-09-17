"""The Architecture MCP Host has no execution door or Runtime composition."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from contexture.server import ContextureOptions
from mcp.server.mcpserver.exceptions import ToolError
import yaml

from oc_app.hosts.architecture.service import build_architecture_host


async def _request(application, path: str) -> tuple[int, dict]:
    messages: list[dict] = []
    scope = {
        "type": "http", "http_version": "1.1", "method": "GET", "path": path,
        "raw_path": path.encode(), "query_string": b"", "headers": [
            (b"host", b"127.0.0.1:8933"),
        ],
        "scheme": "http", "server": ("127.0.0.1", 8933), "client": ("127.0.0.1", 1),
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    await application(scope, receive, send)
    start = next(item for item in messages if item["type"] == "http.response.start")
    body = b"".join(item.get("body", b"") for item in messages if item["type"] == "http.response.body")
    return start["status"], json.loads(body or b"{}")


async def check() -> None:
    options = ContextureOptions(
        transport="streamable-http",
        host="127.0.0.1",
        port=8933,
        path="/architecture/mcp",
        allow_anonymous=True,
    )
    host = build_architecture_host(options)
    assert host.compiled.index.channels is None and not host.compiled.index.is_bound
    tools = tuple(tool.name for tool in await host.server.build().list_tools())
    assert tools == ("contexture_discover", "contexture_inspect", "contexture_open")
    prompts = tuple(prompt.name for prompt in await host.server.build().list_prompts())
    assert prompts == ("brain", "goto")
    assert await host.server.build().list_resources() == []
    try:
        await host.server.build().call_tool("contexture_invoke_read_only", {
            "ref": "one-creator-system/hand-management/hands-control/provider-omnigent"
        })
    except ToolError:
        pass
    else:
        raise AssertionError("Architecture MCP installed an invoke method")
    status, health = await _request(host, "/health/ready")
    assert status == 200 and health["service"] == "oc-architecture"
    assert health["architecture_digest"].startswith("sha256:")

    script = "\n".join((
        "import sys",
        "from oc_app.hosts.architecture.main import options_from_environment",
        "assert 'oc_app.bootstrap.services' not in sys.modules",
        "assert 'oc_app.bootstrap.application' not in sys.modules",
    ))
    environment = dict(os.environ)
    environment["OC_ARCHITECTURE_ALLOW_ANONYMOUS"] = "1"
    subprocess.run([sys.executable, "-c", script], check=True, env=environment)

    compose = yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "ops/compose/stack.yml").read_text(
            encoding="utf-8"
        )
    )
    deployed = compose["services"]["oc-architecture"]
    assert deployed["command"] == ["-m", "oc_app.hosts.architecture.main"]
    assert deployed["ports"] == [
        "${OC_TS_IP:?OC_TS_IP must be set to the core Tailnet address}:8933:8933"
    ]
    assert "profiles" not in deployed and "depends_on" not in deployed


def main() -> int:
    asyncio.run(check())
    print("oc_app Architecture service: isolated process, health, and three-tool MCP pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
