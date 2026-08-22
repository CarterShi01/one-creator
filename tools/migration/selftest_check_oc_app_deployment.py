#!/usr/bin/env python3
"""Fixture checks for the read-only Contexture deployment acceptance gate."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "check_oc_app_deployment", ROOT / "tools/migration/check_oc_app_deployment.py")
assert SPEC and SPEC.loader
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


def _inspect(*, app_rw: bool = False, framework_source: str | None = None) -> dict:
    return {
        "Config": {"Env": ["PYTHONPATH=/one-creator:/opt/contexture"]},
        "Mounts": [
            {"Destination": gate.APPLICATION_MOUNT, "Source": str(gate.EXPECTED_APPLICATION_SOURCE), "RW": app_rw},
            {"Destination": gate.FRAMEWORK_MOUNT,
             "Source": framework_source or str(gate.EXPECTED_FRAMEWORK_SOURCE), "RW": False},
            {"Destination": gate.STORAGE_MOUNT, "Source": "/storage", "RW": True},
        ],
    }


def _run_factory(*, app_rw: bool = False, framework_source: str | None = None):
    def run(*command):
        if command[:2] == ("docker", "inspect"):
            return subprocess.CompletedProcess(command, 0, json.dumps([_inspect(
                app_rw=app_rw, framework_source=framework_source)]), "")
        if command[:2] == ("docker", "exec"):
            return subprocess.CompletedProcess(command, 0, "11\n", "")
        if command[0] == gate.sys.executable:
            return subprocess.CompletedProcess(command, 0, json.dumps({"ok": True}), "")
        raise AssertionError(command)
    return run


def _invoke(*, app_rw: bool, framework_source: str | None = None) -> tuple[int, dict]:
    previous, gate._run = gate._run, _run_factory(app_rw=app_rw, framework_source=framework_source)
    try:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = gate.main(["--container", "fixture", "--storage-root", "/storage",
                                "--snapshot-root", "/snapshots"])
        return status, json.loads(output.getvalue())
    finally:
        gate._run = previous


def main() -> int:
    status, receipt = _invoke(app_rw=False)
    assert status == 0 and receipt["ok"] and receipt["containers"][0]["application_root_count"] == "11"
    status, receipt = _invoke(app_rw=True)
    assert status == 1 and not receipt["ok"]
    assert "read-only" in receipt["containers"][0]["errors"][0]
    status, receipt = _invoke(app_rw=False, framework_source="/stale/Contexture")
    assert status == 1 and any("expected current revision" in error
                              for error in receipt["containers"][0]["errors"])
    print("oc_app deployment gate: green, writable-code, and stale-framework fixtures pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
