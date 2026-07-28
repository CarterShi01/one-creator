"""Public read boundary for Infra declarations."""

import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import validate_system  # noqa: E402


class InfraDeclarationError(ValueError):
    pass


def task_backend_specs(system_yaml=None):
    """Return normalized internal provider specs without exposing YAML layout."""
    errors = validate_system.check(system_yaml)
    if errors:
        raise InfraDeclarationError("invalid Infra declaration: %s" % "; ".join(errors))
    document = validate_system.load_system(system_yaml)
    specs = []
    for component in document.get("components") or []:
        if "task-backend" not in (component.get("provides") or []):
            continue
        backend = component["task_backend"]
        spec = {
            "ref": "infra://%s" % component["name"],
            "driver": backend["driver"],
            "protocol": backend["protocol"],
            "capabilities": list(backend.get("capabilities") or []),
            "surface_ref": backend["surface_ref"],
            "capacity": dict(backend.get("capacity") or {"state": "unknown"}),
            "depends_on_refs": list(component.get("depends_on_refs") or []),
        }
        if isinstance(backend.get("stalled_after_sec"), int):
            spec["stalled_after_sec"] = backend["stalled_after_sec"]
        specs.append(spec)
    return sorted(specs, key=lambda spec: spec["ref"])
