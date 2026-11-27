"""Operate OC on a person's own Linux server (the private-cloud placement).

The server runs exactly the runtime the desktop application bundles.  This
module is the root-side half: it owns the system pieces a desktop does not
have — a dedicated service user, a systemd unit, the versioned runtime
directory and the ``contextoctopus`` command — and delegates everything about
the Instance itself to :mod:`deployment.native` running as the service user.

    /opt/contextoctopus/runtime/<release id>/   verified runtime bundles
    /opt/contextoctopus/current                 -> the running one
    /var/lib/contextoctopus/instance/           the Instance (service user, 0700)
    /etc/systemd/system/contextoctopus.service
    /etc/systemd/system/contextoctopus-update.{service,timer,path}
    /usr/local/bin/contextoctopus

Nothing here talks to the OC provider except through the Instance's own
account claim; HTTPS certificates are obtained by the bundled edge directly
from the certificate authority.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import ipaddress
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

SERVICE = "contextoctopus"
SERVICE_USER = "contextoctopus"
INSTALL_ROOT = Path("/opt/contextoctopus")
DATA_ROOT = Path("/var/lib/contextoctopus")
UNIT_PATH = Path("/etc/systemd/system/contextoctopus.service")
COMMAND_PATH = Path("/usr/local/bin/contextoctopus")
UPDATE_UNIT_PATH = Path("/etc/systemd/system/contextoctopus-update.service")
UPDATE_TIMER_PATH = Path("/etc/systemd/system/contextoctopus-update.timer")
UPDATE_PATH_UNIT_PATH = Path("/etc/systemd/system/contextoctopus-update.path")
UPDATE_SCHEMA = "contextoctopus.server-update/1"
MANIFEST_SCHEMA = "contextoctopus.native-bundle/1"
RELEASE_ID = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?-[0-9a-f]{12}")
#: Plain-text "what is my address" services, asked only when the machine's own
#: interface address is private (NAT-ed cloud servers) and no host was given.
ADDRESS_ECHO_URLS = ("https://api.ipify.org", "https://ipv4.icanhazip.com")


class ServerError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class System:
    """Every effect on the host, replaceable in tests."""

    install_root: Path = INSTALL_ROOT
    data_root: Path = DATA_ROOT
    unit_path: Path = UNIT_PATH
    command_path: Path = COMMAND_PATH
    update_unit_path: Path = UPDATE_UNIT_PATH
    update_timer_path: Path = UPDATE_TIMER_PATH
    update_path_unit_path: Path = UPDATE_PATH_UNIT_PATH
    service_user: str = SERVICE_USER
    out: Callable[[str], None] = field(default=lambda text: print(text, flush=True))

    # ---- generic effects
    def is_root(self) -> bool:
        return os.geteuid() == 0

    def run(self, argv: list[str], *, timeout: float | None = 120.0, check: bool = True,
            input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        completed = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,  # noqa: S603
                                   check=False, input=input_text)
        if check and completed.returncode != 0:
            raise ServerError("command_failed", f"{argv[0]} 执行失败：{completed.stderr.strip()[-300:]}")
        return completed

    def which(self, name: str) -> str | None:
        return shutil.which(name)

    def write(self, path: Path, text: str, mode: int) -> None:
        temporary = path.with_name(f".{path.name}.{os.getpid()}")
        temporary.write_text(text, encoding="utf-8")
        os.chmod(temporary, mode)
        os.replace(temporary, path)

    def prompt(self, question: str) -> str | None:
        """Ask on the controlling terminal (stdin may be the piped installer)."""
        try:
            with open("/dev/tty", "r+", encoding="utf-8") as terminal:
                terminal.write(question)
                terminal.flush()
                return terminal.readline().strip()
        except OSError:
            return None

    def fetch_text(self, url: str, timeout: float = 5.0) -> str:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=timeout) as response:
            return response.read(256).decode("ascii", "replace").strip()

    def interface_address(self) -> str | None:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("192.0.2.1", 9))  # no packet is sent for UDP connect
            return str(probe.getsockname()[0])
        except OSError:
            return None
        finally:
            probe.close()

    # ---- derived paths
    @property
    def instance(self) -> Path:
        return self.data_root / "instance"

    @property
    def current(self) -> Path:
        return self.install_root / "current"

    @property
    def runtimes(self) -> Path:
        return self.install_root / "runtime"

    @property
    def update_state(self) -> Path:
        return self.data_root / "update"

    @property
    def update_request(self) -> Path:
        return self.update_requests / "check"

    @property
    def update_requests(self) -> Path:
        return self.update_state / "requests"

    @property
    def update_status(self) -> Path:
        return self.update_state / "status.json"


# --------------------------------------------------------------------------
# Runtime bundles


def read_manifest(runtime: Path) -> dict[str, Any]:
    try:
        document = json.loads((runtime / "runtime.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ServerError("runtime_invalid", "运行组件不完整，请重新下载安装。") from error
    if not isinstance(document, dict) or document.get("schema") != MANIFEST_SCHEMA \
            or not isinstance(document.get("release_id"), str) \
            or not RELEASE_ID.fullmatch(document["release_id"]):
        raise ServerError("runtime_invalid", "运行组件不完整，请重新下载安装。")
    for part in ("python/bin/python3", "product/product-files-native.json", "envs/core",
                 "edge/caddy"):
        if not (runtime / part).exists():
            raise ServerError("runtime_invalid", f"运行组件缺少 {part}，请重新下载安装。")
    for part in ("python/bin/python3", "edge/caddy"):
        if not (runtime / part).stat().st_mode & 0o111:
            raise ServerError("runtime_invalid", f"运行组件 {part} 无法执行，请重新下载安装。")
    return document


def _managed_runtime(system: System, runtime: Path) -> Path:
    """Copy a local bundle into the immutable system runtime directory.

    Official downloads are already extracted there.  The explicit
    ``--runtime`` path is also useful for an offline install or a release
    acceptance test, and may point into a user's home or a temporary mount.
    The service deliberately cannot read those locations (``ProtectHome``),
    so every activated version must first become a root-owned, traversable
    directory below ``/opt/contextoctopus/runtime``.
    """
    runtime = runtime.resolve()
    manifest = read_manifest(runtime)
    target = system.runtimes / manifest["release_id"]
    if runtime == target.resolve(strict=False):
        return runtime
    if target.is_symlink():
        raise ServerError("runtime_invalid", "已有的运行组件路径不是受管目录。")
    if target.exists():
        read_manifest(target)
        return target

    # Refuse links that would make the managed copy depend on bytes outside
    # the selected bundle.  Relative links within CPython (for example
    # python3 -> python3.12) remain links in the staged version.
    for path in runtime.rglob("*"):
        info = path.lstat()
        if path.is_symlink():
            resolved = path.resolve()
            if resolved != runtime and runtime not in resolved.parents:
                raise ServerError("runtime_invalid", "运行组件包含指向目录外的链接。")
        elif not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise ServerError("runtime_invalid", "运行组件包含不支持的文件类型。")

    system.runtimes.mkdir(parents=True, exist_ok=True)
    partial = system.runtimes / f".{manifest['release_id']}.{os.getpid()}.partial"
    try:
        shutil.rmtree(partial, ignore_errors=True)
        shutil.copytree(runtime, partial, symlinks=True)
        for path in (partial, *partial.rglob("*")):
            if path.is_symlink():
                continue
            mode = path.stat().st_mode
            if path.is_dir():
                os.chmod(path, 0o755)
            elif path.is_file():
                os.chmod(path, 0o755 if mode & 0o111 else 0o644)
        read_manifest(partial)
        os.rename(partial, target)
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    return target


def _python_environment(runtime: Path) -> dict[str, str]:
    return {
        "OC_NATIVE_RUNTIME": str(runtime),
        "PYTHONPATH": f"{runtime}/product:{runtime}/envs/core",
        "PYTHONNOUSERSITE": "1",
        # ``python -m`` otherwise prepends the caller's current directory to
        # sys.path ahead of this signed runtime.  A checkout (or any other
        # directory containing a package named ``deployment``) must never be
        # able to replace installed product code.
        "PYTHONSAFEPATH": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
    }


def instance_command(system: System, arguments: list[str], *, runtime: Path | None = None,
                     timeout: float | None = 1200.0, input_text: str | None = None) -> dict[str, Any]:
    """Run one ``python -m deployment.native`` command as the service user."""
    runtime = runtime or system.current
    environment = [f"{name}={value}" for name, value in _python_environment(runtime).items()]
    argv = ["runuser", "-u", system.service_user, "--", "env", "-i",
            "PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"HOME={system.data_root}", *environment,
            str(runtime / "python" / "bin" / "python3"), "-s", "-m", "deployment.native",
            *arguments, "--root", str(system.instance)]
    if input_text is None:
        completed = system.run(argv, timeout=timeout, check=False)
    else:
        completed = system.run(argv, timeout=timeout, check=False, input_text=input_text)
    lines = completed.stdout.strip().splitlines()
    try:
        document = json.loads(lines[-1]) if lines else {}
    except ValueError:
        document = {}
    if not isinstance(document, dict) or document.get("ok") is not True:
        raise ServerError(str(document.get("code") or "instance_command_failed"),
                          str(document.get("message") or "OC 内部命令没有完成，请运行 contextoctopus doctor。"))
    return document


# --------------------------------------------------------------------------
# Address


def detect_public_address(system: System) -> str | None:
    """Best-effort public IPv4 of this server; ``None`` when it is not evident."""
    candidates = [system.interface_address()]
    for url in ADDRESS_ECHO_URLS:
        if candidates[0] and _is_public(candidates[0]):
            break
        try:
            candidates.append(system.fetch_text(url))
        except (OSError, ValueError):
            continue
    return next((value for value in candidates if value and _is_public(value)), None)


def _is_public(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return address.version == 4 and address.is_global


def _is_concrete_ipv4(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return (address.version == 4 and not address.is_unspecified and not address.is_loopback
            and not address.is_link_local and not address.is_multicast)


def choose_address(system: System, requested: str | None) -> str:
    """The person's choice: this server's public IP, or their own domain."""
    if requested:
        return requested
    detected = detect_public_address(system)
    question = (
        f"\n访问地址：检测到这台服务器的公网 IP 是 {detected}。\n"
        "  直接回车 = 使用这个 IP；或输入你自己的域名（需已解析到这台服务器）：" if detected else
        "\n访问地址：没有检测到公网 IP。请输入这台服务器的公网 IP 或你的域名："
    )
    answer = system.prompt(question)
    if answer is None:
        if detected:
            return detected
        raise ServerError("address_required", "无法确定访问地址，请用 --host 指定公网 IP 或域名。")
    return answer or detected or choose_address(system, None)


# --------------------------------------------------------------------------
# System integration


def render_unit(system: System) -> str:
    runtime = system.current
    environment = "\n".join(f"Environment={name}={value}"
                            for name, value in _python_environment(runtime).items())
    return f"""[Unit]
