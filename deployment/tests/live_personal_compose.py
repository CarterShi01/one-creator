#!/usr/bin/env python3
"""Opt-in real five-service Personal first-run acceptance on an isolated host."""

from __future__ import annotations

import base64
import hashlib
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

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.config import runtime_owned_environment, write_environment
from deployment.instance import initialize_instance
from deployment.openviking_bootstrap import load_openviking_client
from deployment.pairing import ensure_instance_identity
from deployment.personal_first_run import (
    load_personal_runtime_environment,
    prepare_personal_runtime,
)

OC_APP_IMAGE = os.environ.get("OC_PERSONAL_OC_APP_IMAGE", "contextoctopus-personal-oc-app:verify")
PANEL_IMAGE = os.environ.get("OC_PERSONAL_PANEL_IMAGE", "contextoctopus-personal-panel:verify")
EDGE_IMAGE = os.environ.get("OC_PERSONAL_EDGE_IMAGE", "contextoctopus-personal-edge:verify")
KANBOARD_IMAGE = os.environ.get(
    "OC_PERSONAL_KANBOARD_IMAGE",
    "kanboard/kanboard@sha256:e9dc25fa37246a89a9b353b5657222961bd221afa463c32112307bc0385cca29",
)
OPENVIKING_IMAGE = os.environ.get(
    "OC_PERSONAL_OPENVIKING_IMAGE",
    "ghcr.io/volcengine/openviking@sha256:b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b",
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
            "OC_EMBEDDING_API_BASE": f"http://{MODEL_CONTAINER_IP}:8080/v1",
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
            f"http://127.0.0.1:{LIVE_PORT}/app",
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
