#!/usr/bin/env python3
"""Local-live proof of the locked official Host against a disposable Server.

The test uses an isolated HOME/XDG tree and launches no Harness Session.  It
proves the installed locked Host's real WebSocket registration, sanitized OC
Provider projection and graceful offline transition without touching user
login state or the long-running development Server.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request


ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hands.providers.omnigent.provider import (  # noqa: E402
    OmnigentHandsProvider,
)


IMAGE = (
    "oc.enjoyapier.cloud/contextoctopus/mirror/omnigent-server@"
    "sha256:9a964b9eb9c60122faf4f1fbbcd8e4284029978467dd3056871828c5df5e042f"
)
LOCKED_SHORT = "fc89a3ba"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def executable() -> Path:
    configured = os.environ.get("OC_OMNIGENT_BIN", "").strip()
    candidates = [
        Path(configured).expanduser() if configured else None,
        Path.home() / ".local/bin/omnigent",
        Path(shutil.which("omnigent") or ""),
    ]
    for candidate in candidates:
        if candidate and candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate.resolve()
    raise RuntimeError("locked Omnigent CLI is not installed; run oc omnigent install")


def node_bin() -> Path:
    configured = os.environ.get("OC_OMNIGENT_NODE_BIN", "").strip()
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured).expanduser())
    selected = shutil.which("node")
    if selected:
        candidates.append(Path(selected))
    nvm = Path.home() / ".nvm/versions/node"
    if nvm.is_dir():
        candidates.extend(sorted(nvm.glob("v*/bin/node"), reverse=True))
    for candidate in candidates:
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        result = subprocess.run(
            [str(candidate), "--version"], check=True,
            capture_output=True, text=True,
        ).stdout.strip()
        try:
            if int(result.removeprefix("v").split(".", 1)[0]) >= 22:
                return candidate.resolve()
        except ValueError:
            continue
    raise RuntimeError("Omnigent Host local-live proof requires Node.js 22+")


def wait_health(base: str) -> None:
    # The pinned image performs first-boot imports and SQLite initialization.
    # Twenty seconds was too close to observed cold-start time under a parallel
    # Cockpit build; keep the component proof bounded but give it a real CI
    # startup budget.
    for _ in range(240):
        try:
            with urllib.request.urlopen(base + "/health", timeout=2) as response:  # noqa: S310
                if json.loads(response.read())["status"] == "ok":
                    return
        except Exception:
            time.sleep(0.25)
    raise AssertionError("fixed Omnigent Server did not become healthy")


def main() -> int:
    cli = executable()
    version = subprocess.run(
        [str(cli), "--version"], check=True, capture_output=True, text=True,
    ).stdout.strip()
    if LOCKED_SHORT not in version:
        raise RuntimeError("installed Omnigent CLI disagrees with the source lock")
    node = node_bin()
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    name = "oc-omnigent-host-live-test-" + str(port)
    with tempfile.TemporaryDirectory(prefix="oc-omnigent-host-live-") as directory:
        root = Path(directory)
        environment = os.environ.copy()
        environment.update({
            "HOME": str(root / "home"),
            "XDG_CONFIG_HOME": str(root / "config"),
            "XDG_STATE_HOME": str(root / "state"),
            "XDG_CACHE_HOME": str(root / "cache"),
            "PATH": str(node.parent) + os.pathsep + environment.get("PATH", ""),
        })
        for key in ("HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
            Path(environment[key]).mkdir(parents=True, mode=0o700, exist_ok=True)
        command = [
            "docker", "run", "-d", "--name", name,
            "-p", f"127.0.0.1:{port}:8000",
            "-e", "OMNIGENT_AUTH_ENABLED=0", "-e", "OMNIGENT_LOCAL_SINGLE_USER=1",
            "--entrypoint", "omnigent", IMAGE,
            "server", "--host", "0.0.0.0", "--port", "8000",
            "--database-uri", "sqlite:////tmp/omnigent.db",
            "--artifact-location", "/tmp/artifacts", "--no-open",
        ]
        subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
        try:
            wait_health(base)
            subprocess.run(
                [str(cli), "host", "--server", base, "--background", "--non-interactive"],
                check=True, capture_output=True, text=True, env=environment,
            )
            provider = OmnigentHandsProvider(base, "component-test-token")
            hosts = []
            for _ in range(80):
                hosts = provider.list_hosts()
                if len(hosts) == 1 and hosts[0].online is True:
                    break
                time.sleep(0.25)
            else:
                raise AssertionError("official Host did not become live through Provider HTTP")
            host = hosts[0]
            assert host.ref and host.status == "online"
            assert host.harness_readiness is not None
            assert len(host.harness_readiness) <= 200
            status = subprocess.run(
                [str(cli), "host", "status", "--json"], check=True,
                capture_output=True, text=True, env=environment,
            )
            document = json.loads(status.stdout)
            daemons = document.get("daemons")
            assert isinstance(daemons, list) and len(daemons) == 1
            assert daemons[0].get("host_id") == host.ref
            assert not daemons[0].get("sessions")

            subprocess.run(
                [str(cli), "host", "stop", "--server", base], check=True,
                capture_output=True, text=True, env=environment,
            )
            for _ in range(80):
                current = provider.get_host(host.ref)
                if current.online is False and current.status == "offline":
                    break
                time.sleep(0.25)
            else:
                raise AssertionError("gracefully stopped Host did not become offline")
        finally:
            subprocess.run(
                [str(cli), "host", "stop", "--server", base], check=False,
                capture_output=True, text=True, env=environment,
            )
            subprocess.run(
                ["docker", "rm", "-f", name], cwd=ROOT,
                check=False, capture_output=True, text=True,
            )

    ready = sum(value is True for value in (host.harness_readiness or {}).values())
    print(
        "Omnigent Host fixed image: real WebSocket online/offline and sanitized "
        f"Provider projection pass (harnesses={len(host.harness_readiness or {})}, ready={ready})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
