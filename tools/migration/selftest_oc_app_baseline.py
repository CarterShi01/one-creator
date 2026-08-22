#!/usr/bin/env python3
"""Offline tests for the migration baseline builder."""

from __future__ import annotations

import importlib.util
import json
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("oc_app_baseline", HERE / "oc_app_baseline.py")
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def _catalog(domains: list[dict]) -> dict:
    return {"source_revision": "fixture", "domains": domains}


def _domain(name: str, objects: int, operations: int, resources: int) -> dict:
    return {
        "ref": f"domain://{name}",
        "truth": {"kind": "fixture"},
        "objects": [{"ref": f"domain://{name}/object/{index}"} for index in range(objects)],
        "operations": [{"ref": f"domain://{name}/operation/{index}"} for index in range(operations)],
        "resources": [{"ref": f"domain://{name}/resource/{index}"} for index in range(resources)],
    }


def main() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        source = Path(temporary) / "catalog.json"
        domains = [_domain(f"d{index}", 0, 0, 0) for index in range(11)]
        for index in range(53):
            domains[index % 11]["operations"].append({"ref": f"domain://d{index % 11}/operation/o{index}"})
        for index in range(28):
            domains[index % 11]["resources"].append({"ref": f"domain://d{index % 11}/resource/r{index}"})
        for index in range(18):
            domains[index % 11]["objects"].append({"ref": f"domain://d{index % 11}/object/x{index}"})
        source.write_text(json.dumps(_catalog(domains)), encoding="utf-8")
        result = MODULE.inventory(source)
        assert result["counts"] == MODULE.EXPECTED_COUNTS
        assert [domain["name"] for domain in result["domains"]] == sorted(f"d{index}" for index in range(11))

        changed = _catalog(domains[:-1])
        source.write_text(json.dumps(changed), encoding="utf-8")
        try:
            MODULE.inventory(source)
        except ValueError as error:
            assert "counts changed" in str(error)
        else:
            raise AssertionError("changed catalog must be rejected")
    print("oc_app baseline selftest: PASS")


if __name__ == "__main__":
    main()
