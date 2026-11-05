#!/usr/bin/env python3
"""Cheap pre-shift check for the isolated Cron execution environment."""

from __future__ import annotations

import json
import os
from pathlib import Path
from hermes.mcp_client import MCPClient


def main() -> int:
    checks: dict[str, bool] = {}
    try:
        MCPClient(os.environ["OC_MCP_URL"], os.environ["OC_TOKEN"],
                  selection="team,work,project/resource/read", timeout=8).call(
                      "contexture_discover", {})
        checks["oc_mcp_discovery"] = True
    except Exception:
        checks["oc_mcp_discovery"] = False
    home = Path(os.environ["HERMES_HOME"])
    probe = home / ".cron-write-probe"
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    checks["home_writable"] = True
    failed = sorted(name for name, healthy in checks.items() if not healthy)
    if failed:
        print(json.dumps({"status": "failed", "checks": checks, "failed": failed}, sort_keys=True))
        return 1
    # Hermes treats this stable gate as a successful silent watchdog run.
    print(json.dumps({"wakeAgent": False, "status": "ready", "checks": checks}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
