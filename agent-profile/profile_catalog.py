"""Compile System and Business projectors into one self-contained catalog."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from oc_app.capability_manifest import build as build_capability_manifest
from oc_app.domains.team import public_api as team_api

from business.team_projector import project as project_business
from profile_content_store import ContentStore
from system.system_projector import project as project_system


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value: object) -> str:
    return "sha256:" + hashlib.sha256(canonical(value)).hexdigest()


def compile_catalog(repo: Path) -> tuple[dict[str, object], ContentStore]:
    domain_document = json.loads(
        (repo / ".gen" / "domain-surfaces.v2.json").read_text(encoding="utf-8"))
    if domain_document.get("schema") != "oc.domain-surface-catalog/2":
        raise ValueError("unsupported DomainSurface catalog")
    store = ContentStore()
    system = [profile for profile in
              (project_system(domain, team_api, store)
               for domain in domain_document.get("domains") or ()) if profile]
    system_names = {profile.ref.rsplit("/", 1)[-1] for profile in system}
    business = [project_business(role, team_api, store)
                for role in team_api.role_views() if role.get("name") not in system_names]
    profiles = sorted((*system, *business), key=lambda item: item.ref)
    refs = [profile.ref for profile in profiles]
    if len(refs) != len(set(refs)):
        raise ValueError("duplicate ProfileRef")

    known_hands = {f"hand://{name}" for name in team_api.hands()}
    unknown_hands = sorted({hand for profile in profiles for hand in profile.hands
                            if hand not in known_hands})
    if unknown_hands:
        raise ValueError(f"unknown Hand applicability: {unknown_hands}")

    capability_manifest = build_capability_manifest()
    capability_refs = {item["ref"] for item in capability_manifest["operations"]}
    missing_system = sorted({requirement.ref for profile in system
                             for requirement in profile.operations
                             if requirement.ref.startswith("oc-app://")
                             and requirement.ref not in capability_refs})
    if missing_system:
        raise ValueError(f"System Profile has missing Domain refs: {missing_system}")

    # Business resources remain Team-owned, but a release must be self-contained.
    # MCP endpoint/binding is intentionally absent here (Brain owns that projection);
    # plugin acquisition metadata is target-neutral and travels with the Profile release.
    referenced_resources = {requirement.ref for profile in profiles
                            for requirement in (*profile.resources, *profile.plugins)
                            if requirement.ref.startswith("team://resource/")}
    team_resources = []
    for item in team_api.resources():
        name = str(item["name"])
        ref = f"team://resource/{name.replace('/', '-')}"
        if ref not in referenced_resources:
            continue
        labels = item.get("labels") or {}
        kind = str(labels.get("kind") or item.get("kind") or "")
        if kind == "mcp":
            # Transport and endpoint are projected into McpClientManifest instead.
            descriptor = {"ref": ref, "kind": kind, "source_name": name,
                          "description": str(item.get("description") or ""),
                          "applicability": {"hands": [str(labels.get("hand") or "*")]}}
        elif kind == "cc-plugin":
            descriptor = {"ref": ref, "kind": kind, "source_name": name,
                          "description": str(item.get("description") or ""),
                          "applicability": {"hands": [str(labels.get("hand") or "*")]},
                          "acquisition": {
                              "source": str((item.get("metadata") or {}).get("source") or ""),
                              "license": str(item.get("license") or "unknown"),
                          }}
        else:
            raise ValueError(f"unsupported referenced Team resource kind: {name}:{kind}")
        team_resources.append(descriptor)
    known_resource_refs = {item["ref"] for item in team_resources}
    missing_resources = sorted(referenced_resources - known_resource_refs)
    if missing_resources:
        raise ValueError(f"Profile has missing Team resources: {missing_resources}")

    body = {
        "schema": "oc.agent-profile-catalog/1",
        "inputs": {
            "capability_manifest": capability_manifest["source_revision"],
        },
        "source_revision": digest({
            "capability_manifest": capability_manifest["source_revision"],
            "roles": team_api.role_views(),
            "hands": team_api.hands(),
        }),
        "compatibility": {"min_reader": 1, "max_reader": 1},
        "profiles": [profile.to_dict() for profile in profiles],
        "resources": sorted(team_resources, key=lambda item: item["ref"]),
        "contents": [record.to_dict() for record in
                     sorted(store.records.values(), key=lambda item: item.ref)],
    }
    return {**body, "content_digest": digest(body)}, store


__all__ = ["canonical", "compile_catalog", "digest"]
