#!/usr/bin/env python3
"""Export the runtime-primary SurfaceRegistry as McpClientManifest.

This command intentionally runs in the Brain build/runtime environment: its
input schemas are the exact FastMCP schemas after all decorators and injected
parameter handling, not a second approximation made by an offline parser.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BRAIN = Path(__file__).resolve().parents[1]
REPO = BRAIN.parent
if str(BRAIN) not in sys.path:
    sys.path.insert(0, str(BRAIN))
import _paths  # noqa: E402,F401


def render() -> str:
    os.environ.setdefault("OC_MCP_TRANSPORT", "stdio")
    import _repo  # noqa: E402
    storage = _repo.storage_api()
    scopes = (storage.MEMORY_WORK_SCOPE, storage.OC_CORE_SCOPE,
              storage.OBJECT_DB_SCOPE)
    with storage.temporary_activated_root(
            scopes, source_digest="sha256:client-manifest-build"):
        import server  # noqa: E402
        from surface_client_manifest import build_client_manifest  # noqa: E402
        manifest = build_client_manifest(server._surface_registry)
    return json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", default=str(REPO / ".gen" / "mcp-client-manifest.v1.json"))
    args = parser.parse_args()
    output = Path(args.out)
    rendered = render()
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != rendered:
            print(f"✗ McpClientManifest is stale: {output}")
            return 1
        print(f"✓ McpClientManifest is up to date: {output}")
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(f"✓ wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
