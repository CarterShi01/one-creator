"""Bootstrap resolver: distribution's only input is oc_app's capability manifest.

Everything an agent can reach — tools, prompts, resources, business (team) — is
served live by oc_app over MCP; connectors are reached through oc_app's gateway,
not installed per host. So the installer resolves exactly one thing: the live
oc_app MCP endpoint to register. See
docs/briefs/distribution-final-shape-spec-and-plan.md.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def _digest(value) -> str:
    body = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(body).hexdigest()


def resolve(manifest_path: Path, target_hand: str):
    """Validate the manifest and return the single bootstrap MCP server."""
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if manifest.get("content_digest") != _digest({k: v for k, v in manifest.items()
                                                  if k != "content_digest"}):
        raise ValueError("oc_app capability manifest digest mismatch")
    servers = {item["ref"]: item for item in manifest["servers"]}
    if "mcp-server://oc-app" not in servers:
        raise ValueError("capability manifest has no oc-app MCP server")
    bootstrap_servers = (servers["mcp-server://oc-app"],)
    release_digest = _digest({"mcp": manifest["content_digest"], "hand": target_hand})
    return bootstrap_servers, release_digest, manifest


__all__ = ["resolve"]
