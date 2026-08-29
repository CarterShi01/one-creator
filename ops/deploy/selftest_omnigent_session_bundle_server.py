#!/usr/bin/env python3
"""Disposable fixed-image proof of OC multipart Session+Agent atomic create."""

from __future__ import annotations

import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from oc_app.modules.runtime_session.adapters.agent_spec import (  # noqa: E402
    AgentSpecRequest, compile_agent_spec,
)
from oc_app.modules.runtime_session.adapters.omnigent import OmnigentRuntimeProvider  # noqa: E402
from oc_app.modules.runtime_session.domain import RuntimeCreateIntent  # noqa: E402
from oc_app.modules.workitem.domain.execution_policy import ToolPolicy, ToolPolicySource  # noqa: E402
from runner.oc_runner.runtime_client import OmnigentSessionClient  # noqa: E402


IMAGE = "one-creator/omnigent-server:8ad8c7bd7"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


policy = ToolPolicy(
    filesystem="workspace-write", shell=True, network=False,
    derived_from=ToolPolicySource(
        autonomy="mode-a", risk="low", intent="build", kind="engineering",
    ),
)
compiled = compile_agent_spec(AgentSpecRequest(
    name="oc_session_bundle", role_ref="agent://developer", harness="codex-native",
    tool_policy=policy, sandbox_type="linux_bwrap",
    project_ref="project://one-creator", workitem_ref="workitem://one-creator/wi_live",
    card_ref="card://one-creator/unit/live",
))
port = free_port()
name = "oc-omnigent-session-bundle-test-" + str(port)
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
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            with urllib.request.urlopen(base + "/health", timeout=2) as response:  # noqa: S310
                if json.loads(response.read())["status"] == "ok":
                    break
        except Exception:
            time.sleep(0.25)
    else:
        raise AssertionError("fixed Omnigent Server did not become healthy")

    provider = OmnigentRuntimeProvider(base, "component-test-token")
    created = provider.create_session(RuntimeCreateIntent(
        provider_agent_ref=None, executor_kind="codex-native", title="OC atomic bundle",
        provider_host_ref="host_not_launched", workspace="/must/not/enter/create",
        initial_message="must not enter the empty Session",
        agent_bundle=compiled.bundle, agent_bundle_sha256=compiled.bundle_sha256,
        agent_spec_revision=compiled.revision,
        agent_policy_revision=compiled.policy_revision,
    ), "d" * 64)
    assert created.session.runner_ref is None and created.session.host_ref is None
    assert created.session.pending_elicitations == 0
    assert created.agent_version == 1
    checked = OmnigentSessionClient({"server_url": base}).bound_agent_health(
        created.session.ref, agent_ref=created.agent_ref, harness_ref="codex-native",
        agent_version=created.agent_version,
        agent_bundle_sha256=created.agent_bundle_sha256,
        agent_spec_revision=compiled.revision,
        agent_policy_revision=compiled.policy_revision,
        agent_policy=policy.model_dump(mode="json"),
    )
    assert checked["agent_bundle_sha256"] == compiled.bundle_sha256
    deleted = provider.delete_session(created.session.ref)
    assert deleted["deleted"] is True
finally:
    subprocess.run(
        ["docker", "rm", "-f", name], cwd=ROOT,
        check=False, capture_output=True, text=True,
    )

print("Omnigent fixed image: atomic empty Session+private Agent and raw attestation pass")
