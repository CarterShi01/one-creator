#!/usr/bin/env python3
"""Capture a deterministic MCP Tool/Resource wire snapshot.

Dynamic resource instances are intentionally excluded from the committed
snapshot; their URIs contain live project/board identities. Resource templates
and complete Tool schemas are stable protocol surface and are captured exactly.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "verification" / "deployment_contract"))
import mcp_call  # noqa: E402


def rpc(endpoint: str, method: str) -> dict[str, object]:
    session = mcp_call._handshake(endpoint)
    _, message = mcp_call._post(
        endpoint,
        {"jsonrpc": "2.0", "id": 2, "method": method, "params": {}},
        session=session,
    )
    if not message or "result" not in message:
        raise RuntimeError(f"{method} failed: {message}")
    return dict(message["result"])


def normalized(endpoint: str) -> dict[str, object]:
    tools = rpc(endpoint, "tools/list").get("tools") or []
    resources = rpc(endpoint, "resources/list").get("resources") or []
    templates = rpc(endpoint, "resources/templates/list").get("resourceTemplates") or []
    return {
        "schema": "oc.mcp-wire-snapshot/1",
        "tools": sorted(tools, key=lambda item: item.get("name") or ""),
        "resources": sorted(resources, key=lambda item: item.get("uri") or ""),
        "resource_templates": sorted(
            templates, key=lambda item: item.get("uriTemplate") or ""),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("endpoint")
    parser.add_argument("--out", required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = json.dumps(normalized(args.endpoint), ensure_ascii=False,
                          indent=2, sort_keys=True) + "\n"
    output = Path(args.out)
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != rendered:
            print(f"✗ MCP wire differs from {output}")
            return 1
        print(f"✓ MCP wire matches {output}")
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(f"✓ wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