Description=OC private center
Documentation=https://oc.enjoyapier.cloud/handbook/
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User={system.service_user}
Group={system.service_user}
WorkingDirectory=/
Environment=HOME={system.data_root}
Environment=OC_SERVER_UPDATE_ROOT={system.update_state}
{environment}
ExecStart={runtime}/python/bin/python3 -s -m deployment.native run --root {system.instance}
Restart=on-failure
RestartSec=5
TimeoutStopSec=150
KillMode=control-group
# The bundled edge binds 443 without running anything as root.
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true
ReadWritePaths={system.data_root}

[Install]
WantedBy=multi-user.target
"""


def render_update_unit(system: System) -> str:
    """The only root privilege retained after the initial installation.

    The unit accepts no URL, path or shell input from the product.  It can
    only ask the root-owned runtime to fetch the fixed official catalog,
    verify its pinned signature and run the health-checked switch.
    """
    return f"""[Unit]
Description=Update OC from its signed official release
Documentation=https://oc.enjoyapier.cloud/handbook/
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart={system.command_path} update --automatic
# A signed runtime is roughly 50–60 MB. Domestic or metered links can be much
# slower than 25 KB/s; keep one resumable transfer alive long enough to finish
# instead of making systemd interrupt it every 45 minutes.
TimeoutStartSec=3h
Nice=10
IOSchedulingClass=best-effort
IOSchedulingPriority=7
UMask=0022
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictRealtime=true
LockPersonality=true
"""


def render_update_timer() -> str:
    return f"""[Unit]
