#!/usr/bin/env python3
"""Verify the deployed Brain manifest, distribution releases and MCP wire."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "verification"))
from capture_mcp_wire import normalized  # noqa: E402


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"{url}: HTTP {response.status}")
        return response.read()


def digest(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://100.80.85.62:8932")
    parser.add_argument("--out")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    local_manifest = json.loads((REPO / ".gen" / "mcp-client-manifest.v1.json").read_text())
    remote_manifest = json.loads(get(base + "/mcp-client-manifest"))
    assert remote_manifest["schema"] == "oc.mcp-client-manifest/1"
    assert remote_manifest["content_digest"] == local_manifest["content_digest"], (
        remote_manifest["content_digest"], local_manifest["content_digest"])

    releases = {}
    for hand, target in (("cc", "claude-code"), ("codex", "codex"), ("hermes", "hermes")):
        remote_release = json.loads(get(f"{base}/bundle/{hand}/manifest"))
        local_release = json.loads((REPO / "distribution" / ".gen" / "releases"
                                    / f"{target}.manifest.json").read_text())
        assert remote_release["version"] == local_release["version"]
        archive = get(f"{base}/bundle/{hand}")
        assert digest(archive) == local_release["tar_digest"]
        releases[target] = remote_release["version"]
    runner_remote = json.loads(get(base + "/bundle/runner/manifest"))
    runner_local = json.loads((REPO / "runner" / ".gen" / "release"
                               / "runner.manifest.json").read_text())
    assert runner_remote["version"] == runner_local["version"]
    assert digest(get(base + "/bundle/runner")) == runner_local["tar_digest"]
    assert b"__OC_SRC_URL__" not in get(base + "/oc")

    wire = normalized(base + "/mcp")
    expected_wire = json.loads((REPO / "brain-mcp" / "tests" / "fixtures"
                                / "mcp-wire-baseline.v1.json").read_text())
    assert wire == expected_wire, "deployed MCP wire differs from committed baseline"
    tool_names = {item["name"] for item in wire["tools"]}
    assert {"workitem_create", "work_next", "team_surface"} <= tool_names
    result = {
        "schema": "oc.live-agent-interface-check/1",
        "base": base,
        "mcp_manifest_digest": remote_manifest["content_digest"],
        "releases": releases,
        "runner_release": runner_remote["version"],
        "wire": wire,
    }
    if args.out:
        output = Path(args.out)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(f"✓ live manifest {remote_manifest['content_digest']}")
    print(f"✓ live releases: {', '.join(sorted(releases))} + runner")
    print(f"✓ MCP wire: {len(wire['tools'])} tools, {len(wire['resource_templates'])} templates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
