#!/usr/bin/env python3
"""Focused restore candidate receipt and reversible cutover tests."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.instance import (
    initialize_instance,
    stage_release,
    switch_release,
    write_receipt,
)
from deployment.openviking_bootstrap import OPENVIKING_CLIENT_FILE
from deployment.personal_restore import PersonalRestoreError, validate_probe_receipt
from deployment.release import load_release
from deployment.restore_cutover import (
    RestoreCutoverError,
    execute_restore_cutover,
    plan_restore_cutover,
)
from deployment.tests.selftest_deployment import _personal_release


def _done(command=(), *, returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(command, returncode, stdout, stderr)


def _probe(secret: str | None = None) -> dict:
    value = {
        "schema": "contextoctopus.restore-business-probe/1",
        "ok": True,
        "checks": {
            "account": {"passed": True, "active_owners": 1},
            "project": {"passed": True, "count": 2},
            "work": {"passed": True, "provider_projects": 2, "project_queries": 2},
            "experts": {"passed": True, "count": 4},
            "content": {"passed": True, "root_read": True, "project_queries": 2},
        },
        "credential_disclosed": False,
        "business_content_disclosed": False,
    }
    if secret is not None:
        value["unexpected"] = secret
    return value


def _private_file(path: Path, value: str) -> None:
    path.write_text(value, encoding="utf-8")
    path.chmod(0o600)


def _tree(path: Path, marker: str) -> None:
    path.mkdir(mode=0o700, parents=True)
    (path / "marker").write_text(marker, encoding="utf-8")


def _fixture(root: Path, operation_id: str):
    instance_root = root / "instance"
    initialize_instance(
        instance_root,
        target="local",
        instance_id="1" * 32,
        created_at="2026-10-31T01:00:00Z",
        apply=True,
    )
    source = _personal_release(root)
    release = load_release(source)
    stage_release(instance_root, release, apply=True)
    switch_release(instance_root, release.release_id, apply=True)
    for name in ("oc", "kanboard", "openviking"):
        _tree(instance_root / "data" / name, "old-" + name)
    _private_file(instance_root / "config" / OPENVIKING_CLIENT_FILE, "old-client")

    operation = instance_root / "backups/restores" / operation_id
    operation.mkdir(mode=0o700, parents=True)
    for parent in (instance_root / "backups/restores", operation):
        parent.chmod(0o700)
    _tree(operation / "oc-owned", "new-oc")
    coordination = operation / "oc-owned/providers/openviking/coordination"
    coordination.mkdir(mode=0o700, parents=True)
    for path in (
        operation / "oc-owned/providers",
        operation / "oc-owned/providers/openviking",
        coordination,
    ):
        path.chmod(0o700)
    _tree(operation / "kanboard-owned", "new-kanboard")
    _tree(operation / "openviking-content", "evidence")
    _tree(operation / "candidate/openviking-data", "new-openviking")
    (operation / "candidate").chmod(0o700)

    restore = {
        "schema": "contextoctopus.restore-receipt/1",
        "ok": True,
        "operation_id": operation_id,
        "instance_id": "1" * 32,
        "release_id": release.release_id,
        "isolated": True,
        "overwrites_live_root": False,
        "business_probes": "passed",
        "cutover_allowed": True,
        "owners": [
            {"owner": name, "owner_verified": True, "business_probes": "passed"}
            for name in ("oc-owned", "kanboard-owned", "openviking-content")
        ],
    }
    write_receipt(
        instance_root, f"restore-{operation_id}.json", restore, apply=True,
    )
    docker = root / "docker"
    docker.write_text("#!/bin/sh\n", encoding="utf-8")
    docker.chmod(0o700)
    return instance_root, release, docker


def main() -> None:
    clean = validate_probe_receipt(_done(stdout=json.dumps(_probe())))
    assert clean["ok"] is True
    assert "unexpected" not in clean
    try:
        validate_probe_receipt(_done(stdout=json.dumps(_probe("oc1.secret"))))
    except PersonalRestoreError as error:
        assert str(error) == "candidate-business-probe-receipt-invalid"
    else:
        raise AssertionError("probe receipt retained an undeclared field")

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        operation_id = "a" * 32
        instance_root, _release, docker = _fixture(root, operation_id)
        plan = plan_restore_cutover(instance_root, operation_id)
        assert plan["allowed"] is True
        maintenance_calls = []

        def maintenance(action, *args, **kwargs):
            maintenance_calls.append(action)
            return {"state": "paused-and-drained" if action == "enter" else "resumed"}

        def activate(instance_root, instance, release, docker, runner):
            _private_file(instance_root / "config" / OPENVIKING_CLIENT_FILE, "new-client")
            return {"provider": "openviking", "binding": "fresh", "credential_disclosed": False}

        def runner(command, cwd):
            if "deployment.restore_business_probe" in command:
                return _done(command, stdout=json.dumps(_probe()))
            return _done(command)

        receipt = execute_restore_cutover(
            instance_root,
            operation_id=operation_id,
            confirmed_operation_id=operation_id,
            switched_at="2026-10-31T02:00:00Z",
            docker=docker,
            runner=runner,
            maintenance=maintenance,
            activate_content=activate,
            apply=True,
        )
        assert receipt["status"] == "switched"
        assert receipt["automatic_rollback"] == "not-needed"
        assert maintenance_calls == ["enter", "exit"]
        assert (instance_root / "data/oc/marker").read_text() == "new-oc"
        assert (instance_root / "data/kanboard/marker").read_text() == "new-kanboard"
        assert (instance_root / "data/openviking/marker").read_text() == "new-openviking"
        assert (instance_root / f"backups/restores/{operation_id}/rollback/oc/marker").read_text() == "old-oc"
        assert json.loads((
            instance_root / f"state/receipts/restore-cutover-{operation_id}.json"
        ).read_text())["business_content_disclosed"] is False

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        operation_id = "b" * 32
        instance_root, _release, docker = _fixture(root, operation_id)
        maintenance_calls = []

        def maintenance(action, *args, **kwargs):
            maintenance_calls.append(action)
            return {"state": "paused-and-drained" if action == "enter" else "resumed"}

        def fail_activation(*args, **kwargs):
            raise RuntimeError("injected activation failure")

        def runner(command, cwd):
            if "deployment.restore_business_probe" in command:
                return _done(command, stdout=json.dumps(_probe()))
            return _done(command)

        with patch("deployment.restore_cutover._runtime_environment"):
            try:
                execute_restore_cutover(
                    instance_root,
                    operation_id=operation_id,
                    confirmed_operation_id=operation_id,
                    switched_at="2026-10-31T02:05:00Z",
                    docker=docker,
                    runner=runner,
                    maintenance=maintenance,
                    activate_content=fail_activation,
                    apply=True,
                )
            except RestoreCutoverError as error:
                assert str(error) == "restore-cutover-rolled-back"
                receipt = error.receipt
                assert receipt is not None
                assert receipt["automatic_rollback"] == "passed"
                assert receipt["status"] == "rolled-back"
                assert receipt["original_data_retained"] is True
                assert receipt["original_data_deleted"] is False
            else:
                raise AssertionError("failed cutover was reported successful")
        assert (instance_root / "data/oc/marker").read_text() == "old-oc"
        assert (instance_root / "data/kanboard/marker").read_text() == "old-kanboard"
        assert (instance_root / "data/openviking/marker").read_text() == "old-openviking"
        assert (instance_root / "config" / OPENVIKING_CLIENT_FILE).read_text() == "old-client"
        assert maintenance_calls == ["enter", "exit"]

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        operation_id = "c" * 32
        instance_root, _release, docker = _fixture(root, operation_id)
        maintenance_calls = []

        def fail_before_moves(action, *args, **kwargs):
            maintenance_calls.append(action)
            if action == "enter":
                raise RuntimeError("injected maintenance-entry failure")
            return {"state": "resumed"}

        def runner(command, cwd):
            if "deployment.restore_business_probe" in command:
                return _done(command, stdout=json.dumps(_probe()))
            return _done(command)

        with patch("deployment.restore_cutover._runtime_environment"):
            try:
                execute_restore_cutover(
                    instance_root,
                    operation_id=operation_id,
                    confirmed_operation_id=operation_id,
                    switched_at="2026-10-31T02:10:00Z",
                    docker=docker,
                    runner=runner,
                    maintenance=fail_before_moves,
                    apply=True,
                )
            except RestoreCutoverError as error:
                receipt = error.receipt
                assert receipt is not None
                assert receipt["status"] == "rolled-back"
                assert receipt["automatic_rollback"] == "passed"
            else:
                raise AssertionError("pre-move failure was reported successful")
        assert (instance_root / "data/oc/marker").read_text() == "old-oc"
        assert (instance_root / "data/kanboard/marker").read_text() == "old-kanboard"
        assert (instance_root / "data/openviking/marker").read_text() == "old-openviking"
        assert (instance_root / "config" / OPENVIKING_CLIENT_FILE).read_text() == "old-client"
        assert maintenance_calls == ["enter", "exit"]

    print("ContextOctopus restore cutover selftest: PASS")


if __name__ == "__main__":
    main()