Description=Periodically check for signed OC updates

[Timer]
OnBootSec=15min
OnUnitActiveSec=6h
RandomizedDelaySec=30min
Persistent=true
Unit={SERVICE}-update.service

[Install]
WantedBy=timers.target
"""


def render_update_path(system: System) -> str:
    return f"""[Unit]
Description=Apply an OC update requested by its owner

[Path]
PathExists={system.update_request}
Unit={SERVICE}-update.service

[Install]
WantedBy=multi-user.target
"""


def render_command(system: System) -> str:
    runtime = system.current
    exports = " ".join(f"{name}={value}" for name, value in _python_environment(runtime).items())
    return f"""#!/bin/sh
# OC server command; generated by the OC installer.
if [ "$(id -u)" -ne 0 ]; then exec sudo "$0" "$@"; fi
cd /
exec env {exports} {runtime}/python/bin/python3 -s -m deployment.native.server "$@"
"""


def _require_root(system: System) -> None:
    if not system.is_root():
        raise ServerError("root_required", "请用 sudo 运行这个命令。")
    if system.which("systemctl") is None:
        raise ServerError("systemd_required", "这台服务器没有 systemd，暂不支持。")


def _ensure_user(system: System) -> None:
    if system.run(["id", "-u", system.service_user], check=False).returncode != 0:
        system.run(["useradd", "--system", "--home-dir", str(system.data_root), "--shell",
                    "/usr/sbin/nologin", "--user-group", system.service_user])
    system.data_root.mkdir(parents=True, exist_ok=True)
    system.run(["chown", "-R", f"{system.service_user}:{system.service_user}", str(system.data_root)])
    os.chmod(system.data_root, 0o700)
    _ensure_update_directories(system)


def _ensure_update_directories(system: System) -> None:
    """Build a root-owned status boundary with one service-owned inbox.

    The network-facing App may create a marker inside ``requests`` but cannot
    replace that directory or the root-written status receipt with a symlink.
    """
    for path in (system.update_state, system.update_requests):
        try:
            info = path.lstat()
        except FileNotFoundError:
            info = None
        if info is not None and (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)):
            raise ServerError("update_state_invalid", "更新状态目录不安全，请重新运行官方安装程序。")
        path.mkdir(parents=True, exist_ok=True)
    system.run(["chown", "-R", "root:root", str(system.update_state)])
    system.run(["chown", system.service_user, str(system.update_requests)])
    os.chmod(system.update_state, 0o755)
    os.chmod(system.update_requests, 0o700)


def _write_integration(system: System) -> None:
    """Write root integration from the code loaded by this interpreter."""
    system.write(system.unit_path, render_unit(system), 0o644)
    system.write(system.command_path, render_command(system), 0o755)
    system.write(system.update_unit_path, render_update_unit(system), 0o644)
    system.write(system.update_timer_path, render_update_timer(), 0o644)
    system.write(system.update_path_unit_path, render_update_path(system), 0o644)
    system.run(["systemctl", "daemon-reload"])


def _reconcile_integration(system: System, runtime: Path) -> dict[str, Any]:
    """Let the active signed runtime own its system integration templates.

    An updater process has already imported the *previous* release before it
    switches ``current``. Rendering only in that process therefore leaves new
    unit, launcher and hardening changes unapplied. This internal command runs
    under the selected runtime after the atomic switch, so the target release
    is the final template authority.
    """
    _require_root(system)
    runtime = runtime.resolve()
    current = system.current.resolve()
    if runtime != current:
        raise ServerError("runtime_invalid", "只能刷新当前已激活运行组件的系统集成。")
    executable = Path(sys.executable).resolve()
    if executable != runtime and runtime not in executable.parents:
        raise ServerError("runtime_invalid", "系统集成必须由当前运行组件自身刷新。")
    release_id = read_manifest(runtime)["release_id"]
    _write_integration(system)
    return {"reconciled": True, "release_id": release_id}


def _activate_runtime(system: System, runtime: Path) -> str:
    runtime = _managed_runtime(system, runtime)
    manifest = read_manifest(runtime)
    link = system.current
    temporary = link.with_name(f".current.{os.getpid()}")
    if temporary.is_symlink() or temporary.exists():
        temporary.unlink()
    os.symlink(runtime, temporary)
    os.replace(temporary, link)
    # Keep a complete fallback for transitions from releases that predate the
    # target-owned reconciler, then have the target runtime overwrite it with
    # its own signed templates. Future integration changes consequently take
    # effect on update, not only on a later installer rerun.
    _write_integration(system)
    if manifest.get("server_integration") == "target-reconcile-v1":
        environment = [f"{name}={value}" for name, value in _python_environment(runtime).items()]
        system.run([
            "env", *environment, str(runtime / "python/bin/python3"), "-s", "-m",
            "deployment.native.server", "reconcile-integration", "--runtime", str(runtime),
        ])
    return manifest["release_id"]


def _wait_ready(system: System, timeout: float = 900.0,
                sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        current = instance_command(system, ["status"], timeout=60)
        if current.get("ready"):
            return current
        if current.get("phase") == "failed" or time.monotonic() >= deadline:
            raise ServerError("start_failed", str(current.get("error") or
                              "OC 没有在预期时间内就绪，请运行 contextoctopus logs 查看原因。"))
        sleep(3.0)


# --------------------------------------------------------------------------
# Commands


def _backup_key_input(system: System, key_file: Path, *, destination: Path | None = None) -> str:
    from deployment.native import backup_crypto

    _require_root(system)
    try:
        material = backup_crypto.read_key(system.data_root, key_file, destination=destination)
    except backup_crypto.BackupCryptoError as error:
        raise ServerError(error.code, error.message) from error
    # The service never receives an operator's key file, argv secret or environment secret.
    return base64.b64encode(material).decode("ascii") + "\n"


def _backup_instance_command(system: System, arguments: list[str], key_input: str | None) -> dict[str, Any]:
    if key_input is None:
        return instance_command(system, arguments)
    return instance_command(system, [*arguments, "--backup-key-stdin"], timeout=None, input_text=key_input)


def install(
    system: System,
    runtime: Path,
    host: str | None,
) -> dict[str, Any]:
    _require_root(system)
    runtime = runtime.resolve()
    read_manifest(runtime)
    _ensure_user(system)
    existing = (system.instance / "config" / "native.json").exists()
    release_id = _activate_runtime(system, runtime)
    if not existing:
        address = choose_address(system, host)
        create = ["create", "--public-host", address]
        bind_address = system.interface_address()
        if bind_address and _is_concrete_ipv4(bind_address):
            create.extend(["--edge-bind-address", bind_address])
        instance_command(system, create)
    if existing:
        # Re-running the official installer is how an older installation gains
        # new system integration (for example the updater units).  Enabling an
        # already-active unit does not reload its new environment, so perform
        # one explicit restart after every byte and unit is in place.
        system.run(["systemctl", "enable", f"{SERVICE}.service"])
        system.run(["systemctl", "restart", f"{SERVICE}.service"], timeout=300)
    else:
        system.run(["systemctl", "enable", "--now", f"{SERVICE}.service"])
    system.run(["systemctl", "enable", "--now", f"{SERVICE}-update.timer",
                f"{SERVICE}-update.path"])
    system.out("正在启动 OC（首次启动需要几分钟，并会自动申请 HTTPS 证书）…")
    current = _wait_ready(system)
    system.out(f"\nOC 已就绪：{current['origin']}")
    system.out("请确认云服务器的安全组/防火墙已放行 TCP 80 和 443 端口。")
    return {"release_id": release_id, **finish_setup(system, wait=True)}


def finish_setup(system: System, *, wait: bool, timeout: float = 1800.0,
                 sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Show the one account step and wait until the person has done it.

    The person claims this OC in a browser on their own computer; nothing is
    typed here, and this terminal never sees an account secret.  Once the claim
    is accepted the Owner and activation are finished automatically.  The
    command can be interrupted or time out and be run again at any point.
    """
    deadline = time.monotonic() + timeout
    announced: str | None = None
    while True:
        result = instance_command(system, ["owner-continue"], timeout=120)
        if result.get("state") == "ready_for_login":
            origin = str(result["loginUrl"]).split("/v1/", 1)[0]
            system.out(f"\n完成。这个 OC 已经属于你的账号：{origin}")
            system.out("  · 在电脑上打开 OC 应用，选择「连接我的 OC」即可使用；")
            system.out(f"  · 或直接用浏览器打开：{result['loginUrl']}")
            return {"state": "ready_for_login", "loginUrl": result["loginUrl"]}
        url = result.get("verificationUrl")
        if url != announced:
            # A claim that expired while waiting is replaced by a new link.
            system.out(("\n上一个链接已过期，请改用新的链接：\n" if announced else
                        "\n最后一步：在你日常使用的电脑上用浏览器打开下面的链接，"
                        "登录 OC 账号并认领这个 OC：\n") + f"  {url}\n")
            if result.get("securityCode"):
                system.out(f"页面上的安全码应以 {result['securityCode']} 开头。")
            system.out("认领后这里会自动继续，不需要再输入任何命令（可以随时按 Ctrl+C 离开）。")
            announced = url
        if not wait or time.monotonic() >= deadline:
            system.out("还没有等到认领。稍后运行 `contextoctopus finish-setup` 可以继续，不会重复安装。")
            return {"state": "waiting_for_owner", "verificationUrl": url}
        sleep(5.0)


