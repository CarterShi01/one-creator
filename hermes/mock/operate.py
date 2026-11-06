"""Independent mock command entry. Plan is offline; Docker requires explicit opt-in."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import re
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hermes.mock_runtime import render, source_manifest, load_mock_locks


def controlled_environment(values, project, ambient=None):
    """Only the reviewed file supplies Compose interpolation, never shell exports."""
    ambient = os.environ if ambient is None else ambient
    if any(ambient.get(k) for k in ambient if k.startswith("DOCKER_")):
        raise ValueError("ambient Docker configuration prohibited; local socket only")
    if any(k.startswith(("DOCKER_", "COMPOSE_")) for k in values):
        raise ValueError("private file cannot configure Docker or Compose control variables")
    if values.get("HERMES_MOCK_PROJECT", project) != project:
        raise ValueError("private project and explicit project differ")
    for key in ("UID", "GID"):
        if not re.fullmatch(r"[0-9]+", values.get(key, "1000")):
            raise ValueError("invalid private runtime user/group")
    # HOME and Docker config/context are deliberately not inherited. --config
    # below points to an empty private directory; --host pins the local socket.
    env = {k: ambient[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "TMP", "TEMP") if k in ambient}
    env.update({k: v for k, v in values.items() if isinstance(v, str)})
    env["HERMES_MOCK_PROJECT"] = project
    env.setdefault("UID", "1000")
    env.setdefault("GID", "1000")
    return env


def local_docker(command, folder):
    return [command[0], "--config", str(folder), "--host", "unix:///var/run/docker.sock", *command[1:]]


def commands(action, compose, env_file, project, *, enable_n8n=False):
    if not project.startswith("hermes-mock"):
        raise ValueError("mock project must start with hermes-mock; never use core project")
    prefix = ["docker", "compose", "--project-name", project, "--env-file", str(env_file), "-f", str(compose)]
    if enable_n8n:
        prefix.extend(("--profile", "n8n"))
    if action == "up":
        return [prefix + ["up", "-d", "--wait", "--wait-timeout", "600"]]
    if action == "stop":
        return [prefix + ["stop"]]
    if action == "verify":
        return [prefix + ["ps", "--format", "json"]]
    raise ValueError("unsupported lifecycle action")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("plan", "render", "build", "up", "stop", "verify", "migration-plan"))
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--project", default="hermes-mock")
    parser.add_argument("--enable-n8n", action="store_true",
                        help="include the optional Hermes-owned n8n service")
    parser.add_argument("--confirm-runtime", action="store_true")
    args = parser.parse_args()
    if args.action == "render":
        print(yaml.safe_dump(render(), sort_keys=False))
        return 0
    if args.action == "migration-plan":
        print(json.dumps({"automatic_cutover": False, "preserve": ["all old Homes", "sessions", "jobs", "named volumes", "tasks", "gateway", "router", "Omnigent"],
            "steps": ["Stop only old Hermes writers/tickers; do not run core down or down --volumes",
                      "Use migrate.py preflight --role ROLE --source-type home|state; conversation maps to role root, resource Homes to role/home; full resource state retains receipts/workspaces",
                      "Owner supplies ordinary per-role OC identities and existing model credentials separately",
                      "Conversation old profile must point at public OC MCP and chosen external model router",
                      "Plan/build independent images; start mock project; validate persisted jobs/sessions and public MCP",
                      "Reconcile source schedules only in mock Cron Home after owner review",
                      "Rollback: stop mock writers and restart original Hermes containers with untouched original Homes" ]}, indent=2))
        return 0
    if args.action == "plan":
        print(json.dumps({"project": args.project, "services": list(render()["services"]),
                          "sources": source_manifest(), "writes_state": False,
                          "contexture_materialization": "not required: public remote MCP only"}, indent=2))
        return 0
    if not args.confirm_runtime:
        parser.error("runtime operations require --confirm-runtime")
    if args.action == "build":
        env = controlled_environment({}, args.project)
        from hermes.build import source_manager
        for lock in load_mock_locks():
            if lock.id not in {"hermes-agent", "hermes-webui"}:
                continue
            source_manager.fetch_checkout(lock)
            source = source_manager.materialize(lock)
            role = "agent" if lock.id == "hermes-agent" else "webui"
            base = "hermes-mock/" + role + ":base"
            with tempfile.TemporaryDirectory(prefix="hermes-docker-") as folder:
                subprocess.run(local_docker(["docker", "build", "-t", base, str(source)], folder), check=True, env=env)
                subprocess.run(local_docker(["docker", "build", "--build-arg", "BASE=" + base,
                                "-t", "hermes-mock/" + role + ":locked",
                                str(ROOT / "hermes/build" / role)], folder), check=True, env=env)
        return 0
    if args.env_file is None or not args.env_file.is_file() or args.env_file.is_symlink():
        parser.error("explicit private mock --env-file required; never fall back to core .env")
    if args.env_file.stat().st_mode & 0o077:
        parser.error("mock --env-file must not be accessible to group or other users")
    from dotenv import dotenv_values
    values = dict(dotenv_values(args.env_file, interpolate=False))
    env = controlled_environment(values, args.project)
    if args.action == "up":
        from hermes.mock.preflight import validate
        # Only this explicit private file supplies launch values; do not merge
        # ambient OC credentials or default repository .env.
        validate(values)
    with tempfile.TemporaryDirectory(prefix="hermes-mock-") as folder:
        compose = Path(folder) / "compose.yaml"
        compose.write_text(yaml.safe_dump(render(), sort_keys=False))
        empty_env = Path(folder) / "empty.env"
        empty_env.touch(mode=0o600)
        docker_config = Path(folder) / "docker"
        docker_config.mkdir(mode=0o700)
        for command in commands(args.action, compose, empty_env, args.project,
                                enable_n8n=args.enable_n8n):
            subprocess.run(local_docker(command, docker_config), check=True, cwd=ROOT, env=env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
