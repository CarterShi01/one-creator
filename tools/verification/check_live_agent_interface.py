#!/usr/bin/env python3
"""Verify deployed Contexture MCP and Distribution releases."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GATEWAY_TOOLS = {"contexture_discover", "contexture_open",
                 "contexture_invoke", "contexture_invoke_read_only"}


def get(url: str) -> bytes:
    headers = {}
    if os.environ.get("OC_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["OC_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as response:
        return response.read()


def digest(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


async def mcp_tools(base: str) -> list[dict]:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    import httpx2

    headers = ({"Authorization": "Bearer " + os.environ["OC_TOKEN"]}
               if os.environ.get("OC_TOKEN") else None)
    async with httpx2.AsyncClient(headers=headers or {}, timeout=120.0) as client:
        async with streamable_http_client(base.rstrip("/") + "/mcp", http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                result = await session.list_tools()
    return [item.model_dump(mode="json") for item in result.tools]


async def check(app_base: str, distribution_base: str) -> dict:
    tools = await mcp_tools(app_base)
    names = {item["name"] for item in tools}
    assert names == GATEWAY_TOOLS, (sorted(names), sorted(GATEWAY_TOOLS))
    releases = {}
    for hand, target in (("cc", "claude-code"), ("codex", "codex"), ("hermes", "hermes")):
        remote = json.loads(get(f"{distribution_base}/bundle/{hand}/manifest"))
        local = json.loads((REPO / "distribution" / ".gen" / "releases"
                            / f"{target}.manifest.json").read_text())
        assert remote["version"] == local["version"]
        assert digest(get(f"{distribution_base}/bundle/{hand}")) == local["tar_digest"]
        releases[target] = remote["version"]
    runner_remote = json.loads(get(distribution_base + "/bundle/runner/manifest"))
    runner_local = json.loads((REPO / "runner" / ".gen" / "release"
                               / "runner.manifest.json").read_text())
    assert runner_remote["version"] == runner_local["version"]
    assert digest(get(distribution_base + "/bundle/runner")) == runner_local["tar_digest"]
    assert b"__OC_APP_MCP_URL__" not in get(distribution_base + "/oc")
    return {"schema": "oc.live-agent-interface-check/2", "app_base": app_base,
            "distribution_base": distribution_base, "gateway_tools": sorted(names),
            "releases": releases, "runner_release": runner_remote["version"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-base", required=True)
    parser.add_argument("--distribution-base", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    result = asyncio.run(check(args.app_base.rstrip("/"), args.distribution_base.rstrip("/")))
    if args.out:
        output = Path(args.out)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print("✓ Contexture gateway exposes exactly four protocol tools")
    print("✓ Distribution releases: %s + runner" % ", ".join(sorted(result["releases"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