def set_address(system: System, host: str | None) -> dict[str, Any]:
    _require_root(system)
    system.run(["systemctl", "stop", f"{SERVICE}.service"])
    try:
        arguments = (["set-address", "--local"] if host is None
                     else ["set-address", "--public-host", host])
        if host is not None:
            bind_address = system.interface_address()
            if bind_address and _is_concrete_ipv4(bind_address):
                arguments.extend(["--edge-bind-address", bind_address])
        result = instance_command(system, arguments)
    finally:
        system.run(["systemctl", "start", f"{SERVICE}.service"])
    _wait_ready(system)
    if result.get("changed"):
        system.out(f"访问地址已改为 {result['origin']}。\n"
                   "此前通过旧地址接入的 Agent 和设备需要用新地址重新连接。")
    return result


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_update_status(system: System, phase: str, **fields: Any) -> None:
    """Publish a bounded, non-secret receipt that the running product can read."""
    current_release = None
    try:
        current_release = read_manifest(system.current)["release_id"]
    except ServerError:
        pass
    document = {
        "schema": UPDATE_SCHEMA,
        "phase": phase,
        "current_release": current_release,
        "updated_at": _now(),
        **fields,
    }
    system.write(system.update_status,
                 json.dumps(document, ensure_ascii=False, sort_keys=True) + "\n", 0o644)


