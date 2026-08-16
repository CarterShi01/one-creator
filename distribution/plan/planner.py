"""Compile resolved logical inputs into a target-specific semantic plan."""
from __future__ import annotations

import hashlib
import json

from model.installation_plan import InstallationPlan
from targets.loader import CAPABILITIES, load as load_target


REQUIRED_CAPABILITIES = {
    "profile_discovery", "profile_body_load", "skill_body_load",
    "entrypoint_discovery", "entrypoint_body_load", "mcp_registration",
    "lifecycle_bindings",
}


def plan(target: str, profiles, entrypoints, input_digest: str) -> InstallationPlan:
    descriptor = load_target(target)
    capabilities = descriptor["capabilities"]
    adapters = descriptor.get("adapters") or {}
    unsupported = sorted(REQUIRED_CAPABILITIES & {
        key for key, value in capabilities.items() if value == "unsupported"
    })
    if unsupported:
        raise ValueError(f"target {target} lacks required capabilities: {unsupported}")

    conformance = tuple({
        "feature": feature,
        "mode": capabilities[feature],
        **({"adapter": adapters[feature]}
           if capabilities[feature] == "emulated" else {}),
    } for feature in CAPABILITIES)
    degradation_list = [{
        "feature": item["feature"], "strategy": item["adapter"]
    } for item in conformance if item["mode"] == "emulated"]
    degradation_list.extend({"feature": item["feature"], "strategy": "unsupported"}
                            for item in conformance if item["mode"] == "unsupported")

    server_map: dict[str, dict] = {}
    content_placements: list[dict] = []
    views: list[dict] = []
    filters: list[dict] = []

    for resolved in profiles:
        profile = resolved.profile
        identity_count = len(profile["identity"]["instructions"])
        content_placements.append({
            "ref": profile["ref"], "kind": "profile",
            "strategy": capabilities["profile_body_load"],
        })
        for index, content in enumerate(resolved.contents):
            content_placements.append({
                "ref": content["ref"], "kind": "instructions" if index < identity_count else "skill",
                "consumer": profile["ref"],
                "strategy": (capabilities["profile_body_load"] if index < identity_count
                             else capabilities["skill_body_load"]),
            })
        for server in resolved.servers:
            server_map[server["ref"]] = server
        for requirement in (*resolved.resources, *resolved.plugins):
            if requirement.get("omitted"):
                degradation_list.append({
                    "profile": profile["ref"], "ref": requirement["ref"],
                    "strategy": requirement.get("reason", "omitted"),
                })
        view = _view(
            profile["ref"], "profile",
            profile["identity"]["discovery_description"],
            tuple(item["ref"] for item in resolved.contents),
            resolved.operations, resolved.resources,
        )
        views.append(view)
        filters.extend(_filters(view["ref"], resolved.servers,
                                resolved.operations, resolved.resources))

    for entrypoint in entrypoints:
        content_ref = f"content://distribution/entrypoint/{entrypoint.name}"
        content_placements.append({
            "ref": content_ref, "kind": "entrypoint",
            "consumer": entrypoint.ref,
            "strategy": capabilities["entrypoint_body_load"],
        })
        for item in (*entrypoint.operations, *entrypoint.resources):
            server_ref = item.get("server")
            if server_ref:
                # Entrypoint dependencies are currently Brain operations/resources;
                # all server records have already been joined by the profiles' base
                # Brain registration.  Refuse an impossible dangling server below.
                if server_ref not in server_map:
                    raise ValueError(
                        f"entrypoint {entrypoint.ref} requires unregistered server {server_ref}")
        view = _view(
            entrypoint.ref, "entrypoint", entrypoint.discovery_description,
            (content_ref,), entrypoint.operations, entrypoint.resources,
            profiles=entrypoint.profiles,
        )
        views.append(view)
        referenced_servers = tuple(server_map[item["server"]]
                                   for item in (*entrypoint.operations,
                                                *entrypoint.resources)
                                   if item.get("server") in server_map)
        filters.extend(_filters(view["ref"], referenced_servers,
                                entrypoint.operations, entrypoint.resources))

    disclosure = {
        "schema": "oc.logical-disclosure/1",
        "layers": ["N0", "N1", "N2", "N3", "H", "A"],
        "composition": {
            "installed": "target-applicable package capabilities",
            "project_set": "installed intersect current project squad",
            "advertised": "short(base entrypoints plus project-set profiles)",
            "disclosed": "base plus selected profile plus selected entrypoint plus explicit expansion",
            "executable": "disclosed intersect Brain authorization/scope/approval",
        },
        "advertised": [{"ref": item["ref"], "kind": item["kind"],
                         "description": item["discovery_description"]}
                        for item in views],
        "views": views,
    }
    lifecycle = (
        {"ref": "lifecycle://session/bootstrap", "event": "session-start",
         "intent": "advertise-short-navigation-and-project-state"},
        {"ref": "lifecycle://session/disclosure-refresh", "event": "selection-change",
         "intent": "compose-logical-view-and-refresh-target-session"},
        {"ref": "lifecycle://execution/gate", "event": "before-operation",
         "intent": "separate-disclosure-from-server-authorization"},
        {"ref": "lifecycle://session/receipt", "event": "interaction-complete",
         "intent": "record-provider-aware-usage-and-logical-view"},
    )
    body = {
        "schema": "oc.installation-plan/1",
        "target": target,
        "scope": "user",
        "input_digest": input_digest,
        "profiles": tuple(item.ref for item in profiles),
        "entrypoints": tuple(item.ref for item in entrypoints),
        "content_placements": tuple(sorted(content_placements,
                                            key=lambda item: (item["kind"], item["ref"],
                                                              item.get("consumer", "")))),
        "mcp_registrations": tuple(server_map[key] for key in sorted(server_map)),
        "operation_filters": tuple(sorted(_dedupe(filters),
                                          key=lambda item: (item["view"], item["server"]))),
        "disclosure": disclosure,
        "lifecycle_bindings": lifecycle,
        "conformance": conformance,
        "degradations": tuple(degradation_list),
        "health": {"intent": "verify-owned-files-native-discovery-and-logical-view-load"},
        "rollback": {"intent": "restore-previous-owned-tree-and-adapter-state"},
    }
    release_digest = _digest(body)
    return InstallationPlan(
        target=body["target"], scope=body["scope"],
        input_digest=body["input_digest"], release_digest=release_digest,
        profiles=body["profiles"], entrypoints=body["entrypoints"],
        content_placements=body["content_placements"],
        mcp_registrations=body["mcp_registrations"],
        operation_filters=body["operation_filters"], disclosure=body["disclosure"],
        lifecycle_bindings=body["lifecycle_bindings"],
        conformance=body["conformance"], degradations=body["degradations"],
        health=body["health"], rollback=body["rollback"],
    )


