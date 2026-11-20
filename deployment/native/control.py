"""Product lifecycle of one native Instance: create, start, stop, status, Owner.

Every operation returns plain JSON-compatible data and raises
:class:`NativeError` with a stable ``code`` and a message written for a
person, never a stack trace.  The desktop facade and the CLI are thin callers.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from deployment.native import services as service_module
from deployment.native import state as native_state
from deployment.native.bundle import RuntimeBundle, resolve_bundle
from deployment.native.supervisor import (
    STOP_FILE, Supervisor, is_running, read_state,
)

STATUS_SCHEMA = "contextoctopus.instance-status/1"
SQL_ACTIVATION_FILE = "sql-activation.json"
ADDRESS_REQUEST_FILE = "address-request.json"
ADDRESS_RESULT_FILE = "address-result.json"
MIN_FREE_BYTES = 1024 ** 3


class NativeError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _state_dir(root: Path) -> Path:
    return root / "state" / "native"


def _log_dir(root: Path) -> Path:
    return root / "state" / "logs"


# --------------------------------------------------------------------------
# One-shot core commands (schema lifecycle, Owner bootstrap)


def _core_command(root: Path, bundle: RuntimeBundle, arguments: list[str], *,
                  timeout: float = 300.0, check: bool = True) -> dict[str, Any]:
    environment = service_module.maintenance_environment(root, bundle)
    cwd = bundle.core_paths[0] if bundle.packaged else Path(__file__).resolve().parents[2]
    try:
        completed = subprocess.run(  # noqa: S603 - product-owned argv
            [str(bundle.python), *arguments], cwd=str(cwd), env=environment,
            capture_output=True, text=True, timeout=timeout, check=False,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise NativeError("runtime_command_failed", "OC 的内部组件无法启动。") from error
    log = _log_dir(root) / "maintenance.log"
    with open(log, "a", encoding="utf-8") as stream:
        stream.write(f"$ {' '.join(arguments[:4])}\n{completed.stdout[-4000:]}{completed.stderr[-8000:]}\n")
    output = completed.stdout.strip().splitlines()
    try:
        document = json.loads(output[-1]) if output else {}
    except json.JSONDecodeError:
        document = {"raw": output[-1][:400]}
    if completed.returncode != 0 and check:
        raise NativeError("runtime_command_failed",
                          "OC 的数据准备步骤没有完成，详情已写入诊断日志。")
    return document if isinstance(document, dict) else {"result": document}


def _activate_sql(root: Path, bundle: RuntimeBundle) -> None:
    """Create and activate the OC SQL authority once, then keep it upgraded."""
    marker = _state_dir(root) / SQL_ACTIVATION_FILE
    if marker.exists():
        checked = _core_command(root, bundle, ["-m", "oc_app.hosts.cli.storage_sql", "check"],
                                check=False)
        if checked.get("status") != "ready":
            # An application update brought schema changes: keep a restorable
            # copy of the pre-update data before migrating it.
            _ensure_pre_update_backup(root, bundle)
        _core_command(root, bundle, ["-m", "oc_app.hosts.cli.storage_sql", "upgrade"])
        return
    storage = root / "data" / "oc"
    _core_command(root, bundle, ["-m", "oc_app.hosts.cli.storage_sql", "init"])
    _core_command(root, bundle, [
        "-m", "oc_app.hosts.cli.storage_sql", "activate",
        "--storage-root", str(storage), "--mode", "fresh",
        "--source-digest", "native:" + bundle.release_id, "--approved",
    ])
    _core_command(root, bundle, ["-m", "deployment.personal_owner_bootstrap"])
    native_state.write_private_json(marker, {
        "schema": "contextoctopus.native-sql-activation/1",
        "release_id": bundle.release_id,
    })


def _ensure_pre_update_backup(root: Path, bundle: RuntimeBundle) -> Path:
    """Create at most one whole-Instance rollback point for this release."""
    archive = root / "backups" / f"pre-update-{bundle.release_id}.zip"
    if not archive.is_file():
        from deployment.native.lifecycle import backup
        backup(root, archive=archive)
        _prune_backups(root)
    return archive


def _activate_runtime_graph(root: Path, bundle: RuntimeBundle) -> None:
    """Migrate a durable Runtime graph when this build removed locked core."""
    checked = _core_command(
        root, bundle, ["-m", "oc_app.bootstrap.graph_admin", "compatibility"],
        check=False,
    )
    if not checked.get("ok"):
        raise NativeError("runtime_graph_check_failed",
                          "OC 无法验证现有的 Team 数据，已保留原数据。")
    if checked.get("compatible"):
        return
    if not checked.get("migratable"):
        raise NativeError("runtime_graph_incompatible",
                          "现有的 Team 数据与此版本不兼容，已保留原数据。")
    _ensure_pre_update_backup(root, bundle)
    upgraded = _core_command(
        root, bundle,
        ["-m", "oc_app.bootstrap.graph_admin", "upgrade-core",
         "--release-id", bundle.release_id],
        timeout=900.0, check=False,
    )
    if not upgraded.get("ok"):
        raise NativeError("runtime_graph_migration_failed",
                          "OC 无法安全迁移现有的 Team 数据，已恢复原数据。")


def _prepare_runtime(root: Path, bundle: RuntimeBundle) -> None:
    _activate_sql(root, bundle)
    _activate_runtime_graph(root, bundle)


def _prune_backups(root: Path, keep: int = 3) -> None:
    """Keep only the newest automatic pre-update backups."""
    automatic = sorted((root / "backups").glob("pre-update-*.zip"),
                       key=lambda path: path.stat().st_mtime, reverse=True)
    for stale in automatic[keep:]:
        stale.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# Create


def create(
    root: Path | None = None,
    *,
    bundle: RuntimeBundle | None = None,
    official_home: str | None = None,
    handoff_public_key_b64: str | None = None,
    discover: Callable[[str], str] | None = None,
    instance_id: str | None = None,
    public_host: str | None = None,
    edge_bind_address: str | None = None,
) -> dict[str, Any]:
    """Establish the OC on this machine (idempotent).

    Without ``public_host`` it is a local placement, reachable only from this
    computer.  With it (a server's public IP or a DNS name) it is a
    private-cloud placement served over HTTPS by the bundled edge.
    """
    root = root or native_state.default_root()
    bundle = bundle or resolve_bundle()
    official = (official_home or bundle.official_home).rstrip("/")
    if handoff_public_key_b64 is None and native_state.is_initialized(root):
        handoff_public_key_b64 = native_state.load_placement(root).handoff_public_key_b64
    if handoff_public_key_b64 is None:
        if discover is None:
            from deployment.onboarding import discover_handoff_public_key
            discover = discover_handoff_public_key
        try:
            handoff_public_key_b64 = discover(official)
        except Exception as error:  # noqa: BLE001 - network/identity boundary
            raise NativeError(
                "official_home_unavailable",
                "首次设置需要联网验证 OC 官方身份服务，请检查网络后重试。",
            ) from error
    report = doctor(root, bundle=bundle)
    blocking = [row for row in report["checks"] if row["status"] == "fail"]
    if blocking:
        raise NativeError("prerequisite_missing", blocking[0]["summary"])
    if public_host is not None and bundle.edge_binary is None:
        raise NativeError("edge_unavailable",
                          "这个安装包不包含 HTTPS 入口组件，无法使用公网地址。")
    try:
        result = native_state.initialize(
            root, release_id=bundle.release_id, official_home=official,
            handoff_public_key_b64=handoff_public_key_b64, instance_id=instance_id,
            public_host=public_host, edge_bind_address=edge_bind_address,
        )
    except native_state.NativeStateError as error:
        raise NativeError("instance_invalid", f"无法在这台电脑上建立 OC：{error}") from error
    _activate_sql(root, bundle)
    return {"created": True, "root": str(root), **result}


# --------------------------------------------------------------------------
# Run / start / stop


def _specs(root: Path, bundle: RuntimeBundle):
    placement = native_state.load_placement(root)
    secrets = native_state.load_secrets(root)
    try:
        specs = service_module.build_services(root, bundle, placement, secrets)
    except RuntimeError as error:
        raise NativeError("edge_unavailable",
                          "这个安装包不包含 HTTPS 入口组件，无法使用公网地址。") from error
    if placement.public:
        service_module.write_edge_config(root, placement)
    return placement, specs


def run(root: Path | None = None, *, bundle: RuntimeBundle | None = None) -> int:
    """Run the supervisor in the foreground until a stop is requested."""
    root = root or native_state.default_root()
    bundle = bundle or resolve_bundle()
    if not native_state.is_initialized(root):
        raise NativeError("not_installed", "这台电脑上还没有建立 OC。")
    # Existing Instances gain private directories added by newer runtimes
    # before any child receives one as HOME, cwd, or storage.
    native_state.ensure_runtime_directories(root)
    placement, specs = _specs(root, bundle)
    port = placement.oc_port
    if not native_state.port_available(port):
        raise NativeError("port_in_use",
                          f"端口 {port} 已被其他程序占用，请关闭占用它的程序后重试。")
    from deployment.instance import record_native_runtime
    record_native_runtime(root, bundle.release_id)
    request = _state_dir(root) / ADDRESS_REQUEST_FILE
    if request.exists():
        # A request left behind by a previous run is applied before services
        # start, so the unit never starts on an address the person replaced.
        _apply_address_request(root)
        placement, specs = _specs(root, bundle)
    while True:
        supervisor = Supervisor(_state_dir(root), _log_dir(root), specs,
                                prepare=lambda: _prepare_runtime(root, bundle),
                                interrupt=request.exists)
        code = supervisor.run()
        if not supervisor.interrupted or supervisor.stop_requested or code != 0:
            return code
        # The address was changed from inside the product.  Every service is
        # down; apply the change and bring the same unit up on the new address
        # without ending this process, so a service manager sees no restart.
        _apply_address_request(root)
        placement, specs = _specs(root, bundle)


def _detached_options() -> dict[str, Any]:
    if os.name == "nt":  # pragma: no cover - Windows
        flags = (subprocess.CREATE_NEW_PROCESS_GROUP
                 | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                 | getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return {"creationflags": flags}
    return {"start_new_session": True}


def start(
    root: Path | None = None,
    *,
    bundle: RuntimeBundle | None = None,
    wait: bool = True,
    timeout: float = 900.0,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Start the supervisor in the background and optionally wait for ready."""
    root = root or native_state.default_root()
    bundle = bundle or resolve_bundle()
    if not native_state.is_initialized(root):
        raise NativeError("not_installed", "这台电脑上还没有建立 OC。")
    launched: subprocess.Popen | None = None
    if not is_running(_state_dir(root)):
        environment = service_module.maintenance_environment(root, bundle)
        if bundle.packaged is False:
            # A development checkout passes its bundle description through.
            for name in ("OC_NATIVE_CONTEXTURE_SOURCE", "OC_NATIVE_WEB_ROOT",
                         "OC_NATIVE_OFFICIAL_HOME", "OC_NATIVE_RELEASE_ID",
                         "OC_NATIVE_EDGE_BINARY", "OC_NATIVE_MIN_FREE_BYTES"):
                if os.environ.get(name):
                    environment[name] = os.environ[name]
        else:
            environment["OC_NATIVE_RUNTIME"] = str(bundle.core_paths[0].parent)
        cwd = bundle.core_paths[0] if bundle.packaged else Path(__file__).resolve().parents[2]
        log = open(_log_dir(root) / "supervisor.log", "ab")  # noqa: SIM115 - handed to child
        try:
            launched = subprocess.Popen(  # noqa: S603 - product-owned argv
                [str(bundle.python), "-m", "deployment.native", "run", "--root", str(root)],
                cwd=str(cwd), env=environment, stdin=subprocess.DEVNULL,
                stdout=log, stderr=subprocess.STDOUT, close_fds=True, **_detached_options(),
            )
        except OSError as error:
            raise NativeError("start_failed", "OC 无法在后台启动。") from error
        finally:
            log.close()
    if not wait:
        return status(root)
    deadline = time.monotonic() + timeout
    seen_running = False
    while True:
        current = status(root)
        seen_running = seen_running or current["live"]
        if current["ready"]:
            return current
        if current["phase"] == "failed":
            raise NativeError("start_failed", current.get("error") or "OC 启动失败，详情已写入诊断日志。")
        if seen_running and not current["live"]:
            raise NativeError("start_failed", "OC 启动后意外退出，详情已写入诊断日志。")
        if launched is not None and not current["live"] and launched.poll() is not None:
            # The supervisor refused to start; it printed its reason as JSON.
            raise _supervisor_refusal(root)
        if time.monotonic() >= deadline:
            raise NativeError("start_timeout", "OC 启动时间过长，详情已写入诊断日志。")
        sleep(1.0)


def _supervisor_refusal(root: Path) -> NativeError:
    try:
        lines = (_log_dir(root) / "supervisor.log").read_text(encoding="utf-8").strip().splitlines()
        document = json.loads(lines[-1])
        return NativeError(str(document["code"]), str(document["message"]))
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return NativeError("start_failed", "OC 无法启动，详情已写入诊断日志。")


def stop(root: Path | None = None, *, timeout: float = 120.0,
         sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    root = root or native_state.default_root()
    state_dir = _state_dir(root)
    if is_running(state_dir):
        (state_dir / STOP_FILE).write_text("stop\n", encoding="utf-8")
        deadline = time.monotonic() + timeout
        while is_running(state_dir):
            if time.monotonic() >= deadline:
                raise NativeError("stop_timeout", "OC 没有在预期时间内停止。")
            sleep(0.5)
    return status(root)


def set_address(root: Path | None = None, public_host: str | None = None, *,
                bundle: RuntimeBundle | None = None,
                edge_bind_address: str | None = None) -> dict[str, Any]:
    """Choose how this OC is reached: a public IP, a domain, or local only.

    The center must be stopped; the change applies at the next start.
    """
    root = root or native_state.default_root()
    if not native_state.is_initialized(root):
        raise NativeError("not_installed", "这台机器上还没有建立 OC。")
    if is_running(_state_dir(root)):
        raise NativeError("running", "请先停止 OC，再修改访问地址。")
    if public_host is not None and (bundle or resolve_bundle()).edge_binary is None:
        raise NativeError("edge_unavailable",
                          "这个安装包不包含 HTTPS 入口组件，无法使用公网地址。")
    previous = native_state.load_placement(root)
    try:
        updated = native_state.set_public_host(
            root, public_host, edge_bind_address=edge_bind_address)
    except native_state.NativeStateError as error:
        raise NativeError("address_invalid", str(error)) from error
    return {"origin": updated.origin,
            "public_host": updated.public_host, "previous_origin": previous.origin,
            "changed": updated.origin != previous.origin,
            "placement": "private-cloud" if updated.public else "local"}


# --------------------------------------------------------------------------
# Address as seen and changed from inside the running product


def _write_json(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    temporary.write_text(json.dumps(document, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return document if isinstance(document, dict) else None


def _apply_address_request(root: Path) -> None:
    """Apply a pending address request; never raise, the unit must restart."""
    state_dir = _state_dir(root)
    request = state_dir / ADDRESS_REQUEST_FILE
    document = _read_json(request) or {}
    host = document.get("public_host")
    result: dict[str, Any] = {"public_host": host, "at": time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        if not isinstance(host, str) or not host:
            raise native_state.NativeStateError("地址切换请求不完整。")
        previous = native_state.load_placement(root)
        updated = native_state.set_public_host(root, host)
        result.update(applied=True, origin=updated.origin, previous_origin=previous.origin)
    except Exception as error:  # noqa: BLE001 - recorded for the person, unit restarts
        result.update(applied=False, error=str(error)[:300])
    try:
        _write_json(state_dir / ADDRESS_RESULT_FILE, result)
    finally:
        try:
            request.unlink()
        except FileNotFoundError:
            pass


def _resolve_host(host: str) -> tuple[str, ...]:
    try:
        rows = socket.getaddrinfo(host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    except OSError:
        return ()
    return tuple(sorted({str(row[4][0]) for row in rows}))


def certificate_status(root: Path, host: str) -> dict[str, Any] | None:
    """The certificate the edge currently holds for ``host``, if any.

    Read from the edge's own certificate store; nothing is requested from the
    network and no private key is opened.
    """
    store = root / "data" / "edge" / "certificates"
    try:
        candidates = sorted(store.rglob(f"{host}.crt"),
                            key=lambda path: path.stat().st_mtime, reverse=True)
    except OSError:
        return None
    for candidate in candidates:
        try:
            from cryptography import x509
            certificate = x509.load_pem_x509_certificate(candidate.read_bytes())
            expires = getattr(certificate, "not_valid_after_utc", None)
            if expires is None:  # cryptography < 42
                from datetime import timezone
                expires = certificate.not_valid_after.replace(tzinfo=timezone.utc)
            organization = certificate.issuer.get_attributes_for_oid(
                x509.NameOID.ORGANIZATION_NAME)
            common = certificate.issuer.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
            issuer = " ".join(str(item.value) for item in (*organization[:1], *common[:1]))
        except Exception:  # noqa: BLE001 - an unreadable file is "no certificate yet"
            continue
        return {"not_after": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "issuer": issuer[:120],
                "valid": expires.timestamp() > time.time()}
    return None


def address_info(root: Path | None = None) -> dict[str, Any]:
    """How this OC is reached, for the settings page of the running product."""
    root = root or native_state.default_root()
    if not native_state.is_initialized(root):
        raise NativeError("not_installed", "这台机器上还没有建立 OC。")
    placement = native_state.load_placement(root)
    state_dir = _state_dir(root)
    pending = (_read_json(state_dir / ADDRESS_REQUEST_FILE) or {}).get("public_host")
    last = _read_json(state_dir / ADDRESS_RESULT_FILE)
    host = placement.public_host
    return {
        "placement": "private-cloud" if placement.public else "local",
        "public_host": host,
        "address_kind": (None if host is None
                         else "ip" if native_state.host_is_ip(host) else "domain"),
        "origin": placement.origin,
        "pending_host": pending if isinstance(pending, str) else None,
        "certificate": certificate_status(root, host) if host else None,
        "last_change": last,
    }


def request_address_change(
    root: Path | None = None, public_host: str = "", *,
    acknowledge_mismatch: bool = False,
    resolve: Callable[[str], tuple[str, ...]] = _resolve_host,
) -> dict[str, Any]:
    """Ask the running unit to move to another public address.

    Only a private-cloud OC has a public address; turning one local-only, or a
    local one public, is a decision made on the machine itself with the
    ``address`` command.  The running supervisor applies the request within a
    few seconds: it stops the services, switches the address and starts them
    again, so every sign-in and Agent connection must be made again at the new
    address.
    """
    root = root or native_state.default_root()
    if not native_state.is_initialized(root):
        raise NativeError("not_installed", "这台机器上还没有建立 OC。")
    placement = native_state.load_placement(root)
    if not placement.public:
        raise NativeError("local_only",
                          "本地版只在这台电脑上使用，没有公网地址可以修改。")
    try:
        host = native_state.normalize_public_host(public_host)
    except native_state.NativeStateError as error:
        raise NativeError("address_invalid", str(error)) from error
    if host == placement.public_host:
        return {**address_info(root), "changed": False}
    if not native_state.host_is_ip(host):
        resolved = resolve(host)
        if not resolved:
            raise NativeError(
                "address_unresolved",
                f"域名 {host} 还没有解析到任何地址。请先在域名服务商处把它指向这台服务器，"
                "等解析生效后再试。")
        current = placement.public_host or ""
        if (native_state.host_is_ip(current) and current not in resolved
                and not acknowledge_mismatch):
            raise NativeError(
                "address_mismatch",
                f"域名 {host} 现在指向 {'、'.join(resolved[:3])}，不是这台服务器当前的地址 "
                f"{current}。如果确认域名最终会到达这台服务器（例如经过了转发），可以选择仍然切换。")
    state_dir = _state_dir(root)
    if not is_running(state_dir):
        updated = native_state.set_public_host(root, host)
        return {**address_info(root), "changed": updated.origin != placement.origin}
    _write_json(state_dir / ADDRESS_REQUEST_FILE, {"public_host": host})
    return {**address_info(root), "changed": True}


# --------------------------------------------------------------------------
# Status and doctor


def status(root: Path | None = None) -> dict[str, Any]:
    """Redacted Instance status compatible with ``contextoctopus.instance-status/1``."""
    root = root or native_state.default_root()
    base: dict[str, Any] = {"schema": STATUS_SCHEMA, "installed": False, "live": False,
                            "ready": False, "phase": "absent", "native": True}
    if not native_state.is_initialized(root):
        return base
    try:
        placement = native_state.load_placement(root)
        from deployment.instance import inspect_instance
        instance = inspect_instance(root)
    except Exception as error:  # noqa: BLE001 - report, never crash a status read
        return {**base, "installed": True, "phase": "invalid", "error": str(error)[:300]}
    running = is_running(_state_dir(root))
    supervised = read_state(_state_dir(root)) if running else None
    phase = (supervised or {}).get("phase", "stopped") if running else "stopped"
    services = (supervised or {}).get("services", {})
    result = {
        **base,
        "installed": True,
        "live": running,
        "ready": running and phase == "ready",
        "phase": phase,
        "instance_id": instance["instance_id"],
        "release_id": instance["current_release_id"],
        "target": instance["target"],
        "origin": placement.origin,
        "placement": "private-cloud" if placement.public else "local",
        "public_host": placement.public_host,
        "services": {name: {"state": row.get("state"), "restarts": row.get("restarts", 0)}
                     for name, row in services.items()},
    }
    if supervised and supervised.get("error"):
        result["error"] = supervised["error"]
    from deployment.first_boot import first_boot_complete
    try:
        result["ownerReady"] = first_boot_complete(root)
    except Exception:  # noqa: BLE001
        result["ownerReady"] = False
    return result


def doctor(root: Path | None = None, *, bundle: RuntimeBundle | None = None) -> dict[str, Any]:
    root = root or native_state.default_root()
    checks: list[dict[str, str]] = []

    def check(identifier: str, ok: bool, summary: str, *, warn: bool = False) -> None:
        checks.append({"id": identifier, "status": "pass" if ok else ("warn" if warn else "fail"),
                       "summary": summary})

    machine = platform.machine().lower()
    check("operating-system", sys.platform in {"win32", "linux", "darwin"},
          "当前操作系统受支持。" if sys.platform in {"win32", "linux", "darwin"}
          else "当前操作系统暂不受支持。")
    check("architecture", machine in {"amd64", "x86_64", "arm64", "aarch64"},
          "处理器架构受支持。" if machine in {"amd64", "x86_64", "arm64", "aarch64"}
          else "当前处理器架构暂不受支持。")
    probe_dir = root if root.exists() else next((p for p in root.parents if p.exists()), root.anchor)
    try:
        free = shutil.disk_usage(probe_dir).free
    except OSError:
        free = 0
    minimum = int(os.environ.get("OC_NATIVE_MIN_FREE_BYTES", MIN_FREE_BYTES))
    check("disk", free >= minimum,
          "磁盘空间充足。" if free >= minimum
          else f"磁盘剩余空间不足 {max(1, minimum // 1024 ** 3)} GB，请清理后重试。")
    try:
        selected = bundle or resolve_bundle()
        check("runtime-bundle", True, "OC 运行组件完整。")
    except Exception:  # noqa: BLE001
        selected = None
        check("runtime-bundle", False, "OC 运行组件不完整，请重新安装 OC。")
    if selected is not None:
        check("workspace-assets", selected.web_root is not None,
              "界面资源完整。" if selected.web_root else "网页工作台资源缺失（桌面客户端仍可使用）。",
              warn=True)
    running = native_state.is_initialized(root) and is_running(_state_dir(root))
    if native_state.is_initialized(root):
        try:
            placement = native_state.load_placement(root)
            port = placement.oc_port
            ok = running or native_state.port_available(port)
            check("port-oc", ok, f"端口 {port} 可用。" if ok
                  else f"端口 {port} 已被其他程序占用。")
        except native_state.NativeStateError as error:
            check("instance-config", False, f"OC 配置损坏：{error}")
    return {"host_ready": all(row["status"] != "fail" for row in checks), "checks": checks,
            "failures": [row["id"] for row in checks if row["status"] == "fail"]}


# --------------------------------------------------------------------------
# Owner first boot (official Home claim → private Owner)


def native_owner_identity(
    instance_root: Path,
    endpoint: str,
    status_document: dict[str, Any],
    *,
    user_id: str,
    email: str,
    display_name: str = "",
    apply: bool = False,
    bundle: RuntimeBundle | None = None,
) -> dict[str, Any]:
    """Pre-authorize the claimed Owner through the Account CLI, natively."""
    from deployment.owner import (
        IDENTITY_CLAIM_TTL_DAYS, OWNER_IDENTITY_RESULT_SCHEMA, owner_identity_plan,
    )
    if apply is not True:
        raise NativeError("invalid_request", "owner identity provisioning requires apply")
    plan = owner_identity_plan(instance_root, endpoint, status_document,
                               user_id=user_id, email=email, display_name=display_name)
    bundle = bundle or resolve_bundle()
    database = instance_root / "data" / "oc" / "state" / "oc.db"
    environment = service_module.maintenance_environment(instance_root, bundle)
    cwd = bundle.core_paths[0] if bundle.packaged else Path(__file__).resolve().parents[2]
    # Product modules live in one protected native library in distributable
    # bundles.  ``python -m`` asks runpy to execute a second module instance;
    # native loaders cannot provide that source-style ``__main__`` execution
    # reliably (it can return success without calling the CLI).  Import the
    # protected module once and invoke its closed CLI entry point explicitly.
    bootstrap = (
        "from oc_app.modules.account.adapters.users import _main; "
        "raise SystemExit(_main())"
    )
    completed = subprocess.run(  # noqa: S603 - product-owned argv
        [str(bundle.python), "-s", "-c", bootstrap,
         "--database", str(database), "bootstrap-identity", plan["owner_id"],
         "--email", plan["owner_email"], "--name", plan["owner_display_name"],
         "--ttl-days", str(IDENTITY_CLAIM_TTL_DAYS)],
        cwd=str(cwd), env=environment, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60, check=False,
        stdin=subprocess.DEVNULL,
    )
    if completed.returncode != 0 or not completed.stdout.lstrip().startswith("✓"):
        raise NativeError("owner_bootstrap_failed", "首个账户授权没有完成，请重试。")
    return {
        "schema": OWNER_IDENTITY_RESULT_SCHEMA,
        "ok": True,
        "instance_id": plan["instance_id"],
        "release_id": plan["release_id"],
        "owner_id": plan["owner_id"],
        "owner_email": plan["owner_email"],
        "login_url": plan["login_url"],
        "claim_ttl_days": plan["claim_ttl_days"],
        "authentication_authority": "workos",
        "local_password_created": False,
        "next_step": "open-login-url-now",
    }


def owner_continue(root: Path | None = None, *, bundle: RuntimeBundle | None = None,
                   instance_name: str = "OC") -> dict[str, Any]:
    """Advance the first-Owner flow by one non-blocking step.

    Returns ``{"state": "ready_for_login", "loginUrl": ...}`` when done, or
    ``{"state": "waiting_for_owner", "verificationUrl": ..., "expiresAt": ...,
    "securityCode": ...}`` while the person still has to accept the claim on
    the official Home.  Calling it again is always safe: an accepted claim is
    finished, a pending one is reported, an expired one is replaced.
    """
    from deployment.first_boot import complete_first_boot, first_boot_complete
    from deployment.pairing import (
        BINDING_FILE, CLAIM_FILE, PairingError, claim_status, pair_instance, pairing_review,
    )
    root = root or native_state.default_root()
    bundle = bundle or resolve_bundle()
    placement = native_state.load_placement(root)
    login_url = placement.origin + "/v1/auth/start?return_to=%2Fcockpit"
    if first_boot_complete(root):
        # The recorded login URL names the address at claim time; always
        # answer with the current one.
        return {"state": "ready_for_login", "loginUrl": login_url}
    current = status(root)
    if not current["ready"]:
        raise NativeError("not_ready", "OC 还没有准备好，请先启动 OC。")
    config = root / "config"
    try:
        if not (config / BINDING_FILE).exists():
            if (config / CLAIM_FILE).exists():
                try:
                    claimed = claim_status(root)
                except PairingError:
                    # An expired claim has no authority; pairing starts over.
                    pair_instance(root, placement.official_home, current,
                                  instance_name=instance_name,
                                  cockpit_url=placement.origin + "/cockpit")
                    claimed = claim_status(root)
            else:
                pair_instance(root, placement.official_home, current,
                              instance_name=instance_name,
                              cockpit_url=placement.origin + "/cockpit")
                claimed = claim_status(root)
        else:
            claimed = claim_status(root)
        if claimed.get("state") != "claimed":
            review = pairing_review(root)
            return {"state": "waiting_for_owner", "verificationUrl": review.get("claim_url"),
                    "expiresAt": review.get("expires_at"),
                    "securityCode": review.get("security_code")}
    except (PairingError, OSError, ValueError) as error:
        raise NativeError("official_home_unavailable",
                          "暂时无法连接 OC 官方身份服务，请稍后重试。") from error
    result = complete_first_boot(
        root, placement.origin, current, timeout_seconds=1,
        open_browser=lambda url: False, apply=True,
        owner_executor=lambda *args, **kwargs: native_owner_identity(*args, bundle=bundle, **kwargs),
    )
    return {"state": "ready_for_login", "loginUrl": login_url}


__all__ = [
    "NativeError", "address_info", "certificate_status", "create", "doctor",
    "native_owner_identity", "owner_continue", "request_address_change",
    "run", "set_address", "start", "status", "stop",
]