def download_update(system: System,
                    report: Callable[[str, dict[str, Any]], None] | None = None) -> Path | None:
    """Fetch the current official release; ``None`` when already up to date."""
    from deployment.native.release import ReleaseError, fetch_runtime

    running = read_manifest(system.current)
    announced = -1
    system.out("正在检查官方更新…")
    if report:
        report("checking", {})

    def progress(received: int, total: int) -> None:
        nonlocal announced
        percent = received * 100 // total
        if announced < 0 or percent == 100 or percent >= announced + 5:
            announced = percent
            system.out(f"正在下载更新：{percent}%（{received // 1048576}/{(total + 1048575) // 1048576}MB）")
            if report:
                report("downloading", {"percent": percent})

    def status(event: str, received: int, total: int, attempt: int) -> None:
        if event == "retry":
            system.out(
                f"下载连接中断，已保留 {received // 1048576}/{(total + 1048575) // 1048576}MB；"
                f"正在重试（{attempt}/5）…"
            )

    try:
        fetched = fetch_runtime(str(running.get("official_home")), system.runtimes,
                                current_release_id=running["release_id"], progress=progress,
                                status=status)
    except ReleaseError as error:
        raise ServerError("update_unavailable", str(error)) from error
    return None if fetched["current"] else Path(fetched["runtime"])


