"""Compile the bootstrap inputs into a target-specific installation plan.

Since oc_app serves the whole agent interface live over MCP, the plan carries no
profiles, entrypoints, content placements or per-operation filters — only the
one MCP registration, the host-native lifecycle bindings, and target conformance.
"""
from __future__ import annotations

import hashlib
import json

from model.installation_plan import InstallationPlan
from targets.loader import CAPABILITIES, load as load_target


REQUIRED_CAPABILITIES = {"mcp_registration", "lifecycle_bindings"}


def plan(target: str, servers, input_digest: str) -> InstallationPlan:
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
        **({"adapter": adapters[feature]} if capabilities[feature] == "emulated" else {}),
    } for feature in CAPABILITIES)
    degradation_list = [{"feature": item["feature"], "strategy": item["adapter"]}
                        for item in conformance if item["mode"] == "emulated"]
    degradation_list.extend({"feature": item["feature"], "strategy": "unsupported"}
                            for item in conformance if item["mode"] == "unsupported")

    server_map = {server["ref"]: server for server in servers}

    disclosure = {
        "schema": "oc.logical-disclosure/1",
        "layers": ["N0", "N1", "N2", "N3", "H", "A"],
        "composition": {
            "installed": "one live oc_app MCP registration",
            "advertised": "served live by oc_app over MCP (tools, prompts, resources)",
            "disclosed": "oc_app Contexture disclosure, server-side",
            "executable": "disclosed intersect oc_app authorization/scope/approval",
        },
        "advertised": [],
        "views": [],
    }
    lifecycle = (
        {"ref": "lifecycle://session/bootstrap", "event": "session-start",
         "intent": "advertise-short-navigation-and-project-state"},
        {"ref": "lifecycle://execution/gate", "event": "before-operation",
         "intent": "separate-disclosure-from-server-authorization"},
        {"ref": "lifecycle://session/receipt", "event": "interaction-complete",
         "intent": "record-provider-aware-usage"},
    )
    architecture = set(server_map) == {"mcp-server://oc-architecture"}
    body = {
        "schema": "oc.installation-plan/1",
        "target": target,
        "scope": "user",
        "input_digest": input_digest,
        "profiles": ("architecture",) if architecture else (),
        "entrypoints": (),
        "content_placements": (),
        "mcp_registrations": tuple(server_map[key] for key in sorted(server_map)),
        "operation_filters": (),
        "disclosure": disclosure,
        "lifecycle_bindings": () if architecture else lifecycle,
        "conformance": conformance,
        "degradations": tuple(degradation_list),
        "health": {"intent": "verify-owned-files-and-mcp-registration"},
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


def _digest(value: object) -> str:
    body = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(body).hexdigest()


__all__ = ["REQUIRED_CAPABILITIES", "plan"]
