"""Fail-closed resolver for Distribution's only two business inputs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from entrypoints.loader import ROOT as ENTRYPOINT_ROOT, load_all as load_entrypoints
from model.resolved_entrypoint import ResolvedEntrypoint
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
    expected_surface = (catalog.get("inputs") or {}).get("capability_manifest")
    if not expected_surface or manifest.get("source_revision") != expected_surface:
        raise ValueError(
            "cross-release capability manifest mismatch: AgentProfile and OC App were "
            "compiled from different Domain releases")
    return catalog, manifest


def resolve(profile_release: Path, manifest_path: Path, target_hand: str,
            entrypoint_root: Path = ENTRYPOINT_ROOT):
    catalog, manifest = load(profile_release, manifest_path)
    operations = {item["ref"]: item for item in manifest["operations"]}
    resources = {item["ref"]: item for item in manifest["resources"]}
    connectors = {item["ref"]: item for item in manifest.get("connectors", [])}
    for connector in connectors.values():
        for operation in connector.get("operations") or ():
            record = {**operation, "server": connector["server"],
                      "connector": connector["ref"]}
            previous = operations.get(record["ref"])
            if previous and previous != record:
                raise ValueError(f"duplicate operation binding: {record['ref']}")
            operations[record["ref"]] = record
    descriptors = {item["ref"]: item for item in catalog.get("resources", [])}
    servers = {item["ref"]: item for item in manifest["servers"]}
    contents = {item["ref"]: item for item in catalog["contents"]}
    out = []
    for profile in catalog["profiles"]:
        if f"hand://{target_hand}" not in profile["applicability"]["hands"]:
            continue
        req = profile["requirements"]
        op = _unique(req["operations"], operations, "operation")
        primary = profile["applicability"].get("primary_hand")
        resolved_resources = []
        for item in req["resources"]:
            table = connectors if item["ref"].startswith("team://") else resources
            record = _one(item, table, "resource")
            resolved_resources.append(_for_hand(item, record, target_hand, primary,
                                                "resource"))
        plugins = [_for_hand(item, _one(item, descriptors, "plugin"),
                             target_hand, primary, "plugin")
                   for item in req["plugins"]]
        content_refs = [*profile["identity"]["instructions"],
                        *(item.get("content_ref") for item in req["skills"]
                          if item.get("content_ref"))]
        resolved_contents = tuple(_one({"ref": ref}, contents, "content") for ref in content_refs)
        # The OC base plugin always exposes OC-App-backed entrypoints, even when a
        # Business Profile itself only declares third-party Team resources.
        # Therefore OC App is a Distribution base dependency, not an accidental
        # consequence of selecting a System Profile.
        server_refs = {"mcp-server://oc-app",
                       *(item["server"] for item in (*op, *resolved_resources)
                         if not item.get("omitted"))}
        resolved_servers = tuple(_one({"ref": ref}, servers, "server")
                                 for ref in sorted(server_refs))
        out.append(ResolvedProfile(profile, resolved_contents, tuple(op),
                                   tuple(resolved_resources), tuple(plugins), resolved_servers))
    if not out:
        raise ValueError(f"no profiles applicable to hand://{target_hand}")
    applicable_profiles = {item.ref for item in out}
    entrypoints = []
    entrypoint_specs = load_entrypoints(entrypoint_root)
    for spec in entrypoint_specs:
        required_profiles = tuple(spec["profiles"])
        missing_profiles = sorted(set(required_profiles) - applicable_profiles)
        if missing_profiles:
            raise ValueError(
                f"entrypoint {spec['ref']} requires profiles unavailable on "
                f"hand://{target_hand}: {missing_profiles}")
        resolved_operations = tuple(
            _one({"ref": ref}, operations, "entrypoint operation")
            for ref in spec["operations"])
        resolved_resources = tuple(
            _one({"ref": ref}, resources, "entrypoint resource")
            for ref in spec["resources"])
        entrypoints.append(ResolvedEntrypoint(
            ref=spec["ref"], name=spec["name"],
            discovery_description=spec["discovery_description"],
            argument_hint=spec["argument_hint"], body=spec["body"],
            profiles=required_profiles, operations=resolved_operations,
            resources=resolved_resources,
        ))
    release_digest = _digest({"agent_profile": catalog["content_digest"],
                              "mcp": manifest["content_digest"],
                              "entrypoints": entrypoint_specs,
                              "hand": target_hand})
    return tuple(out), tuple(entrypoints), release_digest, catalog, manifest


def _one(requirement, table, kind):
    ref = requirement["ref"]
    if ref not in table:
        if requirement.get("mode") == "optional":
            return {"ref": ref, "omitted": True}
        raise ValueError(f"unresolved required {kind}: {ref}")
    return table[ref]


def _unique(requirements, table, kind):
    return [_one(item, table, kind) for item in requirements]


def _for_hand(requirement, record, target_hand, primary_hand, kind):
    if record.get("omitted"):
        return record
    hands = (record.get("applicability") or {}).get("hands") or ["*"]
    if "*" in hands or target_hand in hands or f"hand://{target_hand}" in hands:
        return record
    if primary_hand == f"hand://{target_hand}" and requirement.get("mode") != "optional":
        raise ValueError(f"required {kind} {requirement['ref']} is not applicable to {target_hand}")
    return {"ref": requirement["ref"], "omitted": True,
            "reason": f"not-applicable-to-hand://{target_hand}"}


__all__ = ["load", "resolve"]