def update(system: System, runtime: Path | None = None,
           report: Callable[[str, dict[str, Any]], None] | None = None) -> dict[str, Any]:
    """Switch to a newer verified runtime; return to the previous one on failure."""
    _require_root(system)
    if runtime is None:
        runtime = download_update(system, report)
        if runtime is None:
            system.out("已经是最新版本。")
            return {"updated": False, "release_id": read_manifest(system.current)["release_id"]}
    runtime = runtime.resolve()
    target = read_manifest(runtime)["release_id"]
    previous = Path(os.readlink(system.current)) if system.current.is_symlink() else None
    if previous == runtime or (previous is not None and previous.resolve(strict=False) == runtime):
        return {"updated": False, "release_id": target}
    # Stage and validate an explicitly supplied bundle while the current OC is
    # still serving traffic.  Besides keeping downtime short, the immediate
    # message prevents a large local copy from looking like a hung command.
    system.out(f"正在准备更新 {target}…")
    if report:
        report("preparing", {"candidate_release": target})
    runtime = _managed_runtime(system, runtime)
    if previous is not None and previous.resolve(strict=False) == runtime:
        system.out("已经是最新版本。")
        return {"updated": False, "release_id": target}
    system.out("更新已准备好，正在重启 OC…")
    if report:
        report("restarting", {"candidate_release": target})
    system.run(["systemctl", "stop", f"{SERVICE}.service"])
    try:
        _activate_runtime(system, runtime)
        system.run(["systemctl", "start", f"{SERVICE}.service"])
        _wait_ready(system)
    except ServerError:
        if previous is None:
            raise
        system.out("新版本没有正常启动，正在回到原来的版本…")
        if report:
            report("rolling_back", {"candidate_release": target})
        system.run(["systemctl", "stop", f"{SERVICE}.service"])
        _activate_runtime(system, previous)
        backup = system.instance / "backups" / f"pre-update-{target}.zip"
        if backup.exists():
            # The failed version may have migrated the data; put it back.
            instance_command(system, ["restore", "--archive", str(backup), "--confirm"],
                             runtime=previous)
        system.run(["systemctl", "start", f"{SERVICE}.service"])
        _wait_ready(system)
        if report:
            report("rolled_back", {"candidate_release": target,
                                    "rollback_release": previous.name})
        raise ServerError(
            "update_rolled_back",
            "更新没有成功，已回到原来的程序版本。请核对升级前备份、恢复结果及业务数据；"
            "程序回退不代表数据已恢复。",
        )
    system.out(f"更新完成：{target}。")
    return {"updated": True, "release_id": target,
            "previous": previous.name if previous else None}


