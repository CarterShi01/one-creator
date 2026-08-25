#!/usr/bin/env python3
"""Configuration and command surface for the Prefect-backed OC Runner."""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys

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
    "version": 3,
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


def load_config(path=CONFIG_PATH):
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
    return cfg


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
    base = os.environ.get("OC_APP_BASE_URL")
    if not base:
        sys.exit("✗ 没有 OC_APP_BASE_URL——先 `oc join`，或重新执行 `oc runner install`")
    return OcAppClient(base, os.environ.get("OC_TOKEN") or None)


def _next_work_args(cfg, project, limit=1):
    args = {
        "project": project, "automated": True,
        "limit": max(1, min(32, int(limit or 1))),
        "runner_id": runner_identity(cfg),
    }
    executor = DRIVER_EXECUTOR.get(cfg.get("driver"))
    if executor:
        args["executor"] = executor
    hand_ref = str(cfg.get("hand_ref") or os.environ.get("OC_HAND_REF") or "").strip()
    if hand_ref:
        args["hand_ref"] = hand_ref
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
    for command in (("systemctl", "--user", "daemon-reload"),
                    ("systemctl", "--user", "enable", "--now", "oc-run.service")):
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


def _persist_env():
    os.makedirs(OC_DIR, exist_ok=True)
    keys = (
        "OC_APP_BASE_URL", "OC_TOKEN", "OC_HAND", "OC_RUNNER_ID", "OC_HAND_REF",
        "OC_HERMES_GATEWAY_URL", "OC_RUNNER_GATEWAY_KEY", "OC_HERMES_GATEWAY_KEY",
        "PREFECT_API_URL", "PREFECT_HOME", "PREFECT_RESULTS_LOCAL_STORAGE_PATH",
    )
    lines = [f"{key}={os.environ[key]}" for key in keys if os.environ.get(key)]
    if not lines:
        print("⚠ 当前 env 没有 Runner 连接配置；请在刚 `oc join` 的 shell 中安装")
        return
    with open(ENV_PATH, "w", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
    os.chmod(ENV_PATH, 0o600)
    print(f"· 已存 {ENV_PATH}(0600)")


def _write_default_config_if_missing():
    if os.path.isfile(CONFIG_PATH):
        return
    os.makedirs(OC_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as stream:
        yaml.safe_dump(DEFAULT_CONFIG, stream, allow_unicode=True, sort_keys=False)
    print(f"· 已写默认配置 {CONFIG_PATH}(enabled: false)")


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
    for slug, spec in sorted((cfg.get("projects") or {}).items()):
        workdir = spec.get("workdir") if isinstance(spec, dict) else spec
        print(f"  project: {slug} → {workdir or '⚠ 未配 workdir(fail-closed)'}")
    if not cfg.get("projects"):
        print("  projects: (未配置——不会领取任何卡)")
    print(f"  poll_interval: {(cfg.get('poll') or {}).get('idle_seconds', 30)}s")
    print(f"  engine: {cfg.get('engine')}  driver: {cfg.get('driver')}")
    selected = DRIVER_REGISTRY.get(cfg.get("driver"))
    if selected and selected.descriptor.runnable:
        health = selected.health(cfg)
        print(f"  driver_health: {'ready' if health.ready else 'blocked'}"
              + (f" ({health.reason})" if health.reason else ""))
    elif cfg.get("driver") in FUTURE_DRIVERS:
        print("  driver_status: future-slot")
    elif cfg.get("driver") not in SUPPORTED_DRIVERS:
        print("  driver_status: unsupported")
    from .presence import readiness
    ready = readiness(cfg)
    print(f"  claim_readiness: {'ready' if ready.ready else 'blocked'}"
          + (f" ({ready.reason})" if ready.reason else ""))
    return 0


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
         "status": cmd_status, "logs": cmd_logs}


def main(argv):
    if not argv or argv[0] not in VERBS:
        print("用法:oc run <start|once|install|status|logs> [...]", file=sys.stderr)
        return 2
    return VERBS[argv[0]](argv[1:]) or 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
