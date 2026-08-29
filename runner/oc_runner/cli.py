#!/usr/bin/env python3
"""Configuration and command surface for the Prefect-backed OC Runner."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import stat
import subprocess
import sys
import tempfile

import yaml

from . import registry as DRIVER_REGISTRY
from .oc_app_client import OcAppClient


OC_DIR = os.path.abspath(os.path.expanduser(os.environ.get("OC_HOME") or "~/.oc"))
CONFIG_PATH = os.path.abspath(os.path.expanduser(
    os.environ.get("OC_RUNNER_CONFIG") or os.path.join(OC_DIR, "runner.yaml")))
ENV_PATH = os.path.abspath(os.path.expanduser(
    os.environ.get("OC_RUNNER_ENV") or os.path.join(OC_DIR, "runner.env")))
RUNNER_DIR = os.path.join(OC_DIR, "runner")
RUNNER_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_CONFIG = {
    "version": 5,
    "enabled": False,
    "execution": {"backend": "prefect"},
    "runner_id": "",
    "hand_ref": "",
    "projects": {},
    "engine": "hermes",
    "driver": "hermes-acp",
    "poll": {"idle_seconds": 30},
    "presence": {"heartbeat_seconds": 30, "capacity": 1},
    "workspace": {
        "isolation": "worktree", "root": "~/.oc/workspaces",
        "allow_dirty_source": False, "allow_shared": False,
    },
    "runlog": {"dir": "~/.oc/runlogs", "keep_days": 30, "push": False},
    "gateway": {
        "url": "", "key": "", "workspace": "", "model": "", "provider": "",
        "toolsets": [], "observe_seconds": 2, "max_run_seconds": 3600,
    },
    "drivers": {
        "hermes-acp": {
            "enabled": True, "transport": "acp", "gateway": {"url": ""}},
        "claude-code-acp": {
            "enabled": False, "transport": "acp", "gateway": {"url": ""}},
        "codex-acp": {
            "enabled": False, "transport": "acp", "gateway": {"url": ""}},
    },
    "runtime": {
        "enabled": False, "server_url": "", "token_file": "", "auth_file": "",
        "agent_mode": "session-bundle",
        "provider_agent_ref": "", "provider_host_ref": "", "provider_harness": "",
        "provider_agent_version": 0, "agent_spec_revision": "",
        "agent_bundle_sha256": "", "agent_policy_revision": "", "agent_policy": {},
        "projects": [], "session_provider": "inherit",
        "model_override": "", "reasoning_effort": "",
        "observe_seconds": 2, "max_run_seconds": 3600,
        "orchestration": {
            "enabled": False, "developer_role_ref": "",
            "reviewer_role_ref": "", "fixer_role_ref": "",
            "max_fixer_rounds": 1, "session_attempts": 2,
            "retention": "keep",
        },
    },
}

NOT_ENABLED_MSG = "本机 runner 未启用,改 ~/.oc/runner.yaml"
DRIVER_EXECUTOR = DRIVER_REGISTRY.executors()
SUPPORTED_DRIVERS = DRIVER_REGISTRY.runnable_names()
FUTURE_DRIVERS = DRIVER_REGISTRY.future_names()


def normalize_projects(raw):
    """Normalize project configuration to ``{slug: workdir|spec|None}``."""
    if isinstance(raw, dict):
        out = {}
        for key, value in raw.items():
            if isinstance(value, dict):
                item = dict(value)
                item["workdir"] = str(item.get("workdir")) if item.get("workdir") else None
                out[str(key)] = item
            else:
                out[str(key)] = str(value) if value else None
        return out
    if isinstance(raw, str):
        return {raw: None} if raw else {}
    if isinstance(raw, (list, tuple)):
        return {str(value): None for value in raw if value}
    return {}


def workdir_for(cfg, project):
    """Return the exact local checkout for a Card project; never guess."""
    value = (cfg.get("projects") or {}).get(str(project or ""))
    if isinstance(value, dict):
        value = value.get("workdir")
    return os.path.abspath(os.path.expanduser(value)) if value else None


def runtime_workdir_for(cfg, project):
    """Exact absolute workspace on the selected Omnigent Host."""
    value = (cfg.get("projects") or {}).get(str(project or ""))
    if isinstance(value, dict):
        value = value.get("runtime_workspace") or value.get("workdir")
    return str(value) if value and os.path.isabs(os.path.expanduser(str(value))) else None


def load_config(path=None):
    path = path or CONFIG_PATH
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as stream:
            loaded = yaml.safe_load(stream) or {}
        for key, value in loaded.items():
            if isinstance(value, dict) and isinstance(cfg.get(key), dict):
                cfg[key].update(value)
            else:
                cfg[key] = value
    cfg["projects"] = normalize_projects(cfg.get("projects"))
    runtime = dict(cfg.get("runtime") or {})
    agent_mode = str(runtime.get("agent_mode") or "session-bundle").strip().lower()
    if agent_mode not in {"session-bundle", "registered-agent"}:
        raise ValueError("runtime.agent_mode must be session-bundle or registered-agent")
    runtime["agent_mode"] = agent_mode
    provider = str(
        os.environ.get("OC_RUNNER_SESSION_PROVIDER")
        or runtime.get("session_provider") or "inherit"
    ).strip().lower()
    if provider not in {"inherit", "acp-gateway", "omnigent"}:
        raise ValueError(
            "runtime.session_provider/OC_RUNNER_SESSION_PROVIDER must be "
            "inherit, acp-gateway, or omnigent"
        )
    runtime["session_provider"] = provider
    if os.environ.get("OC_RUNNER_SESSION_PROVIDER"):
        runtime["enabled"] = provider == "omnigent"
    allow = os.environ.get("OC_RUNNER_OMNIGENT_PROJECTS")
    if allow is not None:
        runtime["projects"] = [value.strip() for value in allow.split(",") if value.strip()]
    from .runtime_orchestration import valid_config as valid_orchestration_config
    if not valid_orchestration_config(runtime):
        raise ValueError(
            "runtime.orchestration requires session-bundle, three distinct agent:// Roles, "
            "max_fixer_rounds 0..5, session_attempts 1..5 and retention "
            "keep|archive-release"
        )
    cfg["runtime"] = runtime
    return cfg


def _driver_for_provider(base_driver: str, provider: str) -> str:
    """Map one executor to a concrete protocol lane without changing Hand."""
    executor = DRIVER_EXECUTOR.get(base_driver)
    if not executor:
        return base_driver
    suffix = "omnigent" if provider == "omnigent" else "acp"
    candidate = f"{executor}-{suffix}"
    if candidate not in SUPPORTED_DRIVERS:
        raise ValueError(f"no {provider} driver for executor:{executor}")
    return candidate


def driver_for_project(cfg: dict, project: str) -> str:
    """Select one lane for one Project; non-canaries stay on the old lane."""
    base = str(cfg.get("driver") or "")
    runtime = cfg.get("runtime") if isinstance(cfg.get("runtime"), dict) else {}
    provider = str(runtime.get("session_provider") or "inherit").strip().lower()
    if provider == "inherit":
        return base
    if provider == "acp-gateway":
        return _driver_for_provider(base, provider)
    allowed = {str(value) for value in runtime.get("projects") or []}
    return _driver_for_provider(
        base, "omnigent" if str(project) in allowed else "acp-gateway"
    )


def project_drivers(cfg: dict) -> dict[str, str]:
    return {
        str(project): driver_for_project(cfg, str(project))
        for project in (cfg.get("projects") or {})
    }


def assert_legacy_cli_env(cfg):
    """Fail closed if an obsolete CLI lane could use a billed API key."""
    if cfg.get("driver") == "cli" and os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("✗ legacy CLI driver 已退役；请改用 ACP driver 并 unset ANTHROPIC_API_KEY")


def _load_env_file():
    if not os.path.isfile(ENV_PATH):
        return
    with open(ENV_PATH, encoding="utf-8") as stream:
        for line in stream:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def build_oc_app_client():
    _load_env_file()
    client_home = os.path.abspath(os.path.expanduser(
        os.environ.get("OC_CLIENT_HOME") or "~/.oc/client"))
    base = os.environ.get("OC_APP_BASE_URL") or _read_private(
        os.path.join(client_home, "app-base-url"))
    if not base:
        sys.exit("✗ OC Client 没有 OC App endpoint——在 Agent 内运行 /oc repair")
    token = os.environ.get("OC_TOKEN") or _read_private(
        os.path.join(client_home, "credentials", "runner-token"))
    if not token:
        sys.exit("✗ Runner credential 未授权——在 Agent 内运行 /runner start 完成项目级授权")
    return OcAppClient(base, token)


def _read_private(path):
    try:
        if os.stat(path).st_mode & 0o077:
            return ""
        with open(path, encoding="utf-8") as stream:
            return stream.read().strip()
    except OSError:
        return ""


def _next_work_args(cfg, project, limit=1):
    args = {
        "project": project, "automated": True,
        "limit": max(1, min(32, int(limit or 1))),
        "runner_id": runner_identity(cfg),
    }
    selected_name = driver_for_project(cfg, str(project or ""))
    executor = DRIVER_EXECUTOR.get(selected_name)
    if executor:
        args["executor"] = executor
    hand_ref = str(cfg.get("hand_ref") or os.environ.get("OC_HAND_REF") or "").strip()
    if hand_ref:
        args["hand_ref"] = hand_ref
    selected = DRIVER_REGISTRY.get(selected_name)
    if selected is not None and selected.descriptor.protocol == "omnigent":
        host_ref = str((cfg.get("runtime") or {}).get("provider_host_ref") or "").strip()
        if host_ref:
            args["runtime_host_ref"] = host_ref
    return args


def runner_identity(cfg):
    explicit = str(cfg.get("runner_id") or os.environ.get("OC_RUNNER_ID") or "").strip()
    if explicit:
        return explicit
    host = platform.node().strip() or "unknown-host"
    hand = str(os.environ.get("OC_HAND") or "runner").strip()
    return f"{host}:{hand}"


def _has(command):
    from shutil import which
    return which(command) is not None


def cmd_start(_args):
    _load_env_file()
    cfg = load_config()
    if not cfg["enabled"]:
        print(NOT_ENABLED_MSG)
        return 0
    assert_legacy_cli_env(cfg)
    backend = str((cfg.get("execution") or {}).get("backend") or "prefect")
    if backend != "prefect":
        raise SystemExit("execution.backend 仅支持 prefect；legacy Supervisor 已按 ADR 0119 退役")
    from . import presence
    try:
        presence.validate_identity(cfg)
    except ValueError as error:
        raise SystemExit(f"✗ {error}") from error
    from .prefect_flow import serve_runner
    with presence.reporting(cfg):
        serve_runner(CONFIG_PATH, cfg)
    return 0


def cmd_once(_args):
    _load_env_file()
    cfg = load_config()
    if not cfg["enabled"]:
        print(NOT_ENABLED_MSG)
        return 0
    assert_legacy_cli_env(cfg)
    from . import presence
    try:
        presence.validate_identity(cfg)
    except ValueError as error:
        raise SystemExit(f"✗ {error}") from error
    from .prefect_flow import card_flow
    with presence.reporting(cfg):
        results = [card_flow(CONFIG_PATH, project) for project in cfg.get("projects") or {}]
    print("had_work: %s" % any(result.get("sig") != "idle" for result in results))
    return 0


def _systemd_unit_text():
    with open(os.path.join(RUNNER_ROOT, "service", "oc-run.service"), encoding="utf-8") as stream:
        return stream.read()


def _install_systemd():
    unit_dir = os.path.expanduser("~/.config/systemd/user")
    os.makedirs(unit_dir, exist_ok=True)
    template_path = os.path.join(RUNNER_ROOT, "service", "oc-run@.service")
    with open(template_path, encoding="utf-8") as stream:
        template = stream.read()
    for name, body in (("oc-run.service", _systemd_unit_text()),
                       ("oc-run@.service", template)):
        path = os.path.join(unit_dir, name)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(body)
        print(f"· 已写 {path}")
    if not _has("systemctl"):
        print("⚠ 没有 systemctl；请用 `oc run start` 前台运行")
        return
    for command in (("systemctl", "--user", "daemon-reload"),):
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            print(f"⚠ {' '.join(command)} 失败:{result.stderr.strip()}")


def _install_windows():
    os.makedirs(RUNNER_DIR, exist_ok=True)
    launcher_path = os.path.join(RUNNER_DIR, "run.ps1")
    launcher = (
        "Get-Content \"$env:USERPROFILE\\.oc\\runner.env\" -ErrorAction SilentlyContinue | ForEach-Object {\n"
        "  if ($_ -match '^([^#=]+)=(.*)$') { Set-Item -Path \"env:$($Matches[1])\" -Value $Matches[2] }\n"
        "}\npython \"$env:USERPROFILE\\.oc\\runner\\oc_runner.py\" start\n"
    )
    with open(launcher_path, "w", encoding="utf-8") as stream:
        stream.write(launcher)
    if not _has("schtasks"):
        print(f"⚠ 没有 schtasks；请手动运行 {launcher_path}")
        return
    command = ("schtasks", "/Create", "/TN", "OC-Run", "/SC", "ONLOGON", "/TR",
               f'powershell -NoProfile -ExecutionPolicy Bypass -File "{launcher_path}"',
               "/RL", "LIMITED", "/F")
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        print(f"⚠ 计划任务创建失败:{result.stderr.strip()}")
    else:
        subprocess.run(("schtasks", "/Change", "/TN", "OC-Run", "/DISABLE"),
                       capture_output=True, text=True)


def _persist_env():
    os.makedirs(OC_DIR, exist_ok=True)
    keys = (
        "OC_HAND", "OC_RUNNER_ID", "OC_HAND_REF",
        "OC_HERMES_GATEWAY_URL", "OC_RUNNER_GATEWAY_KEY", "OC_HERMES_GATEWAY_KEY",
        "PREFECT_API_URL", "PREFECT_HOME", "PREFECT_RESULTS_LOCAL_STORAGE_PATH",
    )
    lines = [f"{key}={os.environ[key]}" for key in keys if os.environ.get(key)]
    if not lines:
        print("· Runner endpoint/credential 由 OC Client 私有状态提供，无需持久化 shell env")
        return
    with open(ENV_PATH, "w", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
    os.chmod(ENV_PATH, 0o600)
    print(f"· 已存 {ENV_PATH}(0600)")


def _write_default_config_if_missing():
    if os.path.lexists(CONFIG_PATH):
        metadata = os.lstat(CONFIG_PATH)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise SystemExit("Runner config must be an owned regular file, not a link")
        if hasattr(os, "getuid") and metadata.st_uid != os.getuid():
            raise SystemExit("Runner config must be owned by the current OS account")
        os.chmod(CONFIG_PATH, 0o600)
        return
    _save_config(DEFAULT_CONFIG)
    print(f"· 已写默认配置 {CONFIG_PATH}(enabled: false)")


def _save_config(cfg, path=None):
    path = path or CONFIG_PATH
    directory = os.path.dirname(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".runner-", dir=directory)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            yaml.safe_dump(cfg, stream, allow_unicode=True, sort_keys=False)
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def cmd_configure(args):
    parser = argparse.ArgumentParser(prog="oc runner configure")
    parser.add_argument("--runner-id", required=True)
    parser.add_argument("--hand-ref", required=True)
    parser.add_argument("--project", action="append", required=True,
                        metavar="SLUG=ABSOLUTE_WORKDIR")
    parser.add_argument("--driver", choices=sorted(SUPPORTED_DRIVERS))
    selected = parser.parse_args(args)
    if not selected.hand_ref.startswith("hand://"):
        raise SystemExit("--hand-ref must be hand://<seat>")
    projects = {}
    for item in selected.project:
        slug, separator, workdir = item.partition("=")
        resolved = os.path.abspath(os.path.expanduser(workdir)) if separator else ""
        if not slug or not resolved or not os.path.isdir(resolved):
            raise SystemExit("--project requires SLUG=existing-absolute-workdir")
        projects[slug] = {"workdir": resolved}
    cfg = load_config()
    cfg.update({"runner_id": selected.runner_id, "hand_ref": selected.hand_ref,
                "projects": projects})
    if selected.driver:
        cfg["driver"] = selected.driver
    cfg["enabled"] = False
    _save_config(cfg)
    print("configured: true\nenabled: false")
    return 0


def _service(action):
    if platform.system() == "Windows":
        commands = (("schtasks", "/Change", "/TN", "OC-Run", "/ENABLE"),
                    ("schtasks", "/Run", "/TN", "OC-Run")) if action == "start" else (
                    ("schtasks", "/End", "/TN", "OC-Run"),
                    ("schtasks", "/Change", "/TN", "OC-Run", "/DISABLE"))
    else:
        commands = (("systemctl", "--user", "enable", "--now", "oc-run.service"),) if action == "start" else (
                    ("systemctl", "--user", "disable", "--now", "oc-run.service"),)
    if not _has(commands[0][0]):
        raise SystemExit(f"{commands[0][0]} unavailable; Runner service cannot be managed on this host")
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode and not (action == "stop" and command[1] == "/End"):
            raise SystemExit(result.stderr.strip() or "Runner service operation failed")


def cmd_enable(_args):
    cfg = load_config()
    try:
        from . import presence
        presence.validate_identity(cfg)
    except ValueError as error:
        raise SystemExit(f"✗ {error}") from error
    client_home = os.path.abspath(os.path.expanduser(
        os.environ.get("OC_CLIENT_HOME") or "~/.oc/client"))
    token_path = os.path.join(client_home, "credentials", "runner-token")
    if not _read_private(token_path):
        raise SystemExit("✗ Runner credential missing; Agent must authorize it first")
    cfg["enabled"] = True
    _save_config(cfg)
    try:
        _service("start")
    except BaseException:
        cfg["enabled"] = False
        _save_config(cfg)
        raise
    print("enabled: true")
    return 0


def cmd_disable(_args):
    cfg = load_config(); cfg["enabled"] = False; _save_config(cfg)
    _service("stop")
    print("enabled: false")
    return 0


def cmd_install(_args):
    _write_default_config_if_missing()
    _persist_env()
    _install_windows() if platform.system() == "Windows" else _install_systemd()
    return 0


def cmd_status(_args):
    _load_env_file()
    cfg = load_config()
    print("== oc run status ==")
    print(f"  enabled: {cfg['enabled']}")
    print(f"  execution: {(cfg.get('execution') or {}).get('backend', 'prefect')}")
    print(f"  runner_id: {runner_identity(cfg)}")
    routes = project_drivers(cfg)
    for slug, spec in sorted((cfg.get("projects") or {}).items()):
        workdir = spec.get("workdir") if isinstance(spec, dict) else spec
        print(
            f"  project: {slug} → {workdir or '⚠ 未配 workdir(fail-closed)'}"
            f"  driver={routes.get(slug) or '-'}"
        )
    if not cfg.get("projects"):
        print("  projects: (未配置——不会领取任何卡)")
    print(f"  poll_interval: {(cfg.get('poll') or {}).get('idle_seconds', 30)}s")
    print(f"  engine: {cfg.get('engine')}  base_driver: {cfg.get('driver')}")
    for driver_name in sorted(set(routes.values()) or {str(cfg.get("driver") or "")}):
        selected = DRIVER_REGISTRY.get(driver_name)
        if selected and selected.descriptor.runnable:
            health = selected.health(cfg)
            print(f"  driver_health[{driver_name}]: {'ready' if health.ready else 'blocked'}"
                  + (f" ({health.reason})" if health.reason else ""))
        elif driver_name in FUTURE_DRIVERS:
            print(f"  driver_status[{driver_name}]: future-slot")
        elif driver_name not in SUPPORTED_DRIVERS:
            print(f"  driver_status[{driver_name}]: unsupported")
    from .presence import readiness
    ready = readiness(cfg)
    print(f"  claim_readiness: {'ready' if ready.ready else 'blocked'}"
          + (f" ({ready.reason})" if ready.reason else ""))
    return 0


def omnigent_canary_preflight(cfg: dict) -> dict:
    """Build a redacted, non-mutating M8 cutover receipt."""
    from . import presence

    runtime = cfg.get("runtime") if isinstance(cfg.get("runtime"), dict) else {}
    routes = project_drivers(cfg)
    targets = sorted(
        project for project, driver_name in routes.items()
        if (DRIVER_REGISTRY.get(driver_name) is not None
            and DRIVER_REGISTRY.get(driver_name).descriptor.protocol == "omnigent")
    )
    reasons = []
    if str(runtime.get("session_provider") or "") != "omnigent":
        reasons.append("runner.runtime.session_provider_not_omnigent")
    if not targets:
        reasons.append("runner.runtime.canary_projects_empty")
    configured_projects = {str(value) for value in runtime.get("projects") or []}
    ghosts = sorted(configured_projects - set(routes))
    if ghosts:
        reasons.append("runner.runtime.unknown_projects:" + ",".join(ghosts))
    try:
        presence.validate_identity(cfg)
    except ValueError as error:
        reasons.append(str(error))

    health_cache = {}
    projects = []
    for project in targets:
        driver_name = routes[project]
        selected = DRIVER_REGISTRY.get(driver_name)
        if driver_name not in health_cache:
            try:
                health_cache[driver_name] = selected.health(cfg)
            except Exception as error:  # noqa: BLE001 -- preflight is fail closed
                from .models import DriverHealth
                health_cache[driver_name] = DriverHealth(
                    False, f"runner.driver.health:{type(error).__name__}",
                )
        health = health_cache[driver_name]
        workspace_declared = bool(runtime_workdir_for(cfg, project))
        ready = bool(health.ready) and workspace_declared
        reason = str(health.reason or ("" if workspace_declared else "runner.runtime.no_workspace"))[:500]
        projects.append({
            "project": project, "driver": driver_name,
            "ready": ready, "reason": reason,
        })
        if not ready:
            reasons.append(f"{project}:{reason or 'runner.runtime.not_ready'}")

    agent_mode = str(runtime.get("agent_mode") or "session-bundle")
    attestation = {
        "agent_mode": agent_mode,
        "provider_host_ref": str(runtime.get("provider_host_ref") or ""),
        "provider_harness": str(runtime.get("provider_harness") or ""),
    }
    if agent_mode == "session-bundle":
        attestation.update({
            "authority": "oc-workitem+runtime-host-link",
            "agent_receipt": "per-session-after-create",
        })
    else:
        policy = runtime.get("agent_policy") if isinstance(runtime.get("agent_policy"), dict) else {}
        try:
            policy_raw = json.dumps(
                policy, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            ).encode()
        except (TypeError, ValueError):
            policy_raw = b"invalid-agent-policy"
            reasons.append("runner.runtime.agent_policy_not_json")
        try:
            agent_version = int(runtime.get("provider_agent_version"))
        except (TypeError, ValueError):
            agent_version = None
        attestation.update({
            "provider_agent_ref": str(runtime.get("provider_agent_ref") or ""),
            "provider_agent_version": agent_version,
            "agent_spec_revision": str(runtime.get("agent_spec_revision") or ""),
            "agent_bundle_sha256": str(runtime.get("agent_bundle_sha256") or ""),
            "agent_policy_revision": str(runtime.get("agent_policy_revision") or ""),
            "agent_policy_digest": "sha256:" + hashlib.sha256(policy_raw).hexdigest(),
        })
    receipt = {
        "schema": "oc.runner-omnigent-canary-preflight/1",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "runner_id": runner_identity(cfg),
        "ready": bool(targets) and not reasons and all(row["ready"] for row in projects),
        "reasons": reasons,
        "projects": projects,
        "attestation": attestation,
        "rollback": {"session_provider": "acp-gateway"},
    }
    return receipt


def _write_private_json(path: str, value: dict) -> None:
    target = os.path.abspath(os.path.expanduser(path))
    directory = os.path.dirname(target)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".canary-preflight-", dir=directory)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, target)
        os.chmod(target, 0o600)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def cmd_canary_preflight(args):
    parser = argparse.ArgumentParser(prog="oc run canary-preflight")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--out")
    selected = parser.parse_args(args)
    _load_env_file()
    receipt = omnigent_canary_preflight(load_config())
    if selected.out:
        _write_private_json(selected.out, receipt)
    if selected.json:
        print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    else:
        print("== Omnigent canary preflight ==")
        print("  ready: %s" % str(receipt["ready"]).lower())
        for row in receipt["projects"]:
            print("  project: %(project)s  driver=%(driver)s  ready=%(ready)s" % row)
        for reason in receipt["reasons"]:
            print("  blocked: " + reason)
        if selected.out:
            print("  receipt: " + os.path.abspath(os.path.expanduser(selected.out)))
        print("  rollback: OC_RUNNER_SESSION_PROVIDER=acp-gateway")
    return 0 if receipt["ready"] else 1


def cmd_logs(args):
    directory = os.path.expanduser((load_config().get("runlog") or {}).get("dir", "~/.oc/runlogs"))
    if not os.path.isdir(directory) or not os.listdir(directory):
        print(f"(runlog 目录 {directory} 还是空的)")
        return 0
    if "--push" in args:
        print("⚠ --push 尚未实现")
        return 1
    for entry in sorted(os.listdir(directory))[-5:]:
        print(entry)
    return 0


VERBS = {"start": cmd_start, "once": cmd_once, "install": cmd_install,
         "configure": cmd_configure, "enable": cmd_enable, "disable": cmd_disable,
         "status": cmd_status, "canary-preflight": cmd_canary_preflight,
         "logs": cmd_logs}


def main(argv):
    if not argv or argv[0] not in VERBS:
        print("用法:oc run <start|once|install|configure|enable|disable|status|canary-preflight|logs> [...]", file=sys.stderr)
        return 2
    return VERBS[argv[0]](argv[1:]) or 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
