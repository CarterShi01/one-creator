#!/usr/bin/env python3
"""Opt-in real five-service Personal first-run acceptance on an isolated host."""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.config import (
    runtime_owned_environment,
    write_environment,
    write_private_config,
)
from deployment.instance import initialize_instance, write_receipt
from deployment.openviking_bootstrap import load_openviking_client
from deployment.pairing import ensure_instance_identity
from deployment.personal_first_run import (
    load_personal_runtime_environment,
    prepare_personal_runtime,
)
from deployment.personal_restore import PersonalRestoreCandidate
from deployment.release import Release
from deployment.restore_cutover import RestoreCutoverError, execute_restore_cutover
from storage.providers.openviking.config import OpenVikingConfig
from storage.providers.openviking.store import OpenVikingStore

OC_APP_IMAGE = os.environ.get("OC_PERSONAL_OC_APP_IMAGE", "contextoctopus-personal-oc-app:verify")
PANEL_IMAGE = os.environ.get("OC_PERSONAL_PANEL_IMAGE", "contextoctopus-personal-panel:verify")
EDGE_IMAGE = os.environ.get("OC_PERSONAL_EDGE_IMAGE", "contextoctopus-personal-edge:verify")
KANBOARD_IMAGE = os.environ.get(
    "OC_PERSONAL_KANBOARD_IMAGE",
    "oc.enjoyapier.cloud/contextoctopus/mirror/kanboard@sha256:e9dc25fa37246a89a9b353b5657222961bd221afa463c32112307bc0385cca29",
)
OPENVIKING_IMAGE = os.environ.get(
    "OC_PERSONAL_OPENVIKING_IMAGE",
    "oc.enjoyapier.cloud/contextoctopus/mirror/openviking@sha256:b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b",
)
MODEL_KEY = "personal-live-fixture-key-no-paid-service"
MODEL_CONTAINER_IP = "172.30.0.5"
LIVE_PORT = int(os.environ.get("OC_PERSONAL_LIVE_PORT", "8787"))


