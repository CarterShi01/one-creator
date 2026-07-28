"""Public Infra resolver for logical Task backend providers."""

import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from infra import api as infra_api  # noqa: E402


class TaskBackendResolutionError(LookupError):
    pass


def provider_descriptor(spec, health="unknown"):
    capacity = spec.get("capacity") or {"state": "unknown"}
    result = {
        "ref": spec["ref"],
        "driver": spec["driver"],
        "protocol": spec["protocol"],
        "capabilities": list(spec.get("capabilities") or []),
        "surface_ref": spec["surface_ref"],
        "health": health if health in ("ok", "red", "unknown") else "unknown",
        "capacity": {"state": capacity.get("state", "unknown")},
    }
    if isinstance(capacity.get("max_active"), int):
        result["capacity"]["max_active"] = capacity["max_active"]
    if isinstance(spec.get("stalled_after_sec"), int):
        result["stalled_after_sec"] = spec["stalled_after_sec"]
    return result


def provider_health(spec, component_health):
    states = [component_health.get(ref[len("infra://"):], "unknown")
              for ref in spec.get("depends_on_refs") or []]
    if any(state == "red" for state in states):
        return "red"
    if states and all(state == "ok" for state in states):
        return "ok"
    return "unknown"


def task_backends(core_dir=None, component_health=None):
    health = component_health or {}
    try:
        specs = infra_api.task_backend_specs(core_dir)
    except infra_api.InfraDeclarationError as error:
        raise TaskBackendResolutionError(str(error)) from error
    return [provider_descriptor(spec, provider_health(spec, health)) for spec in specs]


def resolve_task_backend(backend_ref, required_capabilities=(), core_dir=None, component_health=None):
    matches = [provider for provider in task_backends(core_dir, component_health)
               if provider["ref"] == backend_ref]
    if not matches:
        raise TaskBackendResolutionError("Task backend not found: %s" % backend_ref)
    provider = matches[0]
    missing = sorted(set(required_capabilities) - set(provider["capabilities"]))
    if missing:
        raise TaskBackendResolutionError("Task backend %s lacks capabilities %s" % (backend_ref, missing))
    return provider