def _view(ref: str, kind: str, description: str, contents: tuple[str, ...],
          operations, resources, profiles=()) -> dict[str, object]:
    return {
        "ref": ref,
        "kind": kind,
        "discovery_description": description,
        "profiles": list(profiles),
        "contents": list(contents),
        "operations": sorted(item["ref"] for item in operations
                             if not item.get("omitted")),
        "resources": sorted(item["ref"] for item in resources
                            if not item.get("omitted")),
    }


def _filters(view_ref: str, servers, operations, resources) -> list[dict]:
    server_refs = {item["ref"] for item in servers}
    op_by_server: dict[str, list[dict]] = {}
    for item in operations:
        if not item.get("omitted") and item.get("server"):
            op_by_server.setdefault(item["server"], []).append(item)
            server_refs.add(item["server"])
    unfiltered_servers = {
        item["server"] for item in resources
        if not item.get("omitted") and item.get("server")
        and item["ref"].startswith("team://resource/")
        and not any(op.get("connector") == item["ref"] for op in operations)
    }
    out = []
    for server in sorted(server_refs):
        bindings = sorted(op_by_server.get(server, ()), key=lambda item: item["ref"])
        mode = "all" if server in unfiltered_servers else "include" if bindings else "none"
        out.append({
            "view": view_ref,
            "server": server,
            "mode": mode,
            "operations": [item["ref"] for item in bindings],
            "wire_names": [item["wire_name"] for item in bindings],
        })
    return out


def _dedupe(items: list[dict]) -> list[dict]:
    out = {}
    for item in items:
        key = (item["view"], item["server"])
        previous = out.get(key)
        if previous and previous != item:
            raise ValueError(f"conflicting operation filter: {key}")
        out[key] = item
    return list(out.values())


def _digest(value: object) -> str:
    body = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(body).hexdigest()


__all__ = ["REQUIRED_CAPABILITIES", "plan"]