class LiveFailure(RuntimeError):
    """The isolated Personal stack failed a bounded acceptance step."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def run(
    command: tuple[str, ...],
    *,
    cwd: Path,
    phase: str,
    timeout: int = 240,
) -> str:
    print(f"LIVE_PHASE {phase}", flush=True)
    done = subprocess.run(
        command,
        cwd=cwd,
        env={"PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if done.returncode != 0:
        evidence = done.stderr + "\n" + done.stdout
        lowered = evidence.lower()
        categories = (
            ("pool overlaps", "network-subnet-conflict"),
            ("already in use", "resource-collision"),
            ("permission denied", "permission-denied"),
            ("no such image", "image-unavailable"),
            ("invalid reference format", "invalid-image-reference"),
            ("invalid mount config", "invalid-owned-mount"),
            ("invalid project", "invalid-project"),
            ("invalid spec", "invalid-service-spec"),
            ("not found", "resource-not-found"),
            ("invalid", "invalid-runtime-input"),
        )
        category = next((label for text, label in categories if text in lowered), "unclassified")
        fingerprint = hashlib.sha256(evidence.encode()).hexdigest()[:12]
        detail = ""
        if os.environ.get("OC_PERSONAL_LIVE_DEBUG") == "1":
            safe = re.sub(r"[A-Za-z0-9_~+=-]{32,}", "<redacted>", evidence[-1000:])
            detail = "; " + " ".join(safe.split())
        raise LiveFailure(f"{phase} failed ({category}; evidence {fingerprint}{detail})")
    return done.stdout


def wait_http(url: str, *, statuses: set[int], timeout: int = 90) -> tuple[int, str]:
    deadline = time.monotonic() + timeout
    last = "unreachable"
    while time.monotonic() < deadline:
        try:
            request = urllib.request.Request(url, method="GET")
            with urllib.request.build_opener(NoRedirect).open(request, timeout=3) as response:
                body = response.read(4096).decode("utf-8", "replace")
                if response.status in statuses:
                    return response.status, body
                last = f"HTTP {response.status}"
        except urllib.error.HTTPError as error:
            if error.code in statuses:
                return error.code, error.read(4096).decode("utf-8", "replace")
            last = f"HTTP {error.code}"
        except (OSError, TimeoutError):
            last = "unreachable"
        time.sleep(0.5)
    raise LiveFailure(f"HTTP acceptance timed out: {last}")


def free_port(port: int) -> None:
    if not 1024 <= port <= 65535:
        raise LiveFailure("live test port is outside the supported range")
    with socket.socket() as candidate:
        try:
            candidate.bind(("127.0.0.1", port))
        except OSError as error:
            raise LiveFailure(f"loopback port {port} is already owned") from error


def docker_bridge_fixture_endpoint(docker: str) -> tuple[str, int]:
    """Reserve a host bridge endpoint reachable from independent test networks."""
    done = subprocess.run(
        (docker, "network", "inspect", "bridge", "--format", "{{(index .IPAM.Config 0).Gateway}}"),
        cwd=ROOT,
        env={"PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if done.returncode != 0:
        raise LiveFailure("Docker bridge gateway is unavailable")
    gateway = done.stdout.strip()
    try:
        address = ipaddress.ip_address(gateway)
    except ValueError as error:
        raise LiveFailure("Docker bridge gateway is invalid") from error
    if address.version != 4 or not address.is_private:
        raise LiveFailure("Docker bridge gateway is not a private IPv4 address")
    with socket.socket() as candidate:
        candidate.bind((gateway, 0))
        port = int(candidate.getsockname()[1])
    return gateway, port


def compose_rows(value: str) -> list[dict[str, object]]:
    """Accept array or JSON-lines output across Docker Compose releases."""
    try:
        document = json.loads(value)
        rows = document if isinstance(document, list) else [document]
    except json.JSONDecodeError:
        try:
            rows = [json.loads(line) for line in value.splitlines() if line.strip()]
        except json.JSONDecodeError as error:
            raise LiveFailure("Compose status output is invalid") from error
    if not rows or any(not isinstance(row, dict) for row in rows):
        raise LiveFailure("Compose status output is invalid")
    return rows


def fixture_command() -> str:
    return (
        "import threading; "
        "import storage.providers.openviking.fixture_models as m; "
        "original=m.ThreadingHTTPServer; "
        "m.ThreadingHTTPServer=lambda address,handler: original(('0.0.0.0',8080),handler); "
        "fixture=m.FixtureModels(); fixture.api_key='" + MODEL_KEY + "'; "
        "fixture.__enter__(); threading.Event().wait()"
    )


def business_fixture_command() -> str:
    """Create one Project and one Kanboard Task through the authenticated API."""
    return """
import json
import urllib.request
from deployment.restore_business_probe import _active_owner
from oc_app.modules.account.adapters import session_tokens

owner = _active_owner()
token = session_tokens.issue(
    owner,
    secret=session_tokens.secret_from_environment(),
    ttl_seconds=300,
)

def post(path, body):
    request = urllib.request.Request(
        "http://127.0.0.1:8932" + path,
        data=json.dumps(body).encode(),
        headers={"authorization": "Bearer " + token, "content-type": "application/json"},
        method="POST",
    )
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
        request,
        timeout=30,
    ) as response:
        if response.status not in {200, 201}:
            raise RuntimeError("business fixture write failed")
        return json.loads(response.read())

