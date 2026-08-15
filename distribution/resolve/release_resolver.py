"""Fail-closed resolver for Distribution's only two business inputs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from model.resolved_profile import ResolvedProfile


def _digest(value):
    body = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(body).hexdigest()


def load(profile_release: Path, manifest_path: Path):
    catalog = json.loads((profile_release / "catalog.json").read_text(encoding="utf-8"))
    release = json.loads((profile_release / "manifest.json").read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if release["catalog"]["digest"] != _digest(catalog):
        raise ValueError("AgentProfile catalog digest mismatch")
    if manifest.get("content_digest") != _digest({k: v for k, v in manifest.items()
                                                  if k != "content_digest"}):
        raise ValueError("McpClientManifest digest mismatch")
    return catalog, manifest


def resolve(profile_release: Path, manifest_path: Path, target_hand: str):
    catalog, manifest = load(profile_release, manifest_path)
    operations = {item["ref"]: item for item in manifest["operations"]}
    resources = {item["ref"]: item for item in manifest["resources"]}
    connectors = {item["ref"]: item for item in manifest.get("connectors", [])}
    descriptors = {item["ref"]: item for item in catalog.get("resources", [])}
    servers = {item["ref"]: item for item in manifest["servers"]}
    contents = {item["ref"]: item for item in catalog["contents"]}
    out = []
    for profile in catalog["profiles"]:
        if f"hand://{target_hand}" not in profile["applicability"]["hands"]:
            continue
        req = profile["requirements"]
        op = _unique(req["operations"], operations, "operation")
        resolved_resources = []
        for item in req["resources"]:
            table = connectors if item["ref"].startswith("team://") else resources
            resolved_resources.append(_one(item, table, "resource"))
        plugins = _unique(req["plugins"], descriptors, "plugin")
        content_refs = [*profile["identity"]["instructions"],
                        *(item.get("content_ref") for item in req["skills"]
                          if item.get("content_ref"))]
        resolved_contents = tuple(_one({"ref": ref}, contents, "content") for ref in content_refs)
        server_refs = {item["server"] for item in (*op, *resolved_resources)}
        resolved_servers = tuple(_one({"ref": ref}, servers, "server")
                                 for ref in sorted(server_refs))
        out.append(ResolvedProfile(profile, resolved_contents, tuple(op),
                                   tuple(resolved_resources), tuple(plugins), resolved_servers))
    if not out:
        raise ValueError(f"no profiles applicable to hand://{target_hand}")
    release_digest = _digest({"agent_profile": catalog["content_digest"],
                              "mcp": manifest["content_digest"], "hand": target_hand})
    return tuple(out), release_digest, catalog, manifest


def _one(requirement, table, kind):
    ref = requirement["ref"]
    if ref not in table:
        if requirement.get("mode") == "optional":
            return {"ref": ref, "omitted": True}
        raise ValueError(f"unresolved required {kind}: {ref}")
    return table[ref]


def _unique(requirements, table, kind):
    return [_one(item, table, kind) for item in requirements]


__all__ = ["load", "resolve"]
