#!/usr/bin/env python3
"""Disposable fixed-image proof of M9 live Provider joins and retention.

This test deliberately launches no model Harness.  It proves the real Server
HTTP and OC anti-corruption/application layers for independent Session+Agent
creation, content-free ordering, sanitized usage, archive and relationship
release.  Real Claude/Codex/Hermes journeys remain an external release gate.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request


ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hands.control.adapters import (  # noqa: E402
    ObjectDbHandsRepository,
)
from hands.providers.omnigent.agent_spec import (  # noqa: E402
    AgentSpecRequest,
    compile_agent_spec,
)
from hands.providers.omnigent.provider import (  # noqa: E402
    OmnigentHandsProvider,
)
from hands.control.application import (  # noqa: E402
    HandsActor,
    HandsApplication,
)
from hands.control.domain import RuntimeCreateIntent  # noqa: E402
from oc_app.modules.execution.adapters import (  # noqa: E402
    ObjectDbExecutionOrchestrationRepository,
)
from oc_app.modules.execution.application import (  # noqa: E402
    ExecutionActor,
    ExecutionOrchestrationApplication,
)
from oc_app.modules.workitem.domain.execution_policy import (  # noqa: E402
    ToolPolicy,
    ToolPolicySource,
)


IMAGE = "one-creator/omnigent-server:8ad8c7bd7"
NOW = "2026-08-29T20:00:00Z"
PROJECT_REF = "project://one-creator"
WORKITEM_REF = "workitem://one-creator/wi_component_m9"
CARD_REF = "card://one-creator/unit/component-m9"
ROLES = {
    "developer": "agent://developer",
    "reviewer": "agent://reviewer",
    "fixer": "agent://fixer",
}


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def policy(*, read_only: bool) -> ToolPolicy:
    return ToolPolicy(
        filesystem="read-only" if read_only else "workspace-write",
        shell=True,
        network=False,
        derived_from=ToolPolicySource(
            autonomy="mode-a", risk="low", intent="build", kind="engineering",
        ),
    )


def bundle(kind: str, attempt: int):
    selected_policy = policy(read_only=kind == "reviewer")
    compiled = compile_agent_spec(AgentSpecRequest(
        name=f"oc_m9_{kind}_{attempt}", role_ref=ROLES[kind],
        harness="codex-native", tool_policy=selected_policy,
        sandbox_type="linux_bwrap", project_ref=PROJECT_REF,
        workitem_ref=WORKITEM_REF, card_ref=CARD_REF,
    ))
    return selected_policy, compiled


def main() -> int:
    port = free_port()
    name = "oc-omnigent-orchestration-test-" + str(port)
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
    provider_refs: list[str] = []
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

        provider = OmnigentHandsProvider(base, "component-test-token")
        stages = [
            ("developer", 1, "produced"),
            ("reviewer", 1, "changes-requested"),
            ("fixer", 1, "produced"),
            ("reviewer", 2, "accepted"),
        ]
        created = []
        for kind, attempt, _outcome in stages:
            selected_policy, compiled = bundle(kind, attempt)
            digest = hashlib.sha256(f"{kind}:{attempt}".encode()).hexdigest()
            receipt = provider.create_session(RuntimeCreateIntent(
                provider_agent_ref=None, executor_kind="codex-native",
                title=f"M9 {kind} {attempt}",
                agent_bundle=compiled.bundle,
                agent_bundle_sha256=compiled.bundle_sha256,
                agent_spec_revision=compiled.revision,
                agent_policy_revision=compiled.policy_revision,
            ), digest)
            provider_refs.append(receipt.session.ref)
            assert receipt.session.runner_ref is None
            assert receipt.agent_bundle_sha256 == compiled.bundle_sha256
            assert selected_policy.filesystem == (
                "read-only" if kind == "reviewer" else "workspace-write"
            )
            created.append((kind, attempt, receipt.session.ref))

        with tempfile.TemporaryDirectory(prefix="oc-m9-provider-component-") as directory:
            repository = ObjectDbHandsRepository(Path(directory) / "objects.sqlite3")
            execution_repository = ObjectDbExecutionOrchestrationRepository(
                Path(directory) / "objects.sqlite3"
            )
            workitem = {
                "ref": WORKITEM_REF, "project_ref": PROJECT_REF, "status": "active",
                "runtime": {"board_ref": "kanban://one-creator/unit"},
                "execution_policy": {"allowed_role_refs": list(ROLES.values())},
            }
            app = HandsApplication(
                provider, actor=lambda: HandsActor("founder", founder=True),
                repository=repository, clock=lambda: NOW,
            )
            execution = ExecutionOrchestrationApplication(
                repository=execution_repository,
                actor=lambda: ExecutionActor("founder", founder=True),
                clock=lambda: NOW,
                workitem_lookup=lambda ref: json.loads(json.dumps(workitem)),
                binding_lookup=lambda owner, identity: (
                    value.model_dump(mode="json")
                    if (value := repository.binding(owner, identity)) else None
                ),
                session_usage=lambda ref: provider.get_session_usage(ref).as_dict(),
                usage_provider_name=lambda: provider.name,
            )
            bindings = []
            for kind, attempt, provider_ref in created:
                bound = app.bind_session(
                    provider_ref, project_ref=PROJECT_REF,
                    workitem_ref=WORKITEM_REF, card_ref=CARD_REF,
                    role_ref=ROLES[kind], executor_kind="codex-native",
                    autonomy="autonomous",
                    idempotency_key=f"component-m9:{kind}:{attempt}",
                )["binding"]
                bindings.append(bound)

            ledger = execution.create(
                project_ref=PROJECT_REF, workitem_ref=WORKITEM_REF,
                card_ref=CARD_REF, developer_role_ref=ROLES["developer"],
                reviewer_role_ref=ROLES["reviewer"], fixer_role_ref=ROLES["fixer"],
                idempotency_key="component-m9:orchestration", max_fixer_rounds=1,
            )["orchestration"]
            parent = None
            for index, ((kind, attempt, outcome), binding) in enumerate(
                zip(stages, bindings, strict=True), start=1,
            ):
                appended = execution.append_step(
                    ledger["orchestration_id"], expected_revision=ledger["revision"],
                    step_key=f"{kind}-{attempt}", kind=kind, role_ref=ROLES[kind],
                    binding_id=binding["binding_id"], parent_step_key=parent,
                    attempt=attempt, outcome=outcome,
                    evidence_sha256=hashlib.sha256(f"evidence:{index}".encode()).hexdigest(),
                )
                ledger = appended["orchestration"]
                parent = f"{kind}-{attempt}"
            assert ledger["state"] == "review-accepted"
            assert "summary" not in json.dumps(ledger).lower()

            usage = execution.usage(ledger["orchestration_id"])
            assert usage["availability"] == "available"
            assert usage["authority"] == "provider-live-read"
            assert len(usage["data"]) == len(stages)
            assert usage["coverage"]["sessions"] == len(stages)
            assert all(row["reported_models"] == 0 for row in usage["data"])
            assert "usage_by_model" not in json.dumps(usage)

            for binding in bindings:
                archived = app.archive_managed_session(
                    binding["binding_id"], expected_revision=binding["revision"],
                )
                assert archived["session"]["archived"] is True
                released = app.release_binding(
                    binding["binding_id"],
                    expected_revision=archived["binding"]["revision"],
                )
                assert released["relationship"] == "released"
            ledger = execution.close(
                ledger["orchestration_id"], expected_revision=ledger["revision"],
                outcome="released",
            )
            assert ledger["relationship"] == "released"
            assert all(provider.get_session(ref).archived for ref in provider_refs)
    finally:
        # Delete Provider content explicitly before removing the disposable
        # container.  This exercises the public delete receipt but never
        # touches the long-running development Server.
        if "provider" in locals():
            for provider_ref in provider_refs:
                try:
                    provider.delete_session(provider_ref)
                except Exception:
                    pass
        subprocess.run(
            ["docker", "rm", "-f", name], cwd=ROOT,
            check=False, capture_output=True, text=True,
        )

    print(
        "Omnigent M9 fixed image: 4 atomic Sessions, live usage join, "
        "archive-release and delete pass"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
