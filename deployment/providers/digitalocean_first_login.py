"""Restart-safe host orchestration for one DigitalOcean Personal Instance."""

from __future__ import annotations

import argparse
import datetime
import fcntl
import ipaddress
import json
import os
import pwd
import secrets
import shlex
import stat
import subprocess
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from deployment.pairing import BINDING_FILE, CLAIM_FILE, pairing_review
from deployment.providers.digitalocean_ingress import (
    INGRESS_TLS_ROOT,
    DigitalOceanIngressError,
    discover_public_ipv4,
    managed_ingress_plan,
    observe_ready_ingress,
    prepared_ingress_receipt,
    render_caddy_config,
    write_prepared_ingress_receipt,
)
from deployment.status import instance_status
from deployment.timestamps import validate_utc_timestamp

FIRST_LOGIN_PLAN_SCHEMA = "contextoctopus.digitalocean-first-login-plan/1"
FIRST_LOGIN_PHASE_SCHEMA = "contextoctopus.digitalocean-first-login-phase/1"
FIRST_LOGIN_RESULT_SCHEMA = "contextoctopus.digitalocean-first-login-result/1"
PHASES = ("ingress_prepared", "runtime_ready", "claim_pending", "ready")

DEFAULT_BOOTSTRAP_ROOT = Path("/opt/contextoctopus-bootstrap")
DEFAULT_INSTANCE_ROOT = Path("/opt/contextoctopus")
DEFAULT_RELEASE_ROOT = DEFAULT_BOOTSTRAP_ROOT / "release"
DEFAULT_LAUNCHER = Path("/usr/local/bin/contextoctopus")
DEFAULT_CERTBOT = Path("/usr/bin/certbot")
DEFAULT_CADDY = Path("/usr/bin/caddy")
DEFAULT_SYSTEMCTL = Path("/usr/bin/systemctl")
DEFAULT_CADDY_CONFIG = Path("/etc/contextoctopus/Caddyfile")
DEFAULT_RENEWAL_HOOK = Path(
    "/etc/letsencrypt/renewal-hooks/deploy/contextoctopus-caddy-reload",
)
DEFAULT_RUNTIME_ROOT = Path("/run/contextoctopus-first-login")
DEFAULT_TLS_ROOT = Path(INGRESS_TLS_ROOT)
DEFAULT_HOST_PYTHON = Path("/opt/contextoctopus-marketplace/bin/host-python")
CADDY_SERVICE = "contextoctopus-caddy.service"
CERTBOT_TIMER = "certbot.timer"

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
Clock = Callable[[], datetime.datetime]
StatusReader = Callable[[Path], dict[str, Any]]


class DigitalOceanFirstLoginError(RuntimeError):
    """The dedicated Marketplace host could not complete first login safely."""


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(command), check=False, text=True)


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _timestamp(value: datetime.datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise DigitalOceanFirstLoginError("first-login time must be timezone-aware")
    return value.astimezone(datetime.UTC).isoformat().replace("+00:00", "Z")


def _official_origin(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise DigitalOceanFirstLoginError("official Home origin is invalid") from error
    hostname = (parsed.hostname or "").lower()
    try:
        hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise DigitalOceanFirstLoginError("official Home origin is invalid") from error
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise DigitalOceanFirstLoginError("official Home origin is invalid")
    if (
        parsed.scheme != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or port == 0
    ):
        raise DigitalOceanFirstLoginError(
            "official Home must be a credential-free HTTPS origin",
        )
    authority = hostname
    if port is not None:
        authority += f":{port}"
    return f"https://{authority}"


def _owned_directory(path: Path, *, private: bool) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise DigitalOceanFirstLoginError(
            f"required first-login directory is unavailable: {path}",
        ) from error
    mode = stat.S_IMODE(info.st_mode)
    if (
        not path.is_absolute()
        or path == Path("/")
        or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or (private and mode != 0o700)
        or (not private and mode & 0o022)
    ):
        raise DigitalOceanFirstLoginError(
            f"first-login directory ownership is unsafe: {path}",
        )


def _ensure_private_directory(path: Path) -> None:
    if path.exists() or path.is_symlink():
        _owned_directory(path, private=True)
        return
    _owned_directory(path.parent, private=False)
    try:
        path.mkdir(mode=0o700)
    except OSError as error:
        raise DigitalOceanFirstLoginError(
            f"first-login private directory cannot be created: {path}",
        ) from error
    _owned_directory(path, private=True)


@contextmanager
def _first_login_lock(bootstrap_root: Path) -> Iterator[None]:
    _owned_directory(bootstrap_root, private=True)
    path = bootstrap_root / "first-login.lock"
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, 0o600)
    except OSError as error:
        raise DigitalOceanFirstLoginError("first-login lock is unavailable") from error
    try:
        info = os.fstat(descriptor)
        if not (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
        ):
            raise DigitalOceanFirstLoginError("first-login lock ownership is unsafe")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise DigitalOceanFirstLoginError(
                "another DigitalOcean first-login session is active",
            ) from error
        yield
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)


