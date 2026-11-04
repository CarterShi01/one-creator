"""Fail-closed checks for Contexture Node Catalog adoption in One Creator."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

from contexture.introspection import canonical_digest
from contexture.server import compile_application
from jsonschema import Draft202012Validator

from oc_app.architecture import ArchitectureSourceContributor, compile_architecture
from oc_app.architecture.sources import BY_KEY, NODE_SOURCE_KEYS
from oc_app.bootstrap.application import app as runtime_app


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CATALOG_SCHEMA = (
    REPOSITORY_ROOT / "vendor/contexture/spec/node-catalog.schema.json"
)
ROLE_MAP = REPOSITORY_ROOT / "cockpit/panel/resources/role-map/current.v2.json"


def _catalogs() -> tuple[dict[str, Any], dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="oc-node-catalog-") as directory, \
            patch.dict(os.environ, {"OC_STORAGE_ROOT": directory}):
        runtime = compile_application(runtime_app)
    architecture = compile_architecture()
    return (
        runtime.catalog(view="model", detail="definition").snapshot().as_json(),
        architecture.catalog(
            view="model",
            detail="definition",
            contributors=(ArchitectureSourceContributor(),),
        ).snapshot().as_json(),
    )


def _assert_digest(value: dict[str, Any], label: str) -> None:
    body = {key: item for key, item in value.items() if key != "content_digest"}
    actual = canonical_digest(body)
    assert value["content_digest"] == actual, (
        f"{label} digest mismatch: {value['content_digest']} != {actual}"
    )


def _expected_sources(ref: str) -> dict[str, Any]:
    return {
        "items": [
            {
                "key": BY_KEY[key].key,
                "owner": BY_KEY[key].owner,
                "classification": BY_KEY[key].classification,
                "source": BY_KEY[key].source,
            }
            for key in NODE_SOURCE_KEYS[ref]
        ]
    }


def check() -> None:
    schema = json.loads(CATALOG_SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    validator.check_schema(schema)

    runtime, architecture = _catalogs()
    for label, catalog in (("runtime", runtime), ("architecture", architecture)):
        validator.validate(catalog)
        _assert_digest(catalog, label)
        refs = [node["ref"] for node in catalog["nodes"]]
        assert len(refs) == len(set(refs)), f"{label} catalog has duplicate refs"
        assert set(catalog["roots"]) <= set(refs)
        for kind in ("role", "skill", "tool"):
            assert catalog["counts"][kind] == sum(
                node["kind"] == kind for node in catalog["nodes"]
            )

    assert runtime["application"]["mode"] == "runtime"
    assert runtime["application"]["execution_bound"] is True
    assert all(node["extensions"] == {} for node in runtime["nodes"])
    runtime_tools = [node for node in runtime["nodes"] if node["kind"] == "tool"]
    assert runtime_tools and all(
        node["tool"]["execution_available"] is True for node in runtime_tools
    )

    assert architecture["application"]["mode"] == "disclosure-only"
    assert architecture["application"]["execution_bound"] is False
    assert {node["ref"] for node in architecture["nodes"]} == set(NODE_SOURCE_KEYS)
    for node in architecture["nodes"]:
        assert node["extensions"] == {
            "one-creator/source": _expected_sources(node["ref"])
        }
        if node["kind"] == "tool":
            assert node["tool"] == {"execution_available": False}

    role_map = json.loads(ROLE_MAP.read_text(encoding="utf-8"))
    assert role_map["schema"] == "oc.mcp-role-map/2"
    _assert_digest(role_map, "role map")
    surfaces = {surface["id"]: surface for surface in role_map["surfaces"]}
    assert set(surfaces) == {"runtime", "architecture"}
    assert surfaces["runtime"]["catalog"] == runtime
    assert surfaces["architecture"]["catalog"] == architecture
    assert surfaces["runtime"]["execution"] == "runtime"
    assert surfaces["architecture"]["execution"] == "disclosure-only"


def main() -> int:
    check()
    print(
        "One Creator Node Catalog: schema, digests, execution boundary, "
        "source projection, and generated v2 artifact pass"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