def automatic_update(system: System) -> dict[str, Any]:
    """Run the fixed-origin updater for the timer or the product request path."""
    _require_root(system)
    _ensure_update_directories(system)

    def report(phase: str, fields: dict[str, Any]) -> None:
        _write_update_status(system, phase, **fields)

    try:
        result = update(system, report=report)
    except ServerError as error:
        # A successful rollback is already a durable, more useful phase.
        if error.code != "update_rolled_back":
            _write_update_status(system, "failed", error=error.message)
        raise
    else:
        _write_update_status(system, "ready", updated=result["updated"],
                             current_release=result["release_id"])
        return result
    finally:
        try:
            system.update_request.unlink()
        except FileNotFoundError:
            pass


def uninstall(system: System, *, delete_data: bool) -> dict[str, Any]:
    _require_root(system)
    system.run(["systemctl", "disable", "--now", f"{SERVICE}-update.timer",
                f"{SERVICE}-update.path", f"{SERVICE}.service"], check=False)
    for path in (system.unit_path, system.command_path, system.update_unit_path,
                 system.update_timer_path, system.update_path_unit_path):
        if path.exists():
            path.unlink()
    system.run(["systemctl", "daemon-reload"], check=False)
    shutil.rmtree(system.install_root, ignore_errors=True)
    if delete_data:
        shutil.rmtree(system.data_root, ignore_errors=True)
        system.run(["userdel", system.service_user], check=False)
    return {"removed": True, "data_deleted": delete_data,
            "data_root": None if delete_data else str(system.data_root)}


