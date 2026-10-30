#!/usr/bin/env python3
"""Verify the isolated Personal runtime command and redaction boundary."""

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

from deployment.instance import initialize_instance, stage_release, switch_release
from deployment.personal_restore import PersonalRestoreCandidate
from deployment.recovery import build_backup_evidence
from deployment.release import load_release
from deployment.restore import execute_restore
from deployment.tests.selftest_deployment import _personal_release, _recovery_receipts


def _done(command=(), *, returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(command, returncode, stdout, stderr)


def _probe() -> dict:
    return {
        "schema": "contextoctopus.restore-business-probe/1",
        "ok": True,
        "checks": {
            "account": {"passed": True, "active_owners": 1},
            "project": {"passed": True, "count": 0},
            "work": {"passed": True, "provider_projects": 0, "project_queries": 0},
            "experts": {"passed": True, "count": 3},
            "content": {"passed": True, "root_read": True, "project_queries": 0},
        },
        "credential_disclosed": False,
        "business_content_disclosed": False,
    }


def _mkdir(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True)
    path.chmod(0o700)


def main() -> None:
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        instance = root / "instance"
        operation = instance / "backups/restores" / ("c" * 32)
        config = instance / "config"
        for path in (instance, instance / "backups", instance / "backups/restores", operation, config):
            _mkdir(path)
        (config / "openviking.json").write_text("{}", encoding="utf-8")
        (config / "openviking.json").chmod(0o600)
        (config / "instance.json").write_text("{}", encoding="utf-8")
        (config / "instance.json").chmod(0o600)
        release = load_release(_personal_release(root))
        docker = root / "docker"
        docker.write_text("#!/bin/sh\n", encoding="utf-8")
        docker.chmod(0o700)
        recovery_config = root / "recovery.json"
        recovery_config.write_text("{}", encoding="utf-8")
        recovery_config.chmod(0o600)
        calls = []

        def runner(command, cwd):
            command = tuple(command)
            calls.append(command)
            if len(command) > 1 and command[1] == "inspect":
                return _done(command, stdout=json.dumps([{
                    "State": {"Running": True, "Health": {"Status": "healthy"}},
                    "NetworkSettings": {"Networks": {
                        "co-restore-cccccccccccc": {"IPAddress": "172.31.0.2"},
                    }},
                }]))
            if "deployment.restore_business_probe" in command:
                return _done(command, stdout=json.dumps(_probe()))
            return _done(command, stdout="fixture")

        generated = {
            "OC_ACCOUNT_SESSION_SECRET": "account-" + "a" * 48,
            "OC_IDENTITY_ASSERTION_SECRET": "identity-" + "b" * 48,
            "OC_KANBOARD_API_TOKEN": "kanboard-" + "c" * 48,
            "OC_OPENVIKING_ACCOUNT_SEED": "seed-" + "d" * 48,
            "OC_OPENVIKING_ROOT_API_KEY": "root-" + "e" * 48,
        }
        user = {
            "OC_OFFICIAL_HOME_ORIGIN": "https://contextoctopus.com",
            "OC_PRIVATE_PUBLIC_ORIGIN": "http://127.0.0.1:8787",
        }
        with (
            patch("deployment.personal_restore.load_openviking_client", return_value="client-" + "f" * 48),
            patch("deployment.personal_restore._destination_approval", return_value="9" * 64),
            patch("deployment.personal_restore.load_config", return_value=user),
            patch("deployment.personal_restore.load_personal_secrets", return_value=generated),
        ):
            candidate = PersonalRestoreCandidate(
                instance_root=instance,
                operation_root=operation,
                release=release,
                repository_root=ROOT,
                recovery_config=recovery_config,
                capture_run_id="1" * 32,
                operation_id="c" * 32,
                instance_id="2" * 32,
                docker=docker,
                runner=runner,
            )
            prepared = candidate.prepare()
            assert prepared["published_ports"] == 0
            assert prepared["network"] == "private-unpublished"
            network_create = next(
                command for command in calls if command[1:3] == ("network", "create")
            )
            assert "--internal" not in network_create
            assert not any("--publish" in command or "-p" in command for command in calls)
            targets = {}
            for owner in ("oc-owned", "kanboard-owned", "openviking-content"):
                targets[owner] = operation / owner
                _mkdir(targets[owner])
            coordination = targets["openviking-content"] / "providers/openviking/coordination"
            for path in (
                targets["openviking-content"] / "providers",
                targets["openviking-content"] / "providers/openviking",
                coordination,
            ):
                _mkdir(path)
            receipt = candidate.probe(targets)
            assert receipt["ok"] is True
            app_environment = candidate.oc_app_environment.read_text()
            assert "OC_STORAGE_ROOT=/var/lib/contextoctopus/storage\n" in app_environment
            assert 'OC_STORAGE_ROOT="' not in app_environment

        flattened = json.dumps(calls)
        arguments = [argument for command in calls for argument in command]
        assert "--internal" not in arguments
        assert "--publish" not in arguments and "-p" not in arguments
        assert "contextoctopus.restore=" + "c" * 32 in flattened
        for secret in (*generated.values(), "client-" + "f" * 48):
            assert secret not in flattened
        assert any("deployment.restore_business_probe" in command for command in calls)
        assert any(command[1:3] == ("network", "rm") for command in calls)
        assert not candidate.created_containers
        assert candidate.network_created is False

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        instance = root / "instance"
        initialize_instance(
            instance,
            target="local",
            instance_id="4" * 32,
            created_at="2026-10-31T03:00:00Z",
            apply=True,
        )
        release = load_release(_personal_release(root))
        stage_release(instance, release, apply=True)
        switch_release(instance, release.release_id, apply=True)
        capture, verifications = _recovery_receipts(release)
        evidence = build_backup_evidence(
            release,
            capture,
            verifications,
            instance_id="4" * 32,
            operation_id="5" * 32,
            verified_at="2026-10-31T03:01:00Z",
        )
        recovery_config = root / "recovery.json"
        recovery_config.write_text("{}", encoding="utf-8")
        recovery_config.chmod(0o600)
        docker = root / "docker"
        docker.write_text("#!/bin/sh\n", encoding="utf-8")
        docker.chmod(0o700)
        candidate_calls = []

        class FakeCandidate:
            def __init__(self, **options):
                self.options = options
                self.destination = options["operation_root"] / "destination.json"
                candidate_calls.append("init")

            def prepare(self):
                candidate = self.options["operation_root"] / "candidate"
                _mkdir(candidate)
                _mkdir(candidate / "openviking-data")
                candidate_calls.append("prepare")

            def restore_destination(self):
                candidate_calls.append("destination")
                return self.destination, "8" * 64

            def probe(self, targets):
                assert set(targets) == {"oc-owned", "kanboard-owned", "openviking-content"}
                candidate_calls.append("probe")
                return _probe()

            def cleanup(self):
                candidate_calls.append("cleanup")

        restored_commands = []

        def restore_runner(command, cwd):
            restored_commands.append(tuple(command))
            owner = command[command.index("--job") + 1]
            target = Path(command[command.index("--target") + 1])
            _mkdir(target)
            if owner == "openviking-content":
                coordination = target / "providers/openviking/coordination"
                for path in (target / "providers", target / "providers/openviking", coordination):
                    _mkdir(path)
                assert "--restore-destination" in command
                assert command[command.index("--approve-destination") + 1] == "8" * 64
            receipt = {
                "schema": "oc.ops-recovery-receipt/1",
                "run_id": {"oc-owned": "6", "kanboard-owned": "7", "openviking-content": "8"}[owner] * 32,
                "source_run_id": evidence["capture_run_id"],
                "action": "restore",
                "ok": True,
                "status": "success",
                "jobs": [{
                    "job_id": owner,
                    "capture_run_id": evidence["capture_run_id"],
                    "status": "verified",
                    "decrypted_verified": True,
                    "restored": True,
                    "verification_level": "isolated-owner-restore",
                }],
            }
            return _done(command, stdout=json.dumps(receipt))

        restored = execute_restore(
            instance,
            recovery_config,
            ROOT,
            evidence,
            operation_id="9" * 32,
            restored_at="2026-10-31T03:02:00Z",
            docker=docker,
            runner=restore_runner,
            candidate_factory=FakeCandidate,
            apply=True,
        )
        assert restored["ok"] is True
        assert restored["business_probes"] == "passed"
        assert restored["cutover_allowed"] is True
        assert restored["candidate"]["state"] == "verified-and-stopped"
        assert candidate_calls == ["init", "prepare", "destination", "probe"]
        assert len(restored_commands) == 3

    print("ContextOctopus Personal restore candidate selftest: PASS")


if __name__ == "__main__":
    main()
