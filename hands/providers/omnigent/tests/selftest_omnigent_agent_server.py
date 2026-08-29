#!/usr/bin/env python3
"""Disposable component proof for official `server --agent` deployment."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import yaml


ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hands.runner.oc_runner.hands_client import OmnigentSessionClient  # noqa: E402

IMAGE = "one-creator/omnigent-server:8ad8c7bd7"
SCRIPT = Path(__file__).resolve().parents[1] / "operations" / "omnigent-agent-spec.py"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=3) as response:  # noqa: S310 - loopback test
        return response.read(2 * 1024 * 1024 + 1)


loader = importlib.util.spec_from_file_location("oc_omnigent_agent_spec", SCRIPT)
module = importlib.util.module_from_spec(loader)
assert loader.loader is not None
loader.loader.exec_module(module)

with tempfile.TemporaryDirectory(prefix="oc-omnigent-agent-server-") as directory:
    root = Path(directory)
    source = root / "request.yaml"
    source.write_text(yaml.safe_dump({
        "schema": "oc.omnigent-agent-spec-request/1",
        "name": "oc_component_codex", "role_ref": "agent://developer",
        "harness": "codex-native", "sandbox_type": "linux_bwrap",
        "project_ref": "project://one-creator",
        "tool_policy": {
            "version": 1, "filesystem": "workspace-write", "shell": True,
            "network": False, "derived_from": {
                "autonomy": "mode-a", "risk": "low",
                "intent": "build", "kind": "engineering",
            },
        },
    }, sort_keys=False), encoding="utf-8")
    output = root / "materialized"
    assert module.materialize(source.resolve(), output.resolve()) == "materialized"
    assert module.verify_materialized(output.resolve()) == "verified"
    receipt = json.loads((output / "receipt.json").read_text())
    port = free_port()
    name = "oc-omnigent-agent-spec-test-" + str(port)
    command = [
        "docker", "run", "-d", "--name", name,
        "-p", f"127.0.0.1:{port}:8000",
        "-e", "OMNIGENT_AUTH_ENABLED=0",
        "-e", "OMNIGENT_LOCAL_SINGLE_USER=1",
        "-v", f"{output / 'agent'}:/agents/active:ro",
        "--entrypoint", "omnigent", IMAGE,
        "server", "--host", "0.0.0.0", "--port", "8000",
        "--database-uri", "sqlite:////tmp/omnigent.db",
        "--artifact-location", "/tmp/artifacts",
        "--agent", "/agents/active", "--no-open",
    ]
    subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(60):
            try:
                if json.loads(get(base + "/health"))["status"] == "ok":
                    break
            except Exception:
                time.sleep(0.25)
        else:
            raise AssertionError("official server --agent did not become healthy")
        agents = json.loads(get(base + "/v1/agents?limit=100"))["data"]
        agent = next(row for row in agents if row["name"] == "oc_component_codex")
        body = json.dumps({"agent_id": agent["id"], "initial_items": []}).encode()
        request = urllib.request.Request(
            base + "/v1/sessions", method="POST", data=body,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            session = json.loads(response.read())
        bound = json.loads(get(base + f"/v1/sessions/{session['id']}/agent"))
        bundle = get(base + f"/v1/sessions/{session['id']}/agent/contents")
        assert bound["id"] == agent["id"] and bound["version"] == agent["version"]
        live_digest = hashlib.sha256(bundle).hexdigest()
        checked = OmnigentSessionClient({"server_url": base}).bound_agent_health(
            session["id"], agent_ref=agent["id"], harness_ref="codex-native",
            agent_version=agent["version"], agent_bundle_sha256=live_digest,
            agent_spec_revision=receipt["agent_spec_revision"],
            agent_policy_revision=receipt["agent_policy_revision"],
            agent_policy=receipt["agent_policy"],
        )
        assert checked["agent_spec_revision"] == receipt["agent_spec_revision"]
    finally:
        subprocess.run(
            ["docker", "rm", "-f", name], cwd=ROOT,
            check=False, capture_output=True, text=True,
        )

print("Omnigent official server --agent: materialize, register and bound contents pass")
