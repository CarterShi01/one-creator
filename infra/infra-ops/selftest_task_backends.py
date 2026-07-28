#!/usr/bin/env python3
"""P2 regression gate for logical Task backend providers."""

import copy
import os
import shutil
import sys
import tempfile

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from infra import api as infra_api  # noqa: E402
import infra_view  # noqa: E402
import task_backend_resolver as resolver  # noqa: E402
import validate  # noqa: E402

BRAIN_GATE = os.path.join(REPO, "brain-mcp", "gate")
if BRAIN_GATE not in sys.path:
    sys.path.insert(0, BRAIN_GATE)
import egress  # noqa: E402


def _write(model):
    directory = tempfile.mkdtemp()
    for stem in ("machines", "hands", "components"):
        shutil.copy(os.path.join(REPO, "infra", "core", "%s.schema.json" % stem), directory)
        with open(os.path.join(directory, "%s.yaml" % stem), "w", encoding="utf-8") as stream:
            yaml.safe_dump({"schema_version": 1, stem: model.get(stem) or []}, stream, sort_keys=False)
    return directory


def main():
    errors = validate.check()
    assert not errors, errors
    provider = resolver.resolve_task_backend(
        "infra://hermes-kanban", required_capabilities=("submit", "events"))
    assert provider["driver"] == "hermes-kanban"
    assert provider["protocol"] == "oc-task-backend/v1"
    assert provider["health"] == "unknown"
    assert provider["capacity"] == {"state": "unknown"}
    assert "depends_on_refs" not in provider
    assert not any(key in provider for key in ("endpoint", "credentials", "token"))
    tainted = dict(provider, endpoint="http://private", credentials="secret", token="secret")
    projected = egress.infra_capability({"name": "hermes-kanban", "task_backend": tainted})
    assert not any(key in projected["task_backend"] for key in ("endpoint", "credentials", "token"))

    provider = resolver.resolve_task_backend(
        "infra://hermes-kanban",
        component_health={"hermes-agent": "ok", "kanban-db": "ok", "hermes-webui": "ok"},
    )
    assert provider["health"] == "ok"
    provider = resolver.resolve_task_backend(
        "infra://hermes-kanban",
        component_health={"hermes-agent": "ok", "kanban-db": "red", "hermes-webui": "ok"},
    )
    assert provider["health"] == "red"

    document = infra_api.model()
    backend_component = next(c for c in document["components"] if c["name"] == "hermes-kanban")
    for field, value in (
        ("driver", "not-registered"),
        ("capabilities", ["submit", "invented"]),
        ("surface_ref", "https://private.example.invalid/backend"),
    ):
        bad = copy.deepcopy(document)
        target = next(c for c in bad["components"] if c["name"] == backend_component["name"])
        target["task_backend"][field] = value
        assert validate.check(_write(bad)), field

    unknown_surface = copy.deepcopy(document)
    target = next(c for c in unknown_surface["components"] if c["name"] == "hermes-kanban")
    target["task_backend"]["surface_ref"] = "hermes-webui://unknown"
    assert any("undeclared" in error for error in validate.check(_write(unknown_surface)))

    missing_dependency = copy.deepcopy(document)
    target = next(c for c in missing_dependency["components"] if c["name"] == "hermes-kanban")
    target["depends_on_refs"].append("infra://missing")
    assert any("unknown Component" in error for error in validate.check(_write(missing_dependency)))

    fixture = {
        "machines": [{
            "name": "fixture-host", "title": "Fixture Host", "description": "test",
            "platform": "linux", "machine_type": "virtual", "layer": "host", "area": "x",
            "trust_zone": "test", "declared_in": "fixture", "critical": False,
            "doctor": {"check": "declared"}, "recovery": {"how": "restore", "data": "none"},
        }],
        "hands": [],
        "components": [
            {"name": "dep", "layer": "host", "area": "x", "category": "mechanism",
             "domain": "runtime-substrate", "critical": False, "doctor": {"check": "path:nope"},
             "recovery": {"how": "restore", "data": "none"}},
            {"name": "hermes-webui", "layer": "host", "area": "x", "category": "mechanism",
             "domain": "runtime-substrate", "critical": False, "doctor": {"check": "declared"},
             "recovery": {"how": "restore", "data": "none"}, "surfaces": ["hermes-webui://fixture"]},
            {"name": "provider", "layer": "host", "area": "x", "category": "mechanism",
             "domain": "runtime-substrate", "critical": False, "doctor": {"check": "declared"},
             "recovery": {"how": "restore", "data": "none"}, "provides": ["task-backend"],
             "depends_on_refs": ["infra://dep", "infra://hermes-webui"],
             "task_backend": {"driver": "hermes-kanban", "protocol": "oc-task-backend/v1",
                              "capabilities": ["submit"], "surface_ref": "hermes-webui://fixture",
                              "capacity": {"state": "unknown"}}},
        ],
    }
    view = infra_view.build(_write(fixture), live=True)
    projected = next(row for row in view["buckets"]["mechanism"] if row["name"] == "provider")
    assert projected["task_backend"]["health"] == "red"
    assert "depends_on_refs" not in projected
    assert "depends_on_refs" not in projected["task_backend"]
    print("PASS Infra Task backend providers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
