"""Public read boundary for Infra Machine, Hand, Component, and provider declarations."""

import copy
import json
import os

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")
TEAM_HANDS = os.path.join(os.path.dirname(HERE), "team", "core", "hands.yaml")
_STEMS = ("machines", "hands", "components")


class InfraDeclarationError(ValueError):
    pass


def _load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _load_json(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def _raw_model(core_dir=None):
    root = core_dir or CORE
    out = {}
    for stem in _STEMS:
        document = _load_yaml(os.path.join(root, "%s.yaml" % stem))
        out[stem] = [dict(item) for item in (document.get(stem) or [])]
    return out


def validation_errors(core_dir=None, team_hands_path=None):
    root = core_dir or CORE
    errors = []
    documents = {}
    try:
        import jsonschema
    except ImportError:
        return ["jsonschema is required for Infra declaration validation"]

    for stem in _STEMS:
        yaml_path = os.path.join(root, "%s.yaml" % stem)
        schema_path = os.path.join(root, "%s.schema.json" % stem)
        try:
            document = _load_yaml(yaml_path)
            schema = _load_json(schema_path)
            documents[stem] = document
            validator = jsonschema.Draft202012Validator(schema)
            for error in sorted(validator.iter_errors(document), key=lambda item: list(item.path)):
                location = ".".join(str(part) for part in error.path) or "<root>"
                errors.append("%s schema %s: %s" % (stem, location, error.message))
        except (OSError, ValueError, yaml.YAMLError) as exc:
            errors.append("%s declaration unreadable: %s" % (stem, exc))

    if errors:
        return errors

    machines = documents["machines"].get("machines") or []
    hands = documents["hands"].get("hands") or []
    components = documents["components"].get("components") or []

    all_names = []
    for rows in (machines, hands, components):
        all_names.extend(item.get("name") for item in rows if isinstance(item, dict))
    duplicates = sorted({name for name in all_names if all_names.count(name) > 1})
    if duplicates:
        errors.append("duplicate Infra object names: %s" % duplicates)

    machine_refs = {"machine://%s" % item["name"] for item in machines}
    engine_doc = _load_yaml(team_hands_path or TEAM_HANDS)
    engines = set((engine_doc.get("hands") or {}).keys())
    for hand in hands:
        if hand.get("machine_ref") not in machine_refs:
            errors.append("%s references unknown Machine %s" % (hand.get("name"), hand.get("machine_ref")))
        if hand.get("engine") not in engines:
            errors.append("%s references unknown Team engine %s" % (hand.get("name"), hand.get("engine")))

    component_names = {item.get("name") for item in components}
    surface_owners = {}
    for component in components:
        for surface_ref in component.get("surfaces") or []:
            if surface_ref in surface_owners:
                errors.append("surface %s is declared by both %s and %s" % (
                    surface_ref, surface_owners[surface_ref], component.get("name")))
            surface_owners[surface_ref] = component.get("name")

    backend_drivers = {"hermes-kanban"}
    backend_capabilities = {"submit", "cancel", "dependencies", "attempts", "events"}
    for component in components:
        name = component.get("name", "<unknown>")
        provides = set(component.get("provides") or [])
        backend = component.get("task_backend")
        if ("task-backend" in provides) != (backend is not None):
            errors.append("%s must declare provides:task-backend and task_backend together" % name)
        if backend:
            if backend.get("driver") not in backend_drivers:
                errors.append("%s uses unregistered task backend driver %r" % (name, backend.get("driver")))
            unknown = set(backend.get("capabilities") or []) - backend_capabilities
            if unknown:
                errors.append("%s has unknown task backend capabilities %s" % (name, sorted(unknown)))
            dependencies = component.get("depends_on_refs") or []
            if not dependencies:
                errors.append("%s task backend must declare depends_on_refs" % name)
            surface_ref = backend.get("surface_ref")
            owner = surface_owners.get(surface_ref)
            if owner is None:
                errors.append("%s uses undeclared task backend surface %s" % (name, surface_ref))
            elif "infra://%s" % owner not in dependencies:
                errors.append("%s surface owner infra://%s must be a backend dependency" % (name, owner))
        if "task-store" in provides and backend is not None:
            errors.append("%s task store must not masquerade as an execution backend" % name)
        for dependency_ref in component.get("depends_on_refs") or []:
            dependency_name = dependency_ref[len("infra://"):] if dependency_ref.startswith("infra://") else ""
            if dependency_name not in component_names:
                errors.append("%s depends on unknown Component %s" % (name, dependency_ref))
    return errors


def model(core_dir=None, team_hands_path=None):
    errors = validation_errors(core_dir, team_hands_path)
    if errors:
        raise InfraDeclarationError("invalid Infra declaration: %s" % "; ".join(errors))
    return _raw_model(core_dir)


def machines(core_dir=None):
    return copy.deepcopy(model(core_dir)["machines"])


def hands(core_dir=None, team_hands_path=None):
    return copy.deepcopy(model(core_dir, team_hands_path)["hands"])


def components(core_dir=None):
    return copy.deepcopy(model(core_dir)["components"])


def machine_refs(core_dir=None):
    return {"machine://%s" % item["name"] for item in machines(core_dir)}


def hand_refs(core_dir=None, team_hands_path=None):
    return {"hand://%s" % item["name"] for item in hands(core_dir, team_hands_path)}


def resolve(ref, core_dir=None, team_hands_path=None):
    tables = {
        "machine": machines(core_dir),
        "hand": hands(core_dir, team_hands_path),
        "infra": components(core_dir),
    }
    if not isinstance(ref, str) or "://" not in ref:
        raise KeyError(ref)
    scheme, name = ref.split("://", 1)
    for item in tables.get(scheme, []):
        if item.get("name") == name:
            out = copy.deepcopy(item)
            out["ref"] = ref
            return out
    raise KeyError(ref)


def resources(core_dir=None, team_hands_path=None):
    data = model(core_dir, team_hands_path)
    machine_by_ref = {"machine://%s" % item["name"]: item for item in data["machines"]}
    out = []
    for machine in data["machines"]:
        item = copy.deepcopy(machine)
        item.update({"ref": "machine://%s" % machine["name"], "category": "machine"})
        out.append(item)
    for hand in data["hands"]:
        item = copy.deepcopy(hand)
        machine = machine_by_ref[hand["machine_ref"]]
        item.update({
            "ref": "hand://%s" % hand["name"],
            "category": "hand",
            "layer": machine["layer"],
            "platform": machine["platform"],
        })
        out.append(item)
    for component in data["components"]:
        item = copy.deepcopy(component)
        item["ref"] = "infra://%s" % component["name"]
        out.append(item)
    return out


def task_backend_specs(core_dir=None):
    specs = []
    for component in components(core_dir):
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
    return sorted(specs, key=lambda item: item["ref"])
