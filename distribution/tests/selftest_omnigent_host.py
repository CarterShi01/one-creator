#!/usr/bin/env python3
"""Pinned Omnigent Host lifecycle uses only upstream public CLI commands."""

from __future__ import annotations

import json
import io
import stat
import subprocess
import tempfile
import os
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from distribution.client.omnigent_host import (
    HostLifecycle,
    UPSTREAM_COMMIT,
    host_ref_from_status,
    link_runtime_host,
    load_server,
    normalize_machine_ref,
    normalize_server_url,
)


class FakeRun:
    def __init__(self, *, node_version: str = "v24.7.0") -> None:
        self.calls: list[list[str]] = []
        self.node_version = node_version
        self.node_versions: dict[str, str] = {}

    def __call__(self, command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        self.calls.append(command)
        stdout = ""
        if command[-2:] == ["rev-parse", "HEAD"]:
            stdout = UPSTREAM_COMMIT + "\n"
        elif command[-2:] == ["status", "--porcelain"]:
            stdout = ""
        elif command[-1:] == ["--version"]:
            stdout = (
                self.node_versions.get(command[0], self.node_version) + "\n"
                if Path(command[0]).name == "node"
                else "omnigent 0.14.0\n"
            )
        elif "status" in command and "--json" in command:
            stdout = json.dumps({"daemons": [{
                "server_url": "https://runtime.example.test",
                "host_id": "host_explicit_1",
                "process": "online",
                "host_status": "online",
                "log_path": "/private/host.log",
                "error": "private upstream response",
                "sessions": [{
                    "id": "session_1", "runner_id": "runner_1", "status": "idle",
                    "title": "private title", "workspace": "/private/workspace",
                }],
            }]})
        elif command[-3:] == ["tool", "dir", "--bin"]:
            stdout = "/not/needed\n"
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")


def private(path: Path) -> bool:
    return stat.S_IMODE(path.stat().st_mode) == 0o600


def main() -> int:
    assert normalize_server_url(" https://runtime.example.test/base/ ") == (
        "https://runtime.example.test/base"
    )
    for invalid in (
        "runtime.example.test",
        "ftp://runtime.example.test",
        "https://user:secret@runtime.example.test",
        "https://runtime.example.test/?token=secret",
        "https://runtime.example.test/#fragment",
    ):
        try:
            normalize_server_url(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe Server URL accepted: {invalid}")
    assert normalize_machine_ref("machine://core-host") == "machine://core-host"
    for invalid_machine in ("core-host", "machine://Core", "machine://bad/path"):
        try:
            normalize_machine_ref(invalid_machine)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe Machine ref accepted: {invalid_machine}")
    assert host_ref_from_status(json.dumps({"daemons": [{
        "server_url": "https://runtime.example.test/", "host_id": "host_1",
    }]}), server="https://runtime.example.test") == "host_1"

    with tempfile.TemporaryDirectory(prefix="oc-omnigent-host-") as temporary:
        base = Path(temporary)
        client_root = base / "client"
        (client_root / "credentials").mkdir(parents=True)
        (client_root / "app-base-url").write_text("https://oc.example.test\n")
        (client_root / "credentials" / "client-device").write_text("oc-client-token\n")
        os.chmod(client_root / "app-base-url", 0o600)
        os.chmod(client_root / "credentials" / "client-device", 0o600)
        seen_request: dict[str, str] = {}

        def oc_transport(request, timeout: float):
            seen_request.update(
                url=request.full_url,
                authorization=str(request.get_header("Authorization")),
                body=bytes(request.data or b"").decode(),
                timeout=str(timeout),
            )
            return 200, json.dumps({"created": True, "link": {
                "provider_host_ref": "host_explicit_1",
                "machine_ref": "machine://core-host",
            }}).encode()

        with patch.dict(os.environ, {"OC_TOKEN": "must-not-be-forwarded"}):
            response = link_runtime_host(
                "host_explicit_1", "machine://core-host",
                client_root=client_root, transport=oc_transport,
            )
        assert response["created"] is True
        assert seen_request["url"] == "https://oc.example.test/v1/hands/host-links"
        assert seen_request["authorization"] == "Bearer oc-client-token"
        assert "must-not-be-forwarded" not in json.dumps(seen_request)

        state = base / "installations" / "omnigent-host" / "user.json"
        config = base / "components" / "omnigent-host" / "config.json"
        source = base / "omnigent"
        source.mkdir(); (source / "pyproject.toml").write_text("[project]\nname='omnigent'\n")
        fake = FakeRun()
        lifecycle = HostLifecycle(
            state_path=state,
            config_path=config,
            binary_override="/tools/omnigent",
            run=fake,
            runtime_linker=lambda host_ref, machine_ref: {
                "link": {"provider_host_ref": host_ref, "machine_ref": machine_ref}
            },
        )

        def which(name: str) -> str | None:
            return {
                "uv": "/tools/uv", "node": "/tools/node",
                "omnigent": "/tools/omnigent",
            }.get(name)

        with patch("distribution.client.omnigent_host.shutil.which", side_effect=which):
            lifecycle.install(source=str(source))
            receipt = json.loads(state.read_text())
            assert receipt["upstream_commit"] == UPSTREAM_COMMIT
            assert receipt["activation"] == "disabled"
            assert receipt["source_kind"] == "locked-local-tree"
            assert private(state)
            assert ["/tools/uv", "tool", "install", "--python", "3.12", str(source)] in fake.calls

            lifecycle.login("https://runtime.example.test/")
            assert load_server(config) == "https://runtime.example.test"
            assert private(config)
            assert fake.calls[-1] == [
                "/tools/omnigent", "login", "https://runtime.example.test"
            ]

            calls_before_launch = len(fake.calls)
            lifecycle.launch_agent("pi", ["--resume"])
            assert len(fake.calls) == calls_before_launch + 1
            assert fake.calls[-1] == [
                "/tools/omnigent", "pi", "--server",
                "https://runtime.example.test", "--resume",
            ]

            lifecycle.pair("https://runtime.example.test", non_interactive=True)
            assert fake.calls[-1] == [
                "/tools/omnigent", "host", "enable", "--server",
                "https://runtime.example.test", "--non-interactive",
            ]
            assert json.loads(state.read_text())["activation"] == "enabled"

            lifecycle.pair(
                "https://runtime.example.test", non_interactive=True,
                machine_ref="machine://core-host",
            )
            linked = json.loads(state.read_text())
            assert linked["link_state"] == "linked"
            assert linked["provider_host_ref"] == "host_explicit_1"
            assert linked["machine_ref"] == "machine://core-host"

            lifecycle.install(source=str(source))
            assert json.loads(state.read_text())["activation"] == "enabled", (
                "package convergence must preserve a paired Host activation receipt"
            )
            assert json.loads(state.read_text())["link_state"] == "linked", (
                "package convergence must preserve the explicit Host/Machine link receipt"
            )
            assert any(
                call[:5] == ["/tools/uv", "tool", "install", "--python", "3.12"]
                and "--force" in call and str(source) == call[-1]
                for call in fake.calls
            ), "an OC-owned repeated install must converge the pinned tool"

            output = io.StringIO()
            with redirect_stdout(output):
                lifecycle.status("https://runtime.example.test", json_output=True)
            assert fake.calls[-1] == [
                "/tools/omnigent", "host", "status", "--server",
                "https://runtime.example.test", "--json",
            ]
            safe = json.loads(output.getvalue())
            assert "sessions" not in safe["daemons"][0]
            assert "/private/" not in output.getvalue()
            assert safe["daemons"][0]["error"] == "upstream_status_error"
            output = io.StringIO()
            with redirect_stdout(output):
                lifecycle.status(
                    "https://runtime.example.test", json_output=False, sessions=True,
                )
            assert fake.calls[-1][-2:] == ["--sessions", "--json"]
            assert "Session session_1: runner=runner_1 status=idle" in output.getvalue()
            assert "private title" not in output.getvalue()
            assert "/private/" not in output.getvalue()
            output = io.StringIO()
            with redirect_stdout(output):
                lifecycle.status(
                    "https://runtime.example.test", json_output=True, sessions=True,
                )
            assert fake.calls[-1][-2:] == ["--sessions", "--json"]
            assert json.loads(output.getvalue())["daemons"][0]["sessions"] == [{
                "id": "session_1", "runner_id": "runner_1", "status": "idle",
            }]
            assert "private title" not in output.getvalue()
            # Some deployments intentionally deny a Host CLI global status
            # read while OC's server-side Provider credential can still verify
            # and link that Host. A declared Machine makes that server-side
            # link the continuation gate; the live process is never restarted.
            output = io.StringIO()
            with redirect_stdout(output):
                lifecycle.connect(
                    "https://runtime.example.test",
                    machine_ref="machine://core-host",
                    preserve_existing=True,
                )
            assert "OC 已完成机器关联" in output.getvalue()
            assert not any("enable" in call for call in fake.calls[-3:])
            output = io.StringIO()
            with redirect_stdout(output):
                lifecycle.connect(
                    "https://runtime.example.test", preserve_existing=True,
                )
            assert "运行真相请在 Cockpit 核对" in output.getvalue()
            assert not any("enable" in call for call in fake.calls[-3:])
            lifecycle.logs(lines=17, follow=False, list_only=True)
            assert fake.calls[-1] == [
                "/tools/omnigent", "debug", "logs", "--type", "host",
                "--lines", "17", "--list",
            ]

            lifecycle.stop("https://runtime.example.test")
            assert fake.calls[-2:] == [
                ["/tools/omnigent", "host", "stop", "--server", "https://runtime.example.test"],
                ["/tools/omnigent", "host", "disable"],
            ]
            assert json.loads(state.read_text())["activation"] == "disabled"

            archived = lifecycle.leave("https://runtime.example.test")
            assert archived is not None and archived.is_file() and not state.exists()
            assert config.is_file(), "OC leave must preserve the Server target"
            removal = json.loads(archived.read_text())["removal"]
            assert removal["auth_and_provider_data_preserved"] is True
            assert ["/tools/uv", "tool", "uninstall", "omnigent"] in fake.calls

        wheel = base / "omnigent-0.14.0-py3-none-any.whl"
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr(
                "omnigent-0.14.0.dist-info/METADATA",
                "Metadata-Version: 2.4\nName: omnigent\nVersion: 0.14.0\n",
            )
        wheel_state = base / "installations" / "omnigent-host-wheel" / "user.json"
        wheel_lifecycle = HostLifecycle(
            wheel_state, config, "/tools/omnigent", fake,
        )
        with patch("distribution.client.omnigent_host.shutil.which", side_effect=which):
            wheel_lifecycle.install(wheel=str(wheel))
            wheel_receipt = json.loads(wheel_state.read_text())
            assert wheel_receipt["source_kind"] == "oc-runtime-wheel"
            assert len(wheel_receipt["artifact_sha256"]) == 64
            assert wheel_receipt["artifact_path"] == str(wheel)
            assert any(call[-1] == wheel.as_uri() for call in fake.calls)
            try:
                wheel_lifecycle.install(source=str(source), wheel=str(wheel))
            except ValueError as error:
                assert "either" in str(error)
            else:
                raise AssertionError("source and wheel were accepted together")

        failed_state = base / "installations" / "omnigent-host-failed" / "user.json"
        failed = HostLifecycle(
            state_path=failed_state, config_path=config,
            binary_override="/tools/omnigent", run=fake,
            runtime_linker=lambda *_: (_ for _ in ()).throw(RuntimeError("OC unavailable")),
        )
        with patch("distribution.client.omnigent_host.shutil.which", side_effect=which):
            failed.install(source=str(source))
            try:
                failed.pair(
                    "https://runtime.example.test", non_interactive=True,
                    machine_ref="machine://core-host",
                )
            except RuntimeError as error:
                assert "Host is enabled" in str(error)
            else:
                raise AssertionError("a failed OC Host link was reported as success")
        failed_receipt = json.loads(failed_state.read_text())
        assert failed_receipt["activation"] == "enabled"
        assert failed_receipt["link_state"] == "failed"
        assert failed_receipt["link_error_type"] == "RuntimeError"

        unowned = HostLifecycle(base / "missing.json", config, "/tools/omnigent", fake)
        try:
            unowned.leave("https://runtime.example.test")
        except RuntimeError as exc:
            assert "refusing" in str(exc)
        else:
            raise AssertionError("unowned Omnigent tool was eligible for removal")

        old_node = FakeRun(node_version="v20.20.2")
        incompatible = HostLifecycle(
            base / "old-node.json", config, "/tools/omnigent", old_node,
            node_search_roots=(),
        )
        with patch("distribution.client.omnigent_host.shutil.which", side_effect=which):
            try:
                incompatible.install(source=str(source))
            except RuntimeError as error:
                assert "Node.js 22" in str(error)
            else:
                raise AssertionError("an incompatible Node.js version reached Omnigent install")
        assert not any(call and call[0] == "/tools/uv" for call in old_node.calls)
        with patch("distribution.client.omnigent_host.shutil.which", side_effect=which):
            try:
                incompatible.pair(
                    "https://runtime.example.test", non_interactive=True,
                )
            except RuntimeError as error:
                assert "Node.js 22" in str(error)
            else:
                raise AssertionError("an incompatible activation PATH reached host enable")
        assert not any("enable" in call for call in old_node.calls)

        nvm_root = base / "nvm" / "versions" / "node"
        compatible_node = nvm_root / "v22.23.2" / "bin" / "node"
        compatible_node.parent.mkdir(parents=True)
        compatible_node.write_text("#!/bin/sh\n")
        compatible_node.chmod(0o700)
        fallback_run = FakeRun(node_version="v20.20.2")
        fallback_run.node_versions[str(compatible_node)] = "v22.23.2"
        fallback = HostLifecycle(
            base / "fallback-node.json", config, "/tools/omnigent", fallback_run,
            node_search_roots=(nvm_root,),
        )
        with patch("distribution.client.omnigent_host.shutil.which", side_effect=which), \
             patch.dict(os.environ, {"PATH": "/tools:/usr/bin"}):
            assert fallback._require_node() == "v22.23.2"
            assert os.environ["PATH"].split(os.pathsep)[0] == str(
                compatible_node.resolve().parent
            )

    print("Omnigent Host lifecycle: pin, public CLI delegation, private receipt, safe leave pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
