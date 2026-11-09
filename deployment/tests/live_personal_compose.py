#!/usr/bin/env python3
"""Opt-in real eight-service Personal first-run acceptance.

This gate exercises the current Panel-less, local-content runtime. It owns a
fresh temporary Instance and Compose project, publishes only isolated loopback
ports, proves the managed Team path used by Automation, restarts the whole
stack, and removes only those explicitly owned resources.
"""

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

from deployment.config import (
    runtime_owned_environment,
    write_environment,
    write_private_config,
)
from deployment.instance import initialize_instance
from deployment.pairing import ensure_instance_identity
from deployment.personal_first_run import (
    load_personal_runtime_environment,
    prepare_personal_runtime,
)
from oc_app.modules.team.api.types import same_profile_version

OC_APP_IMAGE = os.environ.get(
    "OC_PERSONAL_OC_APP_IMAGE", "contextoctopus-personal-oc-app:verify",
)
EDGE_IMAGE = os.environ.get(
    "OC_PERSONAL_EDGE_IMAGE", "contextoctopus-personal-edge:verify",
)
OMNIGENT_IMAGE = os.environ.get(
    "OC_PERSONAL_OMNIGENT_IMAGE", "contextoctopus-personal-omnigent:verify",
)
AUTOMATION_IMAGE = os.environ.get(
    "OC_PERSONAL_WORK_AUTOMATION_IMAGE", "contextoctopus-personal-work-automation:verify",
)
KANBOARD_IMAGE = os.environ.get(
    "OC_PERSONAL_KANBOARD_IMAGE",
    "oc.enjoyapier.cloud/contextoctopus/mirror/kanboard@"
    "sha256:e9dc25fa37246a89a9b353b5657222961bd221afa463c32112307bc0385cca29",
)
POSTGRES_IMAGE = os.environ.get(
    "OC_PERSONAL_POSTGRES_IMAGE",
    "oc.enjoyapier.cloud/contextoctopus/mirror/postgres@"
    "sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139",
)
LIVE_PORT = int(os.environ.get("OC_PERSONAL_LIVE_PORT", "18787"))
LIVE_WORKBENCH_PORT = int(os.environ.get("OC_PERSONAL_LIVE_WORKBENCH_PORT", "16767"))
EXPECTED_SERVICES = {
    "edge", "oc-app", "kanboard", "omnigent-postgres", "omnigent-server",
    "prefect-postgres", "prefect-server", "work-automation",
}


