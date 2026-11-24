"""Run hosting in the background as the person's own service (no root), on a computer without the OC application."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from .config import Paths

UNIT = "oc-hosting.service"
LAUNCH_LABEL = "ai.contextoctopus.oc-hosting"


def _home() -> Path:
    return Path(os.environ.get("HOME") or Path.home())


def _installed_python() -> Path:
    root = os.environ.get("OC_HOSTING_INSTALL_DIR") or str(_home() / ".local" / "share" / "oc-hosting")
    return Path(root) / "current" / "bin" / "python"


def command() -> list[str]:
    """How the service starts hosting.

    An installed component starts through the stable ``current`` link, so an
    upgrade (which replaces the versioned environment) needs no new unit.
    """

    installed = _installed_python()
    python = str(installed) if installed.exists() else sys.executable
    return [python, "-m", "oc_hosting", "run"]


def _source_path() -> str:
    """Only a source checkout needs PYTHONPATH; an installed component has none."""

    return "" if _installed_python().exists() else str(Path(__file__).resolve().parent.parent)


def systemd_unit(paths: Paths) -> str:
    environment = ""
    if os.environ.get("OC_HOSTING_HOME"):
        environment = f"Environment=OC_HOSTING_HOME={os.environ['OC_HOSTING_HOME']}\n"
    path = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
    source = _source_path()
    return (
        "[Unit]\n"
        "Description=OC hosting — hosted OC Tasks on this computer\n"
        "After=network-online.target\n\n"
        "[Service]\n"
        f"ExecStart={shlex.join(command())}\n"
        + (f"Environment=PYTHONPATH={source}\n" if source else "") +
        f"Environment=PATH={path}\n"
        f"{environment}"
        "Restart=on-failure\n"
        "RestartSec=10\n"
        "KillSignal=SIGTERM\n"
        "TimeoutStopSec=60\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def launchd_plist(paths: Paths) -> str:
    args = "".join(f"<string>{part}</string>" for part in command())
    source = _source_path()
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0"><dict>'
        f"<key>Label</key><string>{LAUNCH_LABEL}</string>"
        f"<key>ProgramArguments</key><array>{args}</array>"
        "<key>EnvironmentVariables</key><dict>"
        + (f"<key>PYTHONPATH</key><string>{source}</string>" if source else "") +
        f"<key>PATH</key><string>{os.environ.get('PATH', '/usr/bin:/bin')}</string>"
        "</dict>"
        "<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>"
        f"<key>StandardErrorPath</key><string>{paths.log_file}</string>"
        "</dict></plist>\n"
    )


def _run(args: list[str]) -> tuple[bool, str]:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    return result.returncode == 0, (result.stderr or result.stdout).strip()


def install(paths: Paths) -> str:
    paths.state_dir.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        target = _home() / "Library" / "LaunchAgents" / f"{LAUNCH_LABEL}.plist"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(launchd_plist(paths), encoding="utf-8")
        _run(["launchctl", "unload", str(target)])
        ok, detail = _run(["launchctl", "load", "-w", str(target)])
        if not ok:
            raise RuntimeError(f"launchctl 失败：{detail}")
        return f"已安装为 launchd 服务：{target}"
    if shutil.which("systemctl") is None:
        raise RuntimeError("这台机器没有 systemd；请用 `oc-hosting run` 在前台运行，或交给你自己的进程管理器")
    target = Path(os.environ.get("XDG_CONFIG_HOME") or _home() / ".config") / "systemd" / "user" / UNIT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(systemd_unit(paths), encoding="utf-8")
    # ``enable --now`` does not restart an already running unit. Always issue
    # an explicit restart so an atomic ``current`` runtime upgrade takes effect
    # immediately instead of leaving the old process alive until a reboot.
    for step in (["systemctl", "--user", "daemon-reload"],
                 ["systemctl", "--user", "enable", UNIT],
                 ["systemctl", "--user", "restart", UNIT]):
        ok, detail = _run(step)
        if not ok:
            raise RuntimeError(f"{' '.join(step)} 失败：{detail}")
    note = ""
    if shutil.which("loginctl"):
        ok, detail = _run(["loginctl", "show-user", os.environ.get("USER", ""), "-p", "Linger"])
        if ok and detail.strip().endswith("=no"):
            note = ("\n提示：要让托管在你退出登录后继续运行，请执行一次 "
                    "`loginctl enable-linger $USER`（可能需要管理员）。")
    return f"已安装为用户级 systemd 服务：{target}{note}"


def uninstall() -> str:
    if sys.platform == "darwin":
        target = _home() / "Library" / "LaunchAgents" / f"{LAUNCH_LABEL}.plist"
        _run(["launchctl", "unload", str(target)])
        target.unlink(missing_ok=True)
        return "已移除 launchd 服务"
    _run(["systemctl", "--user", "disable", "--now", UNIT])
    target = Path(os.environ.get("XDG_CONFIG_HOME") or _home() / ".config") / "systemd" / "user" / UNIT
    target.unlink(missing_ok=True)
    _run(["systemctl", "--user", "daemon-reload"])
    return "已移除 systemd 服务"


def status() -> str:
    if sys.platform == "darwin":
        ok, detail = _run(["launchctl", "list", LAUNCH_LABEL])
        return "运行中" if ok else "未安装或未运行"
    if shutil.which("systemctl") is None:
        return "没有 systemd"
    ok, detail = _run(["systemctl", "--user", "is-active", UNIT])
    return detail or ("运行中" if ok else "未运行")


__all__ = ["command", "install", "launchd_plist", "status", "systemd_unit", "uninstall"]
