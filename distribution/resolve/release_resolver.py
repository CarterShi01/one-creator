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
import re
from pathlib import Path


def validate_bootstrap_source(value: object) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != {
        "schema", "capability_manifest_digest", "profile", "server_ref",
    }:
        raise ValueError("invalid Distribution bootstrap source")
    profile = value["profile"]
    selected = {"runtime": "mcp-server://oc-app",
                "architecture": "mcp-server://oc-architecture"}
    digest = value["capability_manifest_digest"]
    if (value["schema"] != "oc.distribution-bootstrap-source/1"
            or not isinstance(profile, str) or profile not in selected
            or value["server_ref"] != selected[profile]
            or not isinstance(digest, str)
            or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None):
        raise ValueError("invalid Distribution bootstrap source")
    return dict(value)


def bootstrap_source(manifest: dict, profile: str) -> dict[str, str]:
    return validate_bootstrap_source({
        "schema": "oc.distribution-bootstrap-source/1",
        "capability_manifest_digest": manifest["content_digest"],
        "profile": profile,
        "server_ref": {
            "runtime": "mcp-server://oc-app",
            "architecture": "mcp-server://oc-architecture",
        }.get(profile),
    })


def _digest(value) -> str:
    body = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(body).hexdigest()


def resolve(manifest_path: Path, target_hand: str, *, profile: str = "runtime"):
    """Validate the manifest and return exactly one profile-selected server."""
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if manifest.get("content_digest") != _digest({k: v for k, v in manifest.items()
                                                  if k != "content_digest"}):
        raise ValueError("oc_app capability manifest digest mismatch")
    servers = {item["ref"]: item for item in manifest["servers"]}
    selected = {
        "runtime": "mcp-server://oc-app",
        "architecture": "mcp-server://oc-architecture",
    }.get(profile)
    if selected is None:
        raise ValueError(f"unknown OC distribution profile: {profile}")
    if selected not in servers:
        raise ValueError(f"capability manifest has no {selected} MCP server")
    bootstrap_servers = (servers[selected],)
    release_digest = _digest({
        "mcp": manifest["content_digest"], "hand": target_hand, "profile": profile,
    })
    return bootstrap_servers, release_digest, manifest


__all__ = ["bootstrap_source", "resolve", "validate_bootstrap_source"]
