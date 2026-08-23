#!/usr/bin/env python3
"""Runner must translate logical OC App refs through Contexture's fixed gateway."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner.oc_runner.mcp_client import McpClient


def check() -> None:
    client = McpClient("http://example.test")
    calls = []

    def rpc(method, params=None, *, notification=False):
        calls.append((method, params, notification))
        if method == "tools/call":
            return {"structuredContent": {"ok": True}}
        return {}

    client._rpc = rpc
    client.call("work-execution/check-run", {"card_id": "T-1"})
    assert calls[-1][1] == {
        "name": "contexture_invoke_read_only",
        "arguments": {"ref": "work-execution/check-run", "arguments": {"card_id": "T-1"}},
    }
    client.call("work-execution/complete-card", {"card_id": "T-1"})
    assert calls[-1][1]["name"] == "contexture_invoke"
    client.call("work-execution/next-work", {"claim": True})
    assert calls[-1][1]["name"] == "contexture_invoke"
    client.call("provider_tool", {"x": 1})
    assert calls[-1][1] == {"name": "provider_tool", "arguments": {"x": 1}}


if __name__ == "__main__":
    check()
    print("runner MCP client: Contexture gateway translation passes")