project = post("/v1/projects", {
    "slug": "restore-proof",
    "title": "Restore proof",
    "description": "Non-empty Personal recovery acceptance fixture.",
})
task = post("/v1/work/tasks", {
    "project": "restore-proof",
    "title": "Prove restored Work authority",
    "execution_mode": "manual",
})
print(json.dumps({
    "ok": project.get("ok") is True and isinstance(task.get("task"), dict),
    "project_created": project.get("created") is True,
}))
"""


def cleanup_owned_data(docker: str, root: Path) -> None:
    """Remove only this temporary test tree, including provider-owned files."""
    subprocess.run(
        (
            docker, "run", "--rm", "--pull=never", "--network=none",
            "--mount", f"type=bind,source={root},target=/owned-test-data",
            "--entrypoint", "/bin/sh", KANBOARD_IMAGE,
            "-c", "find /owned-test-data -mindepth 1 -delete",
        ),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"PATH": os.environ.get("PATH", "")},
    )


def restore_candidate_acceptance(
    *,
    docker: str,
    prefix: tuple[str, ...],
    compose: Path,
    raw_root: Path,
    instance_root: Path,
    instance_id: str,
) -> dict[str, object]:
    """Run the restored state through the real three-service product runtime."""
    database = "/var/lib/contextoctopus/storage/state/oc.db"
    run((
        *prefix, "exec", "-T", "oc-app", "python", "-m",
        "oc_app.modules.account.adapters.users",
        "--database", database,
        "bootstrap-identity", "owner", "--email", "owner@example.test",
        "--name", "Restore owner",
    ), cwd=compose.parent, phase="restore-owner-bootstrap")
    plan = json.loads(run((
        *prefix, "exec", "-T", "oc-app", "python", "-m",
        "oc_app.hosts.cli.authorization_cutover", "plan",
        "--database", database, "--tenant-id", instance_id,
    ), cwd=compose.parent, phase="restore-authorization-plan"))
    digest = plan.get("approved_digest")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise LiveFailure("Authorization restore fixture did not produce an approval")
    run((
        *prefix, "exec", "-T", "oc-app", "python", "-m",
        "oc_app.hosts.cli.authorization_cutover", "apply",
        "--database", database, "--tenant-id", instance_id,
        "--approved-digest", digest,
    ), cwd=compose.parent, phase="restore-authorization-apply")
    fixture = json.loads(run((
        *prefix, "exec", "-T", "oc-app", "python", "-B", "-c",
        business_fixture_command(),
    ), cwd=compose.parent, phase="restore-business-fixture"))
    if fixture.get("ok") is not True or fixture.get("project_created") is not True:
        raise LiveFailure("non-empty restore business fixture was not created")
    baseline = json.loads(run((
        *prefix, "exec", "-T", "oc-app", "python", "-B", "-m",
        "deployment.restore_business_probe",
    ), cwd=compose.parent, phase="restore-live-baseline-probe"))
    if baseline.get("ok") is not True:
        raise LiveFailure("the source runtime did not pass business probes")
    baseline_checks = baseline.get("checks", {})
    if not (
        baseline_checks.get("project", {}).get("count") == 1
        and baseline_checks.get("work", {}).get("provider_projects", 0) >= 1
        and baseline_checks.get("work", {}).get("project_queries") == 1
        and baseline_checks.get("content", {}).get("project_queries") == 1
    ):
        raise LiveFailure("the source business probes did not observe the fixture")

    run(
        (*prefix, "stop", "--timeout", "60"),
        cwd=compose.parent,
        phase="restore-source-stop",
    )
    run((
        *prefix, "run", "--rm", "--no-deps", "--user", "0:0",
        "--entrypoint", "/bin/chown", "kanboard", "-R", "-h",
        f"{os.geteuid()}:{os.getegid()}", "/var/www/app/data",
    ), cwd=compose.parent, phase="restore-kanboard-owner-handoff")

    operation_id = secrets.token_hex(16)
    restores = instance_root / "backups/restores"
    restores.mkdir(mode=0o700)
    operation = restores / operation_id
    operation.mkdir(mode=0o700, parents=True)
    for name, source in (
        ("oc-owned", instance_root / "data/oc"),
        ("kanboard-owned", instance_root / "data/kanboard"),
    ):
        shutil.copytree(source, operation / name, copy_function=shutil.copy2)
        (operation / name).chmod(0o700)
    content_target = operation / "openviking-content"
    coordination = content_target / "providers/openviking/coordination"
    coordination.mkdir(mode=0o700, parents=True)
    for path in (
        content_target,
        content_target / "providers",
        content_target / "providers/openviking",
        coordination,
    ):
        path.chmod(0o700)
    recovery_config = raw_root / "restore-recovery.json"
    recovery_config.write_text("{}\n", encoding="utf-8")
    recovery_config.chmod(0o600)
    release = Release(
        root=compose.parent,
        version="0.0.0-live",
        data_format=1,
        architectures=("amd64", "arm64"),
        compose_path=compose,
        config_schema_path=ROOT / "deployment/personal/config.schema.json",
        images=tuple({"name": name, "reference": image} for name, image in (
            ("edge", EDGE_IMAGE),
            ("panel", PANEL_IMAGE),
            ("oc-app", OC_APP_IMAGE),
            ("kanboard", KANBOARD_IMAGE),
            ("openviking", OPENVIKING_IMAGE),
        )),
        probes=(),
        recovery_owners=("oc-owned", "kanboard-owned", "openviking-content"),
        manifest_sha256="sha256:" + "0" * 64,
    )
    candidate = PersonalRestoreCandidate(
        instance_root=instance_root,
        operation_root=operation,
        release=release,
        repository_root=ROOT,
        recovery_config=recovery_config,
        capture_run_id="0" * 32,
        operation_id=operation_id,
        instance_id=instance_id,
        docker=Path(docker),
    )
    with patch(
        "deployment.personal_restore._destination_approval",
        return_value="0" * 64,
    ):
        candidate.prepare()
    endpoint = candidate.endpoint
    if endpoint is None:
        raise LiveFailure("candidate endpoint was not created")
    key = load_openviking_client(candidate.root)
    store = OpenVikingStore(OpenVikingConfig(
        endpoint,
        key,
        "viking://resources/oc-content",
        coordination,
    ))
    store.initialize()
    owner_targets = {
        "oc-owned": operation / "oc-owned",
        "kanboard-owned": operation / "kanboard-owned",
        "openviking-content": content_target,
    }
    try:
        with patch.object(candidate, "cleanup"):
            receipt = candidate.probe(owner_targets)
    except Exception:
        if os.environ.get("OC_PERSONAL_LIVE_DEBUG") == "1":
            for name in candidate.created_containers:
                done = subprocess.run(
                    (docker, "logs", "--tail", "120", name),
                    cwd=ROOT,
                    env={"PATH": os.environ.get("PATH", "")},
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                safe = re.sub(
                    r"[A-Za-z0-9_~+=-]{32,}",
                    "<redacted>",
                    (done.stderr + done.stdout)[-8000:],
                )
                print(f"LIVE_CANDIDATE_LOG {name} {safe!r}", flush=True)
        raise
    finally:
        candidate.cleanup(kanboard_target=owner_targets["kanboard-owned"])
    if receipt.get("ok") is not True:
        raise LiveFailure("isolated restored runtime business probes failed")
    candidate_checks = receipt.get("checks", {})
    if not (
        candidate_checks.get("project", {}).get("count") == 1
        and candidate_checks.get("work", {}).get("provider_projects", 0) >= 1
        and candidate_checks.get("work", {}).get("project_queries") == 1
        and candidate_checks.get("content", {}).get("project_queries") == 1
    ):
        raise LiveFailure("the restored runtime did not retain the business fixture")
    cutover = None
    if os.environ.get("OC_PERSONAL_RESTORE_CUTOVER_LIVE") == "1":
        rollback_requested = os.environ.get(
            "OC_PERSONAL_RESTORE_CUTOVER_ROLLBACK_LIVE",
        ) == "1"
        release_slot = instance_root / "releases" / release.release_id
        release_slot.mkdir(mode=0o700)
        os.symlink(release.release_id, instance_root / "releases/current")
        write_receipt(
            instance_root,
            f"restore-{operation_id}.json",
            {
                "schema": "contextoctopus.restore-receipt/1",
                "ok": True,
                "operation_id": operation_id,
                "instance_id": instance_id,
                "release_id": release.release_id,
                "isolated": True,
                "overwrites_live_root": False,
                "business_probes": "passed",
                "cutover_allowed": True,
                "owners": [
                    {"owner": owner, "status": "restored"}
                    for owner in ("oc-owned", "kanboard-owned", "openviking-content")
                ],
            },
            apply=True,
        )

        def live_maintenance(action, *_args, **_kwargs):
            if action == "enter":
                run((*prefix, "stop", "--timeout", "60"), cwd=compose.parent,
                    phase="restore-cutover-stop")
                run((
                    *prefix, "run", "--rm", "--no-deps", "--user", "0:0",
                    "--entrypoint", "/bin/chown", "kanboard", "-R", "-h",
                    f"{os.geteuid()}:{os.getegid()}", "/var/www/app/data",
                ), cwd=compose.parent, phase="restore-cutover-kanboard-handoff")
                state = "paused-and-drained"
            else:
                run((*prefix, "up", "--detach", "--wait", "--wait-timeout", "240"),
                    cwd=compose.parent, phase="restore-cutover-start", timeout=300)
                state = "resumed"
            return {"state": state}

        with (
            patch("deployment.restore_cutover.load_release", return_value=release),
            patch("deployment.restore_cutover.command_prefix", return_value=prefix),
        ):
            try:
                if rollback_requested:
                    def fail_content_activation(*_args, **_kwargs):
                        raise RuntimeError("injected-live-content-activation-failure")

                    cutover = execute_restore_cutover(
                        instance_root,
                        operation_id=operation_id,
                        confirmed_operation_id=operation_id,
                        switched_at="2026-10-31T05:30:00Z",
                        docker=Path(docker),
                        maintenance=live_maintenance,
                        activate_content=fail_content_activation,
                        apply=True,
                    )
                else:
                    cutover = execute_restore_cutover(
                        instance_root,
                        operation_id=operation_id,
                        confirmed_operation_id=operation_id,
                        switched_at="2026-10-31T05:30:00Z",
                        docker=Path(docker),
                        maintenance=live_maintenance,
                        apply=True,
                    )
            except RestoreCutoverError as error:
                if not rollback_requested or error.receipt is None:
                    raise
                cutover = error.receipt
        if rollback_requested:
            if (
                cutover.get("ok") is not False
                or cutover.get("status") != "rolled-back"
                or cutover.get("automatic_rollback") != "passed"
                or not isinstance(cutover.get("original_runtime_probe"), dict)
            ):
                raise LiveFailure("failed restore cutover did not restore the original")
        elif cutover.get("ok") is not True or cutover.get("status") != "switched":
            raise LiveFailure("verified restore cutover did not switch")
    return {
        "ok": True,
        "source_probe": baseline,
        "candidate_probe": receipt,
        "published_ports": 0,
        "credential_disclosed": False,
        "business_content_disclosed": False,
        "cutover": cutover,
    }


def main() -> int:
    if os.environ.get("OC_PERSONAL_COMPOSE_LIVE") != "1":
        print("SKIP: set OC_PERSONAL_COMPOSE_LIVE=1 on an isolated Docker host")
        return 0
    if os.geteuid() == 0:
        raise LiveFailure("run as the non-root Instance owner")
    docker = shutil.which("docker")
    if docker is None:
        raise LiveFailure("Docker CLI is unavailable")
    free_port(LIVE_PORT)
    model_gateway, model_port = docker_bridge_fixture_endpoint(docker)
    for image in (OC_APP_IMAGE, PANEL_IMAGE, EDGE_IMAGE, KANBOARD_IMAGE, OPENVIKING_IMAGE):
        run((docker, "image", "inspect", image), cwd=ROOT, phase="image-inspect", timeout=20)

    raw_root = Path(tempfile.mkdtemp(prefix="contextoctopus-personal-live-"))
    os.chmod(raw_root, 0o700)
    instance_root = raw_root / "instance"
    project = "contextoctopus-live-" + secrets.token_hex(4)
    model_container = project + "-models"
    compose = ROOT / "deployment/personal/compose.yaml"
    override = raw_root / "live-port.yaml"
    override.write_text(
        "services:\n"
        "  edge:\n"
        "    ports: !override\n"
        "      - target: 8080\n"
        f"        published: \"{LIVE_PORT}\"\n"
        "        host_ip: 127.0.0.1\n"
        "        protocol: tcp\n",
        encoding="utf-8",
    )
    override.chmod(0o600)
    prefix: tuple[str, ...] = (
        docker, "compose", "--project-name", project,
        "--project-directory", str(compose.parent),
        "--env-file", str(instance_root / "config/runtime.env"),
        "--file", str(compose),
        "--file", str(override),
    )
    try:
        initialize_instance(
            instance_root,
            target="local",
            instance_id=secrets.token_hex(16),
            created_at="2026-10-31T00:00:00Z",
            apply=True,
        )
        home_public = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        user_environment = {
            "OC_APP_ALLOWED_HOSTS": f"oc-app:8932,127.0.0.1:{LIVE_PORT},localhost:{LIVE_PORT}",
            "OC_COOKIE_SECURE": "0",
            "OC_EMBEDDING_API_BASE": f"http://{model_gateway}:{model_port}/v1",
            "OC_EMBEDDING_API_KEY": MODEL_KEY,
            "OC_EMBEDDING_DIMENSION": "8",
            "OC_EMBEDDING_MODEL": "fixture",
            "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64": base64.b64encode(home_public).decode(),
            "OC_OFFICIAL_HOME_ORIGIN": "https://official.example",
            "OC_PRIVATE_PUBLIC_ORIGIN": f"http://127.0.0.1:{LIVE_PORT}",
        }
        identity = ensure_instance_identity(instance_root)
        environment = {
            **user_environment,
            **runtime_owned_environment(
                instance_root,
                instance_id=identity["instance_id"],
                instance_key_thumbprint=identity["public_key_thumbprint"],
            ),
            "CONTEXTOCTOPUS_OC_APP_IMAGE": OC_APP_IMAGE,
            "CONTEXTOCTOPUS_PANEL_IMAGE": PANEL_IMAGE,
            "CONTEXTOCTOPUS_EDGE_IMAGE": EDGE_IMAGE,
            "CONTEXTOCTOPUS_KANBOARD_IMAGE": KANBOARD_IMAGE,
            "CONTEXTOCTOPUS_OPENVIKING_IMAGE": OPENVIKING_IMAGE,
        }
        write_private_config(
            instance_root / "config/instance.json",
            user_environment,
            apply=True,
        )
        prepare_personal_runtime(instance_root, environment, apply=True)
        environment.update(load_personal_runtime_environment(
            instance_root,
            allow_unprovisioned=True,
        ))
        write_environment(instance_root / "config/runtime.env", environment, apply=True)

        run((*prefix, "config", "--quiet"), cwd=compose.parent, phase="compose-config")
        run((*prefix, "create", "--pull", "never"), cwd=compose.parent, phase="compose-create")
        network = project + "_private"
        run((
            docker, "run", "--detach", "--pull=never", "--name", model_container,
            "--network", network, "--ip", MODEL_CONTAINER_IP,
            "--publish", f"{model_gateway}:{model_port}:8080",
            "--read-only", "--tmpfs", "/tmp:size=16m,mode=1777", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges:true", "--entrypoint", "python",
            OC_APP_IMAGE, "-c", fixture_command(),
        ), cwd=ROOT, phase="model-fixture-start")

        storage_evidence = run((
            *prefix, "run", "--rm", "--no-deps", "--pull", "never",
            "--entrypoint", "python", "oc-app", "-c",
            ("import json,os,pathlib,stat; p=pathlib.Path('/var/lib/contextoctopus/storage'); "
             "s=p.stat(); print(json.dumps({'uid':os.geteuid(),'gid':os.getegid(),"
             "'path_uid':s.st_uid,'path_gid':s.st_gid,'mode':stat.S_IMODE(s.st_mode),"
             "'writable':os.access(p,os.W_OK)}))"),
        ), cwd=compose.parent, phase="storage-ownership")
        print("LIVE_STORAGE " + storage_evidence.strip(), flush=True)

        run((*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m", "oc_app.hosts.cli.storage_sql", "init"),
            cwd=compose.parent, phase="sql-schema")
        run((*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m", "oc_app.hosts.cli.storage_sql",
             "activate", "--storage-root", "/var/lib/contextoctopus/storage", "--mode", "fresh",
             "--source-digest", "sha256:personal-live-fixture", "--approved"),
            cwd=compose.parent, phase="sql-activation")
        sql_owners = run((*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m", "deployment.personal_owner_bootstrap"),
            cwd=compose.parent, phase="sql-owner-activation")
        sql_owner_evidence = json.loads(sql_owners)
        if sql_owner_evidence.get("ok") is not True or len(sql_owner_evidence.get("owners", [])) != 4:
            raise LiveFailure("Personal SQL owner activation evidence is invalid")
        run((*prefix, "up", "--detach", "--wait", "--wait-timeout", "180", "--pull", "never",
             "openviking"), cwd=compose.parent, phase="content-provider-start")
        model_probe = run((*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-c",
             ("import json,urllib.request; body=json.dumps({'model':'fixture','input':['probe'],"
              "'dimensions':8,'encoding_format':'float'}).encode(); "
              "request=urllib.request.Request('http://172.30.0.5:8080/v1/embeddings',data=body,"
              "headers={'Authorization':'Bearer personal-live-fixture-key-no-paid-service',"
              "'Content-Type':'application/json'},method='POST'); "
              "response=urllib.request.urlopen(request,timeout=5); "
              "print(json.dumps({'status':response.status}))")),
            cwd=compose.parent, phase="model-provider-probe")
        print("LIVE_MODEL " + model_probe.strip(), flush=True)
        identity_probe = run((*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-c",
             ("import json,os,re; value=os.environ.get('OC_TENANT_ID',''); "
              "print(json.dumps({'length':len(value),"
              "'valid':bool(re.fullmatch('[0-9a-f]{32}',value))}))")),
            cwd=compose.parent, phase="instance-identity-probe")
        print("LIVE_IDENTITY " + identity_probe.strip(), flush=True)
        account = run((*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m", "deployment.openviking_bootstrap"),
            cwd=compose.parent, phase="content-account")
        account_evidence = json.loads(account)
        if account_evidence.get("ok") is not True or account_evidence.get("credential_disclosed") is not False:
            raise LiveFailure("OpenViking Instance account evidence is invalid")
        environment["OC_OPENVIKING_API_KEY"] = load_openviking_client(instance_root)
        write_environment(
            instance_root / "config/runtime.env",
            environment,
            replace=True,
            apply=True,
        )
        provider_status = run((*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m", "storage.providers.openviking.operations",
             "status", "--storage-root", "/var/lib/contextoctopus/storage", "--online"),
            cwd=compose.parent, phase="content-provider-auth")
        print("LIVE_PROVIDER " + provider_status.strip(), flush=True)
        run((*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m", "storage.providers.openviking.operations",
             "migrate", "--storage-root", "/var/lib/contextoctopus/storage", "--mode", "fresh"),
            cwd=compose.parent, phase="content-binding")
        run((*prefix, "up", "--detach", "--wait", "--wait-timeout", "240", "--pull", "never"),
            cwd=compose.parent, phase="full-stack-start", timeout=300)

        status, _ = wait_http(f"http://127.0.0.1:{LIVE_PORT}/healthz", statuses={200})
        cockpit_status, cockpit = wait_http(f"http://127.0.0.1:{LIVE_PORT}/cockpit/", statuses={200})
        home_status, _ = wait_http(
            f"http://127.0.0.1:{LIVE_PORT}/console",
            statuses={301, 302, 303, 307, 308},
        )
        services = compose_rows(run(
            (*prefix, "ps", "--format", "json"),
            cwd=compose.parent,
            phase="compose-status",
        ))
        if not isinstance(services, list) or len(services) != 5:
            raise LiveFailure("the Personal stack did not produce five services")
        if any(row.get("State") != "running" or row.get("Health") not in {"", "healthy"} for row in services):
            raise LiveFailure("a Personal service is not running and healthy")
        if "ContextOctopus" not in cockpit:
            raise LiveFailure("Cockpit release content was not served")
        restore_candidate = None
        if os.environ.get("OC_PERSONAL_RESTORE_CANDIDATE_LIVE") == "1":
            restore_candidate = restore_candidate_acceptance(
                docker=docker,
                prefix=prefix,
                compose=compose,
                raw_root=raw_root,
                instance_root=instance_root,
                instance_id=identity["instance_id"],
            )
        print(json.dumps({
            "schema": "contextoctopus.personal-compose-live/1",
            "ok": True,
            "service_count": len(services),
            "health_status": status,
            "cockpit_status": cockpit_status,
            "home_redirect_status": home_status,
            "model": "offline-protocol-fixture",
            "paid_tokens": 0,
            "secrets_disclosed": False,
            "project": project,
            "restore_candidate": restore_candidate,
        }, sort_keys=True))
        return 0
    finally:
        if os.environ.get("OC_PERSONAL_LIVE_DEBUG") == "1":
            diagnostic = subprocess.run(
                (
                    docker, "ps", "--all", "--filter",
                    f"label=com.docker.compose.project={project}",
                    "--format", "{{.Names}}|{{.Status}}",
                ),
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
                env={"PATH": os.environ.get("PATH", "")},
            )
            safe_lines = [line for line in diagnostic.stdout.splitlines() if line.startswith(project)]
            print("LIVE_DIAGNOSTIC " + json.dumps(safe_lines, sort_keys=True), flush=True)
            edge_log = subprocess.run(
                (docker, "logs", "--tail", "50", project + "-edge-1"),
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
                env={"PATH": os.environ.get("PATH", "")},
            )
            safe_log = re.sub(
                r"[A-Za-z0-9_~+=-]{32,}",
                "<redacted>",
                (edge_log.stderr + edge_log.stdout)[-2000:],
            )
            print("LIVE_EDGE_LOG " + json.dumps(safe_log), flush=True)
        subprocess.run(
            (docker, "rm", "--force", model_container),
            capture_output=True, text=True, timeout=20, check=False,
            env={"PATH": os.environ.get("PATH", "")},
        )
        subprocess.run(
            (*prefix, "down", "--volumes", "--remove-orphans", "--timeout", "20"),
            cwd=compose.parent, capture_output=True, text=True, timeout=60, check=False,
            env={"PATH": os.environ.get("PATH", "")},
        )
        cleanup_owned_data(docker, raw_root)
        try:
            raw_root.rmdir()
        except OSError:
            print(f"CLEANUP_ATTENTION: retained owned test root {raw_root}", file=sys.stderr)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (LiveFailure, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({
            "schema": "contextoctopus.personal-compose-live/1",
            "ok": False,
            "reason": str(error),
        }, sort_keys=True), file=sys.stderr)
        raise SystemExit(1)