def main(argv: list[str] | None = None, *, system: System | None = None) -> int:
    parser = argparse.ArgumentParser(prog="contextoctopus", description="管理这台服务器上的 OC。")
    commands = parser.add_subparsers(dest="command", required=True)
    installer = commands.add_parser("install", help="安装并启动（由安装脚本调用）")
    installer.add_argument("--runtime", type=Path, required=True)
    installer.add_argument("--host", help="公网 IP 或域名；省略则自动检测并询问")
    commands.add_parser("status", help="查看状态")
    commands.add_parser("start")
    commands.add_parser("stop")
    commands.add_parser("restart")
    commands.add_parser("doctor", help="检查运行条件")
    commands.add_parser("finish-setup", help="完成账户确认")
    address = commands.add_parser("address", help="查看或修改访问地址")
    address.add_argument("host", nargs="?", help="新的公网 IP 或域名；省略则显示当前地址")
    keygen = commands.add_parser(
        "backup-keygen", help="生成独立32字节私密密钥文件，不输出密钥内容",
        description="只创建新的私密32字节密钥文件，不输出内容。须在服务器数据根之外；请独立异机保管，丢钥无法恢复。")
    keygen.add_argument("--key-file", type=Path, required=True,
                        help="实例目录外、已存在私密目录中的新文件；不覆盖现有密钥")
    backup = commands.add_parser(
        "backup", help="备份（默认明文 ZIP；可显式加密）",
        description="不指定 --key-file 仍是明文 ZIP；指定后使用独立32字节密钥加密。"
                    "自动更新 pre-update 回退备份仍为受文件权限保护的本地明文，不会自动加密现有备份。")
    backup.add_argument("--archive", type=Path)
    backup.add_argument("--key-file", type=Path,
                        help="用户独立持有的32字节私密文件；指定后生成 AES-256-GCM .ocbackup")
    verify = commands.add_parser("backup-verify", help="只校验备份和认证，不更改实例或停止服务")
    verify.add_argument("--archive", type=Path, required=True)
    verify.add_argument("--key-file", type=Path, help="加密备份须指定同一密钥；明文 ZIP 不指定")
    restore = commands.add_parser(
        "restore", help="从明文 ZIP 或可选加密备份恢复",
        description="先完整校验备份，再停止服务并恢复。加密备份须使用原密钥；明文 ZIP 不指定密钥。"
                    "丢失密钥无法恢复；恢复仍须 --confirm 并在完成后回读数据。")
    restore.add_argument("--archive", type=Path, required=True)
    restore.add_argument("--confirm", action="store_true")
    restore.add_argument("--key-file", type=Path,
                         help="加密备份使用原来的独立密钥文件；默认不影响本地明文 pre-update 回退")
    updater = commands.add_parser("update", help="更新到官方发布的最新版本")
    updater.add_argument("--runtime", type=Path, help="改用本地已解压的运行组件目录")
    updater.add_argument("--automatic", action="store_true", help=argparse.SUPPRESS)
    reconciler = commands.add_parser("reconcile-integration", help=argparse.SUPPRESS)
    reconciler.add_argument("--runtime", type=Path, required=True, help=argparse.SUPPRESS)
    remover = commands.add_parser("uninstall", help="卸载（默认保留数据）")
    remover.add_argument("--delete-data", action="store_true")
    remover.add_argument("--confirm", action="store_true")
    logs = commands.add_parser("logs", help="查看最近的日志")
    logs.add_argument("service", nargs="?", default="supervisor")
    args = parser.parse_args(argv)
    system = system or System()
    try:
        if args.command == "install":
            result = install(system, args.runtime, args.host)
        elif args.command == "status":
            result = instance_command(system, ["status"], timeout=60)
        elif args.command in {"start", "stop", "restart"}:
            _require_root(system)
            system.run(["systemctl", args.command, f"{SERVICE}.service"], timeout=300)
            result = _wait_ready(system) if args.command != "stop" else {"stopped": True}
        elif args.command == "doctor":
            result = instance_command(system, ["doctor"], timeout=60)
        elif args.command == "finish-setup":
            result = finish_setup(system, wait=True)
        elif args.command == "address":
            result = (instance_command(system, ["status"], timeout=60) if args.host is None
                      else set_address(system, args.host))
            if args.host is None:
                result = {key: result.get(key) for key in ("origin", "public_host", "placement")}
        elif args.command == "backup-keygen":
            from deployment.native import backup_crypto

            _require_root(system)
            try:
                result = backup_crypto.generate_key(system.data_root, args.key_file)
            except backup_crypto.BackupCryptoError as error:
                raise ServerError(error.code, error.message) from error
        elif args.command in {"backup", "backup-verify"}:
            extra = ["--archive", str(args.archive)] if args.archive else []
            key_input = (_backup_key_input(system, args.key_file,
                         destination=args.archive if args.command == "backup" else None)
                         if args.key_file else None)
            result = _backup_instance_command(system, [args.command, *extra], key_input)
        elif args.command == "restore":
            if not args.confirm:
                raise ServerError("confirmation_required", "恢复会替换当前数据，请加上 --confirm。")
            _require_root(system)
            key_input = _backup_key_input(system, args.key_file) if args.key_file else None
            _backup_instance_command(system, ["backup-verify", "--archive", str(args.archive)], key_input)
            system.run(["systemctl", "stop", f"{SERVICE}.service"])
            try:
                result = _backup_instance_command(
                    system, ["restore", "--archive", str(args.archive), "--confirm"], key_input)
            finally:
                system.run(["systemctl", "start", f"{SERVICE}.service"])
        elif args.command == "update":
            if args.automatic and args.runtime is not None:
                raise ServerError("invalid_request", "自动更新不接受本地运行组件。")
            result = automatic_update(system) if args.automatic else update(system, args.runtime)
        elif args.command == "reconcile-integration":
            result = _reconcile_integration(system, args.runtime)
        elif args.command == "uninstall":
            if not args.confirm:
                raise ServerError("confirmation_required", "卸载请加上 --confirm；数据默认保留。")
            result = uninstall(system, delete_data=args.delete_data)
        else:
            log = system.instance / "state" / "logs" / f"{args.service}.log"
            completed = system.run(["tail", "-n", "200", str(log)], check=False)
            system.out(completed.stdout)
            return 0
    except ServerError as error:
        print(json.dumps({"ok": False, "code": error.code, "message": error.message},
                         ensure_ascii=False))
        return 2
    except KeyboardInterrupt:
        if args.command not in {"install", "finish-setup"}:
            raise
        # Leaving the terminal is a normal way out of the wait; nothing is lost.
        system.out("\n已停止等待。OC 仍在运行；稍后运行 `contextoctopus finish-setup` 可以继续。")
        return 130
    print(json.dumps({"ok": True, **result}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
