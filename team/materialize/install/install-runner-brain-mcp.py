#!/usr/bin/env python3
"""Install the least-privilege Brain MCP leaf used by unattended Hermes Cards.

The API server runs under the default Hermes profile, so per-Card toolset
filtering can only select MCP servers registered in the Provider root config.
This additive installer exposes only ``team_draft_create``; it never replaces
the user's other MCP servers or profile-specific bindings.
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import yaml


SERVER = "oc-brain-runner"
TOOL = "team_draft_create"


def install(home: str | os.PathLike[str] | None = None, brain_url: str | None = None) -> Path:
    home_value = str(home or os.environ.get("HERMES_HOME") or "").strip()
    if not home_value:
        raise RuntimeError("HERMES_HOME is required")
    root = Path(home_value).expanduser()
    path = root / "config.yaml"
    if not path.is_file():
        raise RuntimeError("Hermes config does not exist: %s" % path)
    endpoint = str(brain_url or os.environ.get("OC_BRAIN") or "").rstrip("/")
    if not endpoint.startswith(("http://", "https://")):
        raise RuntimeError("OC_BRAIN must be an http(s) endpoint")

    config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    servers = config.setdefault("mcp_servers", {})
    if not isinstance(servers, dict):
        raise RuntimeError("mcp_servers must be a mapping")
    servers[SERVER] = {
        "url": endpoint + "/mcp",
        "connect_timeout": 30,
        "timeout": 120,
        "tools": {"include": [TOOL], "resources": False, "prompts": False},
    }

    mode = path.stat().st_mode & 0o777
    fd, tmp = tempfile.mkstemp(prefix=".config.yaml.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            yaml.safe_dump(config, handle, allow_unicode=True, sort_keys=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return path


if __name__ == "__main__":
    print("Runner Brain MCP installed: %s (%s only) → %s" %
          (SERVER, TOOL, install()))
