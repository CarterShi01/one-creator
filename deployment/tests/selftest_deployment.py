#!/usr/bin/env python3
"""Offline tests for ContextOctopus deployment plans and host checks."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment import contextoctopus  # noqa: E402
from deployment.doctor import run_doctor  # noqa: E402
from deployment.model import DOCTOR_SCHEMA, PLAN_SCHEMA, build_plan  # noqa: E402


def _done(command, returncode=0, stdout=""):
    return subprocess.CompletedProcess(command, returncode, stdout, "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="contextoctopus-deployment-") as raw:
        root = Path(raw)
        local = build_plan("local", root / "instance")
        cloud = build_plan("recommended-cloud", Path("/opt/contextoctopus"))
        existing = build_plan("existing-server", Path("/srv/contextoctopus"))

        assert local.to_dict()["schema"] == PLAN_SCHEMA
        assert {local.to_dict()["profile"], cloud.to_dict()["profile"], existing.to_dict()["profile"]} == {"personal"}
        assert local.ingress == "loopback-only"
        assert cloud.required_ports == (("0.0.0.0", 80), ("0.0.0.0", 443))
        assert existing.required_ports == ()
        assert existing.agent_connection == "remote-distribution"
        assert local.to_dict()["release"]["reason"] == "personal-runtime-not-published"
        assert "install" in local.to_dict()["included_lifecycle"]
        assert local.to_dict()["steps"] == [
            "doctor", "install", "first-run-owner", "connect-agent", "use",
        ]

        try:
            build_plan("not-a-target", root / "instance")
        except ValueError as error:
            assert "unknown deployment target" in str(error)
        else:
            raise AssertionError("unknown target was accepted")
        try:
            build_plan("local", Path("relative"))
        except ValueError as error:
            assert "absolute" in str(error)
        else:
            raise AssertionError("relative root was accepted")

        def runner(command):
            if command[1:3] == ("version", "--format"):
                return _done(command, stdout="27.5.1\n")
            if command[1:3] == ("compose", "version"):
                return _done(command, stdout="2.32.4\n")
            raise AssertionError(command)

        with mock.patch("deployment.doctor.platform.system", return_value="Linux"), mock.patch(
            "deployment.doctor.platform.machine", return_value="x86_64"
        ), mock.patch("deployment.doctor.os.cpu_count", return_value=8), mock.patch(
            "deployment.doctor._memory_bytes", return_value=32 * 1024 ** 3
        ), mock.patch("deployment.doctor.shutil.disk_usage") as disk, mock.patch(
            "deployment.doctor.shutil.which", return_value="/usr/bin/docker"
        ):
            disk.return_value = mock.Mock(free=100 * 1024 ** 3)
            healthy = run_doctor(
                local, runner=runner, port_checker=lambda host, port: True,
                release_available=True,
            )
            assert healthy["schema"] == DOCTOR_SCHEMA
            assert healthy["read_only"] is True
            assert healthy["host_ready"] is True
            assert healthy["install_ready"] is True
            assert healthy["failures"] == []

            gated = run_doctor(local, runner=runner, port_checker=lambda host, port: True)
            assert gated["host_ready"] is True
            assert gated["install_ready"] is False
            assert gated["failures"] == ["personal-release"]

            occupied = run_doctor(
                existing,
                runner=runner,
                port_checker=lambda host, port: port not in {80, 443, 8932},
                release_available=True,
            )
            assert occupied["host_ready"] is False
            assert "port-8932" in occupied["failures"]
            ingress = next(check for check in occupied["checks"] if check["id"] == "existing-ingress")
            assert ingress["status"] == "warn"
            assert ingress["observed"] == {"occupied_ports": [80, 443]}

        with mock.patch("deployment.doctor.platform.system", return_value="Darwin"), mock.patch(
            "deployment.doctor.platform.machine", return_value="arm64"
        ), mock.patch("deployment.doctor.os.cpu_count", return_value=2), mock.patch(
            "deployment.doctor._memory_bytes", return_value=8 * 1024 ** 3
        ), mock.patch("deployment.doctor.shutil.disk_usage") as disk, mock.patch(
            "deployment.doctor.shutil.which", return_value=None
        ):
            disk.return_value = mock.Mock(free=21 * 1024 ** 3)
            desktop = run_doctor(local, port_checker=lambda host, port: True)
            assert desktop["host_ready"] is False
            assert set(desktop["warnings"]) >= {"cpu", "memory", "disk"}
            assert "docker-cli" in desktop["failures"]

        with mock.patch("deployment.contextoctopus.Path.home", return_value=root):
            with mock.patch("builtins.print") as output:
                assert contextoctopus.main(["plan", "--target", "local", "--json"]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == PLAN_SCHEMA
                assert emitted["instance_root"] == str(root / ".contextoctopus" / "instance")

    print("ContextOctopus deployment selftest: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