class LiveFailure(RuntimeError):
    """The isolated Personal stack failed a bounded acceptance step."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def run(
    command: tuple[str, ...], *, cwd: Path, phase: str, timeout: int = 300,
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
        fingerprint = hashlib.sha256(evidence.encode()).hexdigest()[:12]
        detail = ""
        if os.environ.get("OC_PERSONAL_LIVE_DEBUG") == "1":
            safe = re.sub(r"[A-Za-z0-9_~+=-]{32,}", "<redacted>", evidence[-2000:])
            detail = "; " + " ".join(safe.split())
        raise LiveFailure(f"{phase} failed (evidence {fingerprint}{detail})")
    return done.stdout


def free_port(port: int) -> None:
    if not 1024 <= port <= 65535:
        raise LiveFailure("live test port is outside the supported range")
    with socket.socket() as candidate:
        try:
            candidate.bind(("127.0.0.1", port))
        except OSError as error:
            raise LiveFailure(f"loopback port {port} is already owned") from error


def request(
    url: str, *, headers: dict[str, str] | None = None, timeout: int = 5,
) -> tuple[int | None, bytes, dict[str, str]]:
    value = urllib.request.Request(url, headers=headers or {}, method="GET")
    try:
        with urllib.request.build_opener(NoRedirect).open(value, timeout=timeout) as response:
            return int(response.status), response.read(16 * 1024 * 1024), dict(response.headers)
    except urllib.error.HTTPError as error:
        return int(error.code), error.read(16 * 1024 * 1024), dict(error.headers)
    except (OSError, TimeoutError):
        return None, b"", {}


def wait_request(
    url: str, *, statuses: set[int], headers: dict[str, str] | None = None,
    timeout: int = 180,
) -> tuple[int, bytes, dict[str, str]]:
    deadline = time.monotonic() + timeout
    last: int | None = None
    while time.monotonic() < deadline:
        status, body, response_headers = request(url, headers=headers)
        last = status
        if status in statuses:
            return int(status), body, response_headers
        time.sleep(0.5)
    raise LiveFailure(f"HTTP acceptance timed out (last status {last})")


def compose_rows(value: str) -> list[dict[str, object]]:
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


def roster(origin: str, token: str) -> dict:
    status, body, _ = wait_request(
        origin + "/v1/team/roster",
        statuses={200},
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        timeout=240,
    )
    try:
        value = json.loads(body)
    except json.JSONDecodeError as error:
        raise LiveFailure("managed Team roster is not JSON") from error
    roles = value.get("roles") if isinstance(value, dict) else None
    if status != 200 or not isinstance(roles, list) or not roles:
        raise LiveFailure("managed Team roster is unavailable")
    for role in roles:
        version = role.get("graph_version") if isinstance(role, dict) else None
        if not isinstance(version, dict) or not version.get("definition_digest"):
            raise LiveFailure("managed Team roster has an unpinned role")
    return value


def cleanup_owned_data(docker: str, root: Path) -> None:
    """Remove only the fresh test tree, including provider-owned PostgreSQL files."""
    subprocess.run(
        (
            docker, "run", "--rm", "--pull=never", "--network=none",
            "--mount", f"type=bind,source={root},target=/owned-test-data",
            "--entrypoint", "/bin/sh", KANBOARD_IMAGE,
            "-c", "find /owned-test-data -mindepth 1 -delete",
        ),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"PATH": os.environ.get("PATH", "")},
    )


def main() -> int:
    if os.environ.get("OC_PERSONAL_COMPOSE_LIVE") != "1":
        print("SKIP: set OC_PERSONAL_COMPOSE_LIVE=1 on a Docker host")
        return 0
    if os.geteuid() == 0:
        raise LiveFailure("run as the non-root Instance owner")
    docker = shutil.which("docker")
    if docker is None:
        raise LiveFailure("Docker CLI is unavailable")
    free_port(LIVE_PORT)
    free_port(LIVE_WORKBENCH_PORT)
    for image in (
        OC_APP_IMAGE, EDGE_IMAGE, KANBOARD_IMAGE, OMNIGENT_IMAGE,
        POSTGRES_IMAGE, AUTOMATION_IMAGE,
    ):
        run((docker, "image", "inspect", image), cwd=ROOT, phase="image-inspect", timeout=30)

    parent = Path("/var/tmp") if Path("/var/tmp").is_dir() else Path(tempfile.gettempdir())
    raw_root = Path(tempfile.mkdtemp(prefix="contextoctopus-personal-live-", dir=parent))
    os.chmod(raw_root, 0o700)
    instance_root = raw_root / "instance"
    project = "contextoctopus-live-" + secrets.token_hex(4)
    compose = ROOT / "deployment/server/compose.yaml"
    override = raw_root / "live-port.yaml"
    override.write_text(
        "services:\n"
        "  edge:\n"
        "    ports: !override\n"
        "      - target: 8080\n"
        f"        published: \"{LIVE_PORT}\"\n"
        "        host_ip: 127.0.0.1\n"
        "        protocol: tcp\n"
        "  omnigent-server:\n"
        "    ports: !override\n"
        "      - target: 8000\n"
        f"        published: \"{LIVE_WORKBENCH_PORT}\"\n"
        "        host_ip: 127.0.0.1\n"
        "        protocol: tcp\n"
        "  oc-app:\n"
        "    environment:\n"
        "      PYTHONFAULTHANDLER: \"1\"\n",
        encoding="utf-8",
    )
    override.chmod(0o600)
    prefix: tuple[str, ...] = (
        docker, "compose", "--project-name", project,
        "--project-directory", str(compose.parent),
        "--env-file", str(instance_root / "config/runtime.env"),
        "--file", str(compose), "--file", str(override),
    )
    origin = f"http://127.0.0.1:{LIVE_PORT}"
    try:
        initialize_instance(
            instance_root,
            target="local",
            instance_id=secrets.token_hex(16),
            created_at="2026-11-09T00:00:00Z",
            apply=True,
        )
        home_public = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        user_environment = {
            "OC_APP_ALLOWED_HOSTS": (
                f"oc-app:8932,127.0.0.1:{LIVE_PORT},localhost:{LIVE_PORT}"
            ),
            "OC_COOKIE_SECURE": "0",
            "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64": base64.b64encode(home_public).decode(),
            "OC_OFFICIAL_HOME_ORIGIN": "https://official.example",
            "OC_OMNIGENT_PUBLIC_ORIGIN": f"http://127.0.0.1:{LIVE_WORKBENCH_PORT}",
            "OC_PRIVATE_PUBLIC_ORIGIN": origin,
        }
        identity = ensure_instance_identity(instance_root)
        environment = {
            **user_environment,
            **runtime_owned_environment(
                instance_root,
                instance_id=identity["instance_id"],
                instance_key_thumbprint=identity["public_key_thumbprint"],
            ),
            "CONTEXTOCTOPUS_EDGE_IMAGE": EDGE_IMAGE,
            "CONTEXTOCTOPUS_KANBOARD_IMAGE": KANBOARD_IMAGE,
            "CONTEXTOCTOPUS_OC_APP_IMAGE": OC_APP_IMAGE,
            "CONTEXTOCTOPUS_OMNIGENT_IMAGE": OMNIGENT_IMAGE,
            "CONTEXTOCTOPUS_POSTGRES_IMAGE": POSTGRES_IMAGE,
            "CONTEXTOCTOPUS_RELEASE_VERSION": "0.0.0-live",
            "CONTEXTOCTOPUS_WORK_AUTOMATION_IMAGE": AUTOMATION_IMAGE,
        }
        write_private_config(
            instance_root / "config/instance.json", user_environment, apply=True,
        )
        prepare_personal_runtime(instance_root, environment, apply=True)
        environment.update(load_personal_runtime_environment(instance_root))
        write_environment(instance_root / "config/runtime.env", environment, apply=True)

        run((*prefix, "config", "--quiet"), cwd=compose.parent, phase="compose-config")
        run(
            (*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m",
             "oc_app.hosts.cli.storage_sql", "init"),
            cwd=compose.parent,
            phase="sql-schema",
        )
        run(
            (*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m",
             "oc_app.hosts.cli.storage_sql", "activate",
             "--storage-root", "/var/lib/contextoctopus/storage", "--mode", "fresh",
             "--source-digest", "sha256:personal-live-fixture", "--approved"),
            cwd=compose.parent,
            phase="sql-activation",
        )
        owner_output = run(
            (*prefix, "run", "--rm", "--no-deps", "--pull", "never",
             "--entrypoint", "python", "oc-app", "-m",
             "deployment.personal_owner_bootstrap"),
            cwd=compose.parent,
            phase="sql-owner-activation",
        )
        owners = json.loads(owner_output)
        if owners.get("ok") is not True or len(owners.get("owners", [])) != 4:
            raise LiveFailure("Personal SQL owner activation evidence is invalid")

        run(
            (*prefix, "up", "--detach", "--wait", "--wait-timeout", "360", "--pull", "never"),
            cwd=compose.parent,
            phase="full-stack-start",
            timeout=420,
        )
        wait_request(origin + "/healthz", statuses={200}, timeout=60)
        cockpit_status, cockpit, _ = wait_request(
            origin + "/cockpit", statuses={200}, timeout=60,
        )
        if b"ContextOctopus" not in cockpit:
            raise LiveFailure("Cockpit release content was not served")
        me_status, me, _ = wait_request(origin + "/v1/me", statuses={200}, timeout=60)
        if json.loads(me).get("login_required") is not True:
            raise LiveFailure("fresh Instance did not expose the browser login boundary")
        login_status, _, login_headers = wait_request(
            origin + "/v1/auth/start?return_to=/cockpit", statuses={302, 303}, timeout=60,
        )
        if not str(login_headers.get("Location") or login_headers.get("location") or "").startswith(
            "https://official.example/"
        ):
            raise LiveFailure("browser login did not hand off to Official Home")

        token = environment["OC_AUTOMATION_TEAM_TOKEN"]
        first_roster = roster(origin, token)
        worker_read = json.loads(run(
            (*prefix, "exec", "-T", "work-automation", "python", "-c",
             "import json; from automation.runtime import _team_catalog; "
             "rows=_team_catalog().profiles(); "
             "print(json.dumps({'ok':bool(rows),'count':len(rows)}))"),
            cwd=compose.parent,
            phase="automation-team-read",
            timeout=60,
        ))
        if worker_read.get("ok") is not True:
            raise LiveFailure("Automation could not read the served managed Team")

        rows = compose_rows(run(
            (*prefix, "ps", "--format", "json"),
            cwd=compose.parent,
            phase="compose-status",
        ))
        services = {str(row.get("Service") or "") for row in rows}
        if services != EXPECTED_SERVICES or len(rows) != 8:
            raise LiveFailure("the Personal stack did not produce exactly eight services")
        if any(
            row.get("State") != "running" or row.get("Health") not in {"", "healthy"}
            for row in rows
        ):
            raise LiveFailure("a Personal service is not running and healthy")

        run((*prefix, "restart"), cwd=compose.parent, phase="full-stack-restart", timeout=240)
        run(
            (*prefix, "up", "--detach", "--wait", "--wait-timeout", "360", "--pull", "never"),
            cwd=compose.parent,
            phase="restart-ready",
            timeout=420,
        )
        second_roster = roster(origin, token)
        first_versions = {
            row["name"]: row["graph_version"] for row in first_roster["roles"]
        }
        second_versions = {
            row["name"]: row["graph_version"] for row in second_roster["roles"]
        }
        stable_coordinates = {
            "graph_id", "node_id", "revision", "definition_digest",
            "manifest_digest", "skill_node_ids", "profile_digest",
        }
        if first_versions.keys() != second_versions.keys() or any(
            not same_profile_version(first_versions[name], second_versions[name])
            or any(
                first_versions[name].get(field) != second_versions[name].get(field)
                for field in stable_coordinates
            )
            for name in first_versions
        ):
            raise LiveFailure("managed Team logical pins changed across a no-upgrade restart")

        print(json.dumps({
            "schema": "contextoctopus.personal-compose-live/1",
            "ok": True,
            "service_count": len(rows),
            "services": sorted(services),
            "cockpit_status": cockpit_status,
            "me_status": me_status,
            "login_status": login_status,
            "managed_team_roles": len(first_roster["roles"]),
            "automation_team_roles": worker_read["count"],
            "restart_persistence": True,
            "content_provider": "local",
            "panel_present": False,
            "openviking_present": False,
            "hermes_present": False,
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
            print("LIVE_DIAGNOSTIC " + json.dumps(diagnostic.stdout.splitlines()), flush=True)
        retain = os.environ.get("OC_PERSONAL_LIVE_RETAIN") == "1"
        if retain:
            print(
                "LIVE_RETAINED " + json.dumps({"project": project, "root": str(raw_root)}),
                flush=True,
            )
        elif (instance_root / "config/runtime.env").is_file():
            subprocess.run(
                (*prefix, "down", "--volumes", "--remove-orphans", "--timeout", "20"),
                cwd=compose.parent,
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
                env={"PATH": os.environ.get("PATH", "")},
            )
        if not retain:
            cleanup_owned_data(docker, raw_root)
            try:
                raw_root.rmdir()
            except OSError:
                print(f"CLEANUP_ATTENTION: retained owned test root {raw_root}", file=sys.stderr)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (LiveFailure, OSError, subprocess.SubprocessError, ValueError) as error:
        print(json.dumps({
            "schema": "contextoctopus.personal-compose-live/1",
            "ok": False,
            "reason": str(error),
        }, sort_keys=True), file=sys.stderr)
        raise SystemExit(1)