def _owned_executable(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise DigitalOceanFirstLoginError(
            f"required first-login executable is unavailable: {path}",
        ) from error
    if (
        not path.is_absolute()
        or not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.geteuid()
        or info.st_nlink != 1
        or stat.S_IMODE(info.st_mode) & 0o022
        or not os.access(path, os.X_OK)
    ):
        raise DigitalOceanFirstLoginError(
            f"first-login executable ownership is unsafe: {path}",
        )


def _read_certbot_material(path: Path, *, maximum: int) -> bytes:
    try:
        resolved = path.resolve(strict=True)
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(resolved, flags)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not (
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.geteuid()
                and info.st_nlink == 1
                and not stat.S_IMODE(info.st_mode) & 0o022
                and info.st_size <= maximum
            ):
                raise DigitalOceanFirstLoginError(
                    "managed ingress certificate material ownership is unsafe",
                )
            payload = stream.read(maximum + 1)
    except OSError as error:
        raise DigitalOceanFirstLoginError(
            "managed ingress certificate material is unavailable",
        ) from error
    if not payload or len(payload) > maximum:
        raise DigitalOceanFirstLoginError(
            "managed ingress certificate material is invalid",
        )
    return payload


def _replace_tls_material(
    tls_root: Path,
    *,
    name: str,
    payload: bytes,
    caddy_gid: int,
) -> None:
    if name not in {"fullchain.pem", "privkey.pem"}:
        raise DigitalOceanFirstLoginError("managed ingress TLS destination is invalid")
    try:
        directory = tls_root.lstat()
    except OSError as error:
        raise DigitalOceanFirstLoginError(
            "managed ingress TLS directory is unavailable",
        ) from error
    if not (
        tls_root.is_absolute()
        and tls_root != Path("/")
        and stat.S_ISDIR(directory.st_mode)
        and directory.st_uid == os.geteuid()
        and directory.st_gid == caddy_gid
        and stat.S_IMODE(directory.st_mode) == 0o750
    ):
        raise DigitalOceanFirstLoginError("managed ingress TLS directory is unsafe")
    destination = tls_root / name
    if destination.exists() or destination.is_symlink():
        try:
            existing = destination.lstat()
        except OSError as error:
            raise DigitalOceanFirstLoginError(
                "managed ingress TLS destination is unavailable",
            ) from error
        if not (
            stat.S_ISREG(existing.st_mode)
            and existing.st_uid == os.geteuid()
            and existing.st_gid == caddy_gid
            and existing.st_nlink == 1
            and stat.S_IMODE(existing.st_mode) == 0o640
        ):
            raise DigitalOceanFirstLoginError(
                "managed ingress TLS destination is unsafe",
            )
    temporary = tls_root / f".{name}.{secrets.token_hex(8)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(temporary, flags, 0o640)
        with os.fdopen(descriptor, "wb") as stream:
            os.fchown(stream.fileno(), os.geteuid(), caddy_gid)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        parent = os.open(tls_root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    except OSError as error:
        raise DigitalOceanFirstLoginError(
            "managed ingress TLS material cannot be installed",
        ) from error
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _sync_tls_material(
    *,
    fullchain_path: Path,
    private_key_path: Path,
    tls_root: Path,
    caddy_gid: int,
) -> None:
    fullchain = _read_certbot_material(fullchain_path, maximum=256 * 1024)
    private_key = _read_certbot_material(private_key_path, maximum=64 * 1024)
    _replace_tls_material(
        tls_root,
        name="fullchain.pem",
        payload=fullchain,
        caddy_gid=caddy_gid,
    )
    _replace_tls_material(
        tls_root,
        name="privkey.pem",
        payload=private_key,
        caddy_gid=caddy_gid,
    )


def _write_exact(path: Path, payload: bytes, *, mode: int) -> None:
    """Create an image-owned public file, or accept only the exact existing bytes."""
    if not path.is_absolute() or path == Path("/"):
        raise DigitalOceanFirstLoginError("first-login output path is unsafe")
    _owned_directory(path.parent, private=False)
    if path.exists() or path.is_symlink():
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            descriptor = os.open(path, flags)
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not (
                    stat.S_ISREG(info.st_mode)
                    and info.st_uid == os.geteuid()
                    and info.st_nlink == 1
                    and stat.S_IMODE(info.st_mode) == mode
                    and info.st_size == len(payload)
                ):
                    raise DigitalOceanFirstLoginError(
                        f"first-login output conflicts with image ownership: {path}",
                    )
                existing = stream.read(len(payload) + 1)
        except OSError as error:
            raise DigitalOceanFirstLoginError(
                f"first-login output is unreadable: {path}",
            ) from error
        if existing != payload:
            raise DigitalOceanFirstLoginError(
                f"first-login output conflicts with image ownership: {path}",
            )
        return
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, mode)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(path, mode, follow_symlinks=False)
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    except OSError as error:
        raise DigitalOceanFirstLoginError(
            f"first-login output cannot be written: {path}",
        ) from error


def _command(runner: Runner, command: Sequence[str], reason: str) -> None:
    try:
        result = runner(tuple(command))
    except (OSError, subprocess.SubprocessError) as error:
        raise DigitalOceanFirstLoginError(reason) from error
    if result.returncode != 0:
        raise DigitalOceanFirstLoginError(reason)


def _phase_path(bootstrap_root: Path, phase: str) -> Path:
    return bootstrap_root / "state" / f"{phase}.json"


def _phase_document(
    *,
    phase: str,
    public_origin: str,
    instance_root: Path,
    observed_at: str,
    evidence: dict[str, Any],
) -> dict[str, Any]:
    if phase not in PHASES:
        raise DigitalOceanFirstLoginError("first-login phase is invalid")
    return {
        "schema": FIRST_LOGIN_PHASE_SCHEMA,
        "provider": "digitalocean",
        "phase": phase,
        "public_origin": public_origin,
        "instance_root": str(instance_root),
        "observed_at": observed_at,
        "evidence": evidence,
    }


def _phase_evidence_valid(phase: str, evidence: Any) -> bool:
    if not isinstance(evidence, dict):
        return False
    if phase == "ingress_prepared":
        return (
            set(evidence) == {
                "certificate_sha256", "caddy_config_sha256",
                "renewal_timer_active",
            }
            and all(
                isinstance(evidence.get(name), str)
                and len(evidence[name]) == 64
                and all(character in "0123456789abcdef" for character in evidence[name])
                for name in ("certificate_sha256", "caddy_config_sha256")
            )
            and evidence.get("renewal_timer_active") is True
        )
    if phase == "runtime_ready":
        return (
            set(evidence) == {"instance_id", "release_id", "certificate_sha256"}
            and all(isinstance(evidence.get(name), str) and evidence[name] for name in evidence)
            and len(evidence["certificate_sha256"]) == 64
            and all(
                character in "0123456789abcdef"
                for character in evidence["certificate_sha256"]
            )
        )
    if phase == "claim_pending":
        return (
            set(evidence) == {"instance_id", "state", "claim_url"}
            and isinstance(evidence.get("instance_id"), str)
            and bool(evidence["instance_id"])
            and evidence.get("state") in {"waiting_for_owner", "claimed"}
            and (
                isinstance(evidence.get("claim_url"), str)
                or evidence.get("claim_url") is None
            )
        )
    if phase == "ready":
        return (
            set(evidence) == {
                "instance_id", "authentication_authority", "local_password_created",
            }
            and isinstance(evidence.get("instance_id"), str)
            and bool(evidence["instance_id"])
            and evidence.get("authentication_authority") == "workos"
            and evidence.get("local_password_created") is False
        )
    return False


def _load_phase(
    path: Path,
    *,
    expected_phase: str,
    public_origin: str,
    instance_root: Path,
) -> dict[str, Any] | None:
    if not path.exists() and not path.is_symlink():
        return None
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not (
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.geteuid()
                and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_size <= 64 * 1024
            ):
                raise DigitalOceanFirstLoginError("first-login phase receipt is invalid")
            document = json.loads(stream.read(64 * 1024 + 1))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DigitalOceanFirstLoginError("first-login phase receipt is unreadable") from error
    required = {
        "schema", "provider", "phase", "public_origin", "instance_root",
        "observed_at", "evidence",
    }
    if not (
        isinstance(document, dict)
        and set(document) == required
        and document.get("schema") == FIRST_LOGIN_PHASE_SCHEMA
        and document.get("provider") == "digitalocean"
        and document.get("phase") == expected_phase
        and document.get("public_origin") == public_origin
        and document.get("instance_root") == str(instance_root)
        and isinstance(document.get("observed_at"), str)
        and _phase_evidence_valid(expected_phase, document.get("evidence"))
    ):
        raise DigitalOceanFirstLoginError("first-login phase receipt is invalid")
    try:
        validate_utc_timestamp(document["observed_at"], "observed_at")
    except ValueError as error:
        raise DigitalOceanFirstLoginError("first-login phase receipt is invalid") from error
    return document


def _record_phase(
    bootstrap_root: Path,
    document: dict[str, Any],
) -> dict[str, Any]:
    phase = document["phase"]
    state_root = bootstrap_root / "state"
    _ensure_private_directory(state_root)
    path = _phase_path(bootstrap_root, phase)
    existing = _load_phase(
        path,
        expected_phase=phase,
        public_origin=document["public_origin"],
        instance_root=Path(document["instance_root"]),
    )
    if existing is not None:
        return existing
    payload = (json.dumps(document, sort_keys=True, indent=2) + "\n").encode()
    _write_exact(path, payload, mode=0o600)
    return document


def first_login_plan(
    *,
    official_home: str,
    bootstrap_root: Path = DEFAULT_BOOTSTRAP_ROOT,
    instance_root: Path = DEFAULT_INSTANCE_ROOT,
    release_root: Path = DEFAULT_RELEASE_ROOT,
    launcher: Path = DEFAULT_LAUNCHER,
) -> dict[str, Any]:
    """Describe the one-time SSH flow without collecting or returning secrets."""
    origin = _official_origin(official_home)
    return {
        "schema": FIRST_LOGIN_PLAN_SCHEMA,
        "provider": "digitalocean",
        "target": "recommended-cloud",
        "official_home": origin,
        "bootstrap_root": str(bootstrap_root),
        "instance_root": str(instance_root),
        "release_root": str(release_root),
        "launcher": str(launcher),
        "model_key_transport": "hidden-terminal-to-local-installer-only",
        "official_home_receives_model_key": False,
        "phases": list(PHASES),
        "resume": "re-run-the-same-first-login-command",
        "actions_applied": False,
    }


def prepare_host_ingress(
    public_ipv4: str,
    *,
    now: datetime.datetime,
    runner: Runner = _run,
    certbot: Path = DEFAULT_CERTBOT,
    caddy: Path = DEFAULT_CADDY,
    systemctl: Path = DEFAULT_SYSTEMCTL,
    caddy_config_path: Path = DEFAULT_CADDY_CONFIG,
    renewal_hook_path: Path = DEFAULT_RENEWAL_HOOK,
    runtime_root: Path = DEFAULT_RUNTIME_ROOT,
    certificate_path: Path | None = None,
    fullchain_path: Path | None = None,
    private_key_path: Path | None = None,
    tls_root: Path = DEFAULT_TLS_ROOT,
    caddy_gid: int | None = None,
    renewal_python: Path = DEFAULT_HOST_PYTHON,
) -> tuple[dict[str, Any], Path]:
    """Issue and verify the short-lived leaf while keeping public Caddy stopped."""
    for executable in (certbot, caddy, systemctl, renewal_python):
        _owned_executable(executable)
    plan = managed_ingress_plan(public_ipv4)
    certbot_command = (str(certbot), *plan["certificate"]["argv"][1:])
    _command(runner, certbot_command, "managed ingress certificate issuance failed")
    lineage = Path(f"/etc/letsencrypt/live/{public_ipv4}")
    certificate_path = certificate_path or lineage / "cert.pem"
    fullchain_path = fullchain_path or lineage / "fullchain.pem"
    private_key_path = private_key_path or lineage / "privkey.pem"
    certificate_pem = _read_certbot_material(certificate_path, maximum=64 * 1024)
    if caddy_gid is None:
        try:
            caddy_gid = pwd.getpwnam("caddy").pw_gid
        except KeyError as error:
            raise DigitalOceanFirstLoginError("caddy service account is unavailable") from error
    _sync_tls_material(
        fullchain_path=fullchain_path,
        private_key_path=private_key_path,
        tls_root=tls_root,
        caddy_gid=caddy_gid,
    )
    caddy_config = render_caddy_config(public_ipv4)
    _write_exact(caddy_config_path, caddy_config.encode(), mode=0o644)
    renewal_hook = (
        "#!/bin/sh\n"
        "set -eu\n"
        "lineage=${RENEWED_LINEAGE:?}\n"
        f'exec {shlex.quote(str(renewal_python))} -B -m '
        'deployment.providers.digitalocean_first_login --renew-lineage "$lineage"\n'
    ).encode()
    _write_exact(renewal_hook_path, renewal_hook, mode=0o755)
    _command(
        runner,
        (str(caddy), "validate", "--config", str(caddy_config_path)),
        "managed ingress Caddy configuration failed validation",
    )
    _command(
        runner,
        (str(systemctl), "enable", "--now", CERTBOT_TIMER),
        "managed ingress renewal timer could not be enabled",
    )
    _command(
        runner,
        (str(systemctl), "is-active", "--quiet", CERTBOT_TIMER),
        "managed ingress renewal timer is inactive",
    )
    observed_at = _timestamp(now)
    try:
        prepared = prepared_ingress_receipt(
            public_ipv4=public_ipv4,
            certificate_pem=certificate_pem,
            caddy_config=caddy_config,
            renewal_timer_active=True,
            observed_at=observed_at,
            now=now,
        )
        _ensure_private_directory(runtime_root)
        receipt_path = runtime_root / (
            f"managed-ingress-{int(now.timestamp())}-{secrets.token_hex(4)}.json"
        )
        write_prepared_ingress_receipt(receipt_path, prepared, now=now)
    except DigitalOceanIngressError as error:
        raise DigitalOceanFirstLoginError(str(error)) from error
    return prepared, receipt_path


def renew_ingress_material(
    lineage: Path,
    *,
    now: datetime.datetime | None = None,
    runner: Runner = _run,
    caddy: Path = DEFAULT_CADDY,
    systemctl: Path = DEFAULT_SYSTEMCTL,
    caddy_config_path: Path = DEFAULT_CADDY_CONFIG,
    tls_root: Path = DEFAULT_TLS_ROOT,
    caddy_gid: int | None = None,
    allowed_lineage_root: Path = Path("/etc/letsencrypt/live"),
) -> dict[str, Any]:
    """Validate renewed Certbot material, replace the Caddy copy, and reload."""
    for executable in (caddy, systemctl):
        _owned_executable(executable)
    if not lineage.is_absolute() or lineage.parent != allowed_lineage_root:
        raise DigitalOceanFirstLoginError("renewed certificate lineage is invalid")
    try:
        lineage_info = lineage.lstat()
    except OSError as error:
        raise DigitalOceanFirstLoginError("renewed certificate lineage is invalid") from error
    if not (
        stat.S_ISDIR(lineage_info.st_mode)
        and lineage_info.st_uid == os.geteuid()
        and not stat.S_IMODE(lineage_info.st_mode) & 0o022
    ):
        raise DigitalOceanFirstLoginError("renewed certificate lineage is invalid")
    try:
        public_ipv4 = str(ipaddress.ip_address(lineage.name))
    except ValueError as error:
        raise DigitalOceanFirstLoginError("renewed certificate lineage is invalid") from error
    instant = now or _utc_now()
    certificate_pem = _read_certbot_material(lineage / "cert.pem", maximum=64 * 1024)
    try:
        caddy_config = caddy_config_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise DigitalOceanFirstLoginError(
            "managed ingress Caddy configuration is unavailable",
        ) from error
    prepared = prepared_ingress_receipt(
        public_ipv4=public_ipv4,
        certificate_pem=certificate_pem,
        caddy_config=caddy_config,
        renewal_timer_active=True,
        observed_at=_timestamp(instant),
        now=instant,
    )
    _command(
        runner,
        (str(caddy), "validate", "--config", str(caddy_config_path)),
        "renewed Caddy configuration failed validation",
    )
    if caddy_gid is None:
        try:
            caddy_gid = pwd.getpwnam("caddy").pw_gid
        except KeyError as error:
            raise DigitalOceanFirstLoginError("caddy service account is unavailable") from error
    _sync_tls_material(
        fullchain_path=lineage / "fullchain.pem",
        private_key_path=lineage / "privkey.pem",
        tls_root=tls_root,
        caddy_gid=caddy_gid,
    )
    _command(
        runner,
        (str(systemctl), "reload", CADDY_SERVICE),
        "managed ingress reload failed",
    )
    _command(
        runner,
        (str(systemctl), "is-active", "--quiet", CADDY_SERVICE),
        "managed ingress service is inactive after renewal",
    )
    return {
        "schema": "contextoctopus.digitalocean-ingress-renewal/1",
        "ok": True,
        "public_origin": prepared["public_origin"],
        "certificate_sha256": prepared["certificate"]["sha256"],
        "renewed_at": prepared["observed_at"],
        "caddy_reloaded": True,
    }


def _install_command(
    *,
    launcher: Path,
    instance_root: Path,
    release_root: Path,
    receipt_path: Path,
    official_home: str,
    public_origin: str,
    instance_name: str,
) -> tuple[str, ...]:
    return (
        str(launcher), "install",
        "--target", "recommended-cloud",
        "--instance-root", str(instance_root),
        "--release-dir", str(release_root),
        "--managed-ingress-receipt", str(receipt_path),
        "--official-home", official_home,
        "--private-public-origin", public_origin,
        "--cockpit-url", public_origin + "/cockpit",
        "--instance-name", instance_name,
        "--terminal-setup",
        "--defer-finish-setup",
        "--no-open-browser",
        "--apply",
        "--json",
    )


def _pair_command(
    *,
    launcher: Path,
    instance_root: Path,
    official_home: str,
    public_origin: str,
    instance_name: str,
) -> tuple[str, ...]:
    return (
        str(launcher), "pair",
        "--target", "recommended-cloud",
        "--instance-root", str(instance_root),
        "--official-home", official_home,
        "--cockpit-url", public_origin + "/cockpit",
        "--instance-name", instance_name,
        "--apply",
        "--json",
    )


def _finish_command(
    *,
    launcher: Path,
    instance_root: Path,
    public_origin: str,
    claim_timeout: int,
) -> tuple[str, ...]:
    return (
        str(launcher), "finish-setup",
        "--target", "recommended-cloud",
        "--instance-root", str(instance_root),
        "--endpoint", public_origin,
        "--claim-timeout", str(claim_timeout),
        "--no-open-browser",
        "--apply",
        "--json",
    )


def _complete_first_login_locked(
    *,
    official_home: str,
    instance_name: str = "My private brain",
    claim_timeout: int = 900,
    bootstrap_root: Path = DEFAULT_BOOTSTRAP_ROOT,
    instance_root: Path = DEFAULT_INSTANCE_ROOT,
    release_root: Path = DEFAULT_RELEASE_ROOT,
    launcher: Path = DEFAULT_LAUNCHER,
    systemctl: Path = DEFAULT_SYSTEMCTL,
    runner: Runner = _run,
    clock: Clock = _utc_now,
    metadata_reader: Callable[[], str] = discover_public_ipv4,
    ingress_preparer: Callable[..., tuple[dict[str, Any], Path]] = prepare_host_ingress,
    status_reader: StatusReader = instance_status,
    ready_observer: Callable[..., dict[str, Any]] = observe_ready_ingress,
    pairing_reader: Callable[[Path], dict[str, Any]] = pairing_review,
    apply: bool = False,
) -> dict[str, Any]:
    """Compose existing installer/pairing commands around the managed host edge."""
    if apply is not True:
        raise DigitalOceanFirstLoginError("DigitalOcean first login requires apply")
    official_home = _official_origin(official_home)
    name = str(instance_name or "").strip()
    if not name or len(name) > 80 or any(ord(character) < 32 for character in name):
        raise DigitalOceanFirstLoginError("Instance name is invalid")
    if type(claim_timeout) is not int or not 1 <= claim_timeout <= 3600:
        raise DigitalOceanFirstLoginError("claim timeout must be between 1 and 3600 seconds")
    _owned_directory(bootstrap_root, private=True)
    _owned_directory(release_root, private=False)
    _owned_executable(launcher)
    _owned_executable(systemctl)
    public_ipv4 = metadata_reader()
    public_origin = f"https://{public_ipv4}"
    ready_path = _phase_path(bootstrap_root, "ready")
    existing_ready = _load_phase(
        ready_path,
        expected_phase="ready",
        public_origin=public_origin,
        instance_root=instance_root,
    )
    if existing_ready is not None:
        return {
            "schema": FIRST_LOGIN_RESULT_SCHEMA,
            "ok": True,
            "phase": "ready",
            "public_origin": public_origin,
            "cockpit_url": public_origin + "/cockpit",
            "instance_root": str(instance_root),
            "resumed": True,
        }
    now = clock()
    prepared, receipt_path = ingress_preparer(
        public_ipv4,
        now=now,
        runner=runner,
        systemctl=systemctl,
    )
    _record_phase(bootstrap_root, _phase_document(
        phase="ingress_prepared",
        public_origin=public_origin,
        instance_root=instance_root,
        observed_at=_timestamp(now),
        evidence={
            "certificate_sha256": prepared["certificate"]["sha256"],
            "caddy_config_sha256": prepared["caddy_config_sha256"],
            "renewal_timer_active": True,
        },
    ))
    status = status_reader(instance_root)
    if status.get("installed") is not True:
        install = _install_command(
            launcher=launcher,
            instance_root=instance_root,
            release_root=release_root,
            receipt_path=receipt_path,
            official_home=official_home,
            public_origin=public_origin,
            instance_name=name,
        )
        try:
            install_result = runner(install)
        except (OSError, subprocess.SubprocessError) as error:
            raise DigitalOceanFirstLoginError("Personal runtime install failed") from error
        status = status_reader(instance_root)
        if install_result.returncode not in {0, 2} or status.get("ready") is not True:
            raise DigitalOceanFirstLoginError("Personal runtime install failed")
    if not (
        status.get("installed") is True
        and status.get("ready") is True
        and status.get("target") == "recommended-cloud"
        and isinstance(status.get("instance_id"), str)
        and status["instance_id"]
    ):
        raise DigitalOceanFirstLoginError("Personal runtime is not ready")
    _command(
        runner,
        (str(systemctl), "enable", "--now", CADDY_SERVICE),
        "managed ingress service could not be started",
    )
    _command(
        runner,
        (str(systemctl), "is-active", "--quiet", CADDY_SERVICE),
        "managed ingress service is inactive",
    )
    probed_at = _timestamp(clock())
    try:
        ready_ingress = ready_observer(prepared, probed_at=probed_at)
    except DigitalOceanIngressError as error:
        raise DigitalOceanFirstLoginError(str(error)) from error
    _record_phase(bootstrap_root, _phase_document(
        phase="runtime_ready",
        public_origin=public_origin,
        instance_root=instance_root,
        observed_at=probed_at,
        evidence={
            "instance_id": status["instance_id"],
            "release_id": status.get("release_id"),
            "certificate_sha256": ready_ingress["certificate_sha256"],
        },
    ))
    claim_path = instance_root / "config" / CLAIM_FILE
    binding_path = instance_root / "config" / BINDING_FILE
    if not (claim_path.exists() or claim_path.is_symlink()) and not (
        binding_path.exists() or binding_path.is_symlink()
    ):
        _command(
            runner,
            _pair_command(
                launcher=launcher,
                instance_root=instance_root,
                official_home=official_home,
                public_origin=public_origin,
                instance_name=name,
            ),
            "official Home pairing could not be started",
        )
    review = pairing_reader(instance_root)
    _record_phase(bootstrap_root, _phase_document(
        phase="claim_pending",
        public_origin=public_origin,
        instance_root=instance_root,
        observed_at=_timestamp(clock()),
        evidence={
            "instance_id": status["instance_id"],
            "state": review["state"],
            "claim_url": review.get("claim_url"),
        },
    ))
    _command(
        runner,
        _finish_command(
            launcher=launcher,
            instance_root=instance_root,
            public_origin=public_origin,
            claim_timeout=claim_timeout,
        ),
        "first-login Owner handoff did not complete",
    )
    _record_phase(bootstrap_root, _phase_document(
        phase="ready",
        public_origin=public_origin,
        instance_root=instance_root,
        observed_at=_timestamp(clock()),
        evidence={
            "instance_id": status["instance_id"],
            "authentication_authority": "workos",
            "local_password_created": False,
        },
    ))
    return {
        "schema": FIRST_LOGIN_RESULT_SCHEMA,
        "ok": True,
        "phase": "ready",
        "public_origin": public_origin,
        "cockpit_url": public_origin + "/cockpit",
        "instance_root": str(instance_root),
        "resumed": False,
    }


def complete_first_login(
    *,
    official_home: str,
    instance_name: str = "My private brain",
    claim_timeout: int = 900,
    bootstrap_root: Path = DEFAULT_BOOTSTRAP_ROOT,
    instance_root: Path = DEFAULT_INSTANCE_ROOT,
    release_root: Path = DEFAULT_RELEASE_ROOT,
    launcher: Path = DEFAULT_LAUNCHER,
    systemctl: Path = DEFAULT_SYSTEMCTL,
    runner: Runner = _run,
    clock: Clock = _utc_now,
    metadata_reader: Callable[[], str] = discover_public_ipv4,
    ingress_preparer: Callable[..., tuple[dict[str, Any], Path]] = prepare_host_ingress,
    status_reader: StatusReader = instance_status,
    ready_observer: Callable[..., dict[str, Any]] = observe_ready_ingress,
    pairing_reader: Callable[[Path], dict[str, Any]] = pairing_review,
    apply: bool = False,
) -> dict[str, Any]:
    """Serialize and resume the one interactive setup session for this Droplet."""
    if apply is not True:
        raise DigitalOceanFirstLoginError("DigitalOcean first login requires apply")
    with _first_login_lock(bootstrap_root):
        return _complete_first_login_locked(
            official_home=official_home,
            instance_name=instance_name,
            claim_timeout=claim_timeout,
            bootstrap_root=bootstrap_root,
            instance_root=instance_root,
            release_root=release_root,
            launcher=launcher,
            systemctl=systemctl,
            runner=runner,
            clock=clock,
            metadata_reader=metadata_reader,
            ingress_preparer=ingress_preparer,
            status_reader=status_reader,
            ready_observer=ready_observer,
            pairing_reader=pairing_reader,
            apply=apply,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--official-home")
    parser.add_argument("--instance-name", default="My private brain")
    parser.add_argument("--claim-timeout", type=int, default=900)
    parser.add_argument("--renew-lineage", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        parser.error("DigitalOcean first login must run as root on the dedicated Droplet")
    try:
        if args.renew_lineage is not None:
            if args.plan or args.apply or args.official_home is not None:
                parser.error("--renew-lineage cannot be combined with first-login options")
            document = renew_ingress_material(args.renew_lineage)
        else:
            if args.official_home is None:
                parser.error("--official-home is required")
            document = (
                first_login_plan(
                    official_home=args.official_home,
                )
                if args.plan
                else complete_first_login(
                    official_home=args.official_home,
                    instance_name=args.instance_name,
                    claim_timeout=args.claim_timeout,
                    apply=args.apply,
                )
            )
    except (DigitalOceanFirstLoginError, RuntimeError, ValueError) as error:
        print(json.dumps({
            "schema": FIRST_LOGIN_RESULT_SCHEMA,
            "ok": False,
            "phase": "failed",
            "reason": str(error),
            "retry": "re-run-the-same-first-login-command",
        }, indent=2, sort_keys=True))
        return 1
    print(json.dumps(document, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
