"""Owned instance layout and atomic release pointers."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from deployment import portable
from deployment.model import TARGETS
from deployment.release import Release, load_release
from deployment.signature import SIGNATURE_FILE
from deployment.timestamps import validate_utc_timestamp

LAYOUT_SCHEMA = "contextoctopus.instance-layout/1"
LAYOUT_VERSION = 1
DIRECTORIES = ("config", "data", "releases", "backups", "state")
_INSTANCE_ID = re.compile(r"[0-9a-f]{32}")
_RELEASE_ID = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?-[0-9a-f]{12}")
_RECEIPT_NAME = re.compile(r"[a-z0-9][a-z0-9.-]{0,95}\.json")
#: An app-bundled (native) Instance has no staged release slots: its runtime
#: version is the installed application's version, recorded here.
NATIVE_RUNTIME_FILE = "native-runtime.json"
NATIVE_RUNTIME_SCHEMA = "contextoctopus.native-runtime/1"


class InstanceError(RuntimeError):
    """The requested instance mutation does not own a safe target."""


@contextmanager
def maintenance_lock(root: Path) -> Iterator[None]:
    """Serialize lifecycle mutations without trusting a PID file."""
    _real_private_directory(root)
    state = root / "state"
    _real_private_directory(state)
    _load_marker(state / "instance.json")
    path = state / "maintenance.lock"
    try:
        descriptor = os.open(path, portable.no_follow(os.O_RDWR | os.O_CREAT), 0o600)
    except OSError as error:
        raise InstanceError("maintenance lock cannot be opened") from error
    try:
        info = os.fstat(descriptor)
        _require(portable.private_file(info), "maintenance lock ownership or mode is invalid")
        try:
            portable.try_lock(descriptor)
        except portable.LockBusy as error:
            raise InstanceError("another lifecycle operation is active") from error
        try:
            yield
        finally:
            portable.unlock(descriptor)
    finally:
        os.close(descriptor)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise InstanceError(message)


def _real_private_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise InstanceError("instance directory is missing") from error
    _require(stat.S_ISDIR(info.st_mode), "instance path must be a real directory")
    _require(portable.owned_directory(info), "instance path must be owned by the current user")
    _require(portable.private_directory(info), "instance path mode must be 0700")


def _safe_parent_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise InstanceError("instance parent is missing") from error
    _require(stat.S_ISDIR(info.st_mode), "instance parent must be a real directory")
    _require(portable.owned_directory(info), "instance parent must be owned by the current user")
    _require(portable.safe_parent(info), "instance parent must not be group/world writable")


def _write_exclusive_json(path: Path, document: dict[str, Any]) -> None:
    payload = (json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    flags = portable.no_follow(os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    try:
        descriptor = os.open(path, flags, 0o600)
    except OSError as error:
        raise InstanceError("instance state already exists or cannot be created") from error
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)
    portable.restrict(path, 0o600)


def _load_marker(path: Path) -> dict[str, Any]:
    try:
        info = path.lstat()
        _require(portable.private_file(info), "invalid instance marker ownership or mode")
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InstanceError("instance marker is unreadable") from error
    _require(
        isinstance(document, dict)
        and set(document) == {
            "schema", "layout_version", "instance_id", "target", "created_at",
        }
        and document.get("schema") == LAYOUT_SCHEMA
        and document.get("layout_version") == LAYOUT_VERSION,
        "invalid instance marker",
    )
    return document


def initialize_instance(
    root: Path,
    *,
    target: str,
    instance_id: str,
    created_at: str,
    apply: bool = False,
) -> dict[str, Any]:
    """Create or reconcile the closed layout; never delete unknown material."""
    _require(apply is True, "instance initialization requires apply")
    _require(root.is_absolute() and root != Path("/"), "instance root must be absolute and non-root")
    _require(target in TARGETS, "unknown deployment target")
    _require(bool(_INSTANCE_ID.fullmatch(instance_id)), "invalid instance ID")
    try:
        validate_utc_timestamp(created_at, "created_at")
    except ValueError as error:
        raise InstanceError("UTC RFC3339 created_at is required") from error

    if root.exists():
        _real_private_directory(root)
    else:
        parent = root.parent
        if not parent.exists():
            _safe_parent_directory(parent.parent)
            try:
                parent.mkdir(mode=0o700)
            except OSError as error:
                raise InstanceError("instance parent cannot be created") from error
        _safe_parent_directory(parent)
        try:
            root.mkdir(mode=0o700)
        except OSError as error:
            raise InstanceError("instance root cannot be created") from error
        _real_private_directory(root)

    marker = root / "state" / "instance.json"
    if marker.exists() or marker.is_symlink():
        document = _load_marker(marker)
        _require(document["instance_id"] == instance_id, "instance ID does not match existing owner")
        _require(document["target"] == target, "deployment target does not match existing owner")
        for name in DIRECTORIES:
            _real_private_directory(root / name)
        return {**document, "reconciled": True}

    allowed = set(DIRECTORIES)
    unknown = sorted(path.name for path in root.iterdir() if path.name not in allowed)
    _require(not unknown, "unowned material exists in instance root")
    for name in DIRECTORIES:
        path = root / name
        if path.exists() or path.is_symlink():
            _real_private_directory(path)
        else:
            path.mkdir(mode=0o700)
            _real_private_directory(path)

    document = {
        "schema": LAYOUT_SCHEMA,
        "layout_version": LAYOUT_VERSION,
        "instance_id": instance_id,
        "target": target,
        "created_at": created_at,
    }
    _write_exclusive_json(marker, document)
    portable.fsync_directory(root / "state")
    portable.fsync_directory(root)
    return {**document, "reconciled": False}


def _release_pointer(releases: Path, name: str) -> str | None:
    pointer = releases / name
    if not pointer.exists() and not pointer.is_symlink():
        return None
    _require(pointer.is_symlink(), f"{name} release pointer must be a symlink")
    value = os.readlink(pointer)
    _require(bool(_RELEASE_ID.fullmatch(value)), f"{name} release pointer is unsafe")
    _real_private_directory(releases / value)
    return value


def switch_release(root: Path, release_id: str, *, apply: bool = False) -> dict[str, Any]:
    """Atomically switch current; retain the former current as previous."""
    _require(apply is True, "release switch requires apply")
    _real_private_directory(root)
    _load_marker(root / "state" / "instance.json")
    releases = root / "releases"
    _real_private_directory(releases)
    _require(bool(_RELEASE_ID.fullmatch(release_id)), "invalid release ID")
    _real_private_directory(releases / release_id)
    current = _release_pointer(releases, "current")
    previous = _release_pointer(releases, "previous")
    if current == release_id:
        return {"current": current, "previous": previous, "changed": False}

    nonce = os.urandom(8).hex()
    pending_current = releases / f".current-{nonce}"
    pending_previous = releases / f".previous-{nonce}"
    restore_previous = releases / f".restore-previous-{nonce}"
    previous_replaced = False
    current_replaced = False
    try:
        os.symlink(release_id, pending_current)
        if current is not None:
            os.symlink(current, pending_previous)
            os.replace(pending_previous, releases / "previous")
            previous_replaced = True
        os.replace(pending_current, releases / "current")
        current_replaced = True
    except OSError as error:
        if previous_replaced and not current_replaced:
            try:
                if previous is None:
                    (releases / "previous").unlink()
                else:
                    os.symlink(previous, restore_previous)
                    os.replace(restore_previous, releases / "previous")
            except OSError as recovery_error:
                raise InstanceError(
                    "release pointer switch failed and previous pointer recovery failed",
                ) from recovery_error
        raise InstanceError("release pointer switch failed") from error
    finally:
        for path in (pending_current, pending_previous, restore_previous):
            try:
                path.unlink()
            except FileNotFoundError:
                pass
    try:
        descriptor = os.open(releases, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as error:
        raise InstanceError("release pointer directory sync failed") from error
    return {"current": release_id, "previous": current, "changed": True}


def rollback_release(root: Path, *, apply: bool = False) -> dict[str, Any]:
    """Swap current and previous; caller must already prove data compatibility."""
    _require(apply is True, "release rollback requires apply")
    releases = root / "releases"
    current = _release_pointer(releases, "current")
    previous = _release_pointer(releases, "previous")
    if current is None or previous is None:
        raise InstanceError("current and previous releases are required")
    switched = switch_release(root, previous, apply=True)
    _require(switched["previous"] == current, "rollback release pointers changed unexpectedly")
    return {**switched, "rollback": True}


def inspect_instance(root: Path) -> dict[str, Any]:
    """Read the owned identity and release pointers without exposing config."""
    _real_private_directory(root)
    marker = _load_marker(root / "state" / "instance.json")
    releases = root / "releases"
    _real_private_directory(releases)
    current = _release_pointer(releases, "current")
    previous = _release_pointer(releases, "previous")
    native = native_runtime_version(root)
    if native is not None:
        _require(current is None and previous is None,
                 "a native Instance cannot also carry staged releases")
        current = native
    return {
        **marker,
        "root": str(root),
        "current_release_id": current,
        "previous_release_id": previous,
        "native": native is not None,
    }


def set_native_target(root: Path, target: str) -> None:
    """Record the placement of a native Instance (local ↔ server).

    A native Instance is the same product wherever it runs; restoring a local
    backup on a server, or giving a server a public address, only changes this
    placement label.  Container-era Instances never change target.
    """
    _require(target in TARGETS, "unknown deployment target")
    _real_private_directory(root)
    marker = root / "state" / "instance.json"
    document = _load_marker(marker)
    _require(native_runtime_version(root) is not None, "only a native Instance changes placement")
    if document["target"] == target:
        return
    temporary = marker.parent / f".{marker.name}.{os.urandom(8).hex()}"
    _write_exclusive_json(temporary, {**document, "target": target})
    try:
        os.replace(temporary, marker)
    finally:
        if temporary.exists():
            temporary.unlink()
    portable.fsync_directory(marker.parent)


def native_runtime_version(root: Path) -> str | None:
    """Return the app-bundled runtime version of a native Instance, if any."""
    path = root / "state" / NATIVE_RUNTIME_FILE
    if not path.exists() and not path.is_symlink():
        return None
    try:
        info = path.lstat()
        _require(portable.private_file(info), "native runtime marker ownership or mode is invalid")
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InstanceError("native runtime marker is unreadable") from error
    _require(
        isinstance(document, dict)
        and set(document) == {"schema", "release_id"}
        and document.get("schema") == NATIVE_RUNTIME_SCHEMA
        and isinstance(document.get("release_id"), str)
        and bool(_RELEASE_ID.fullmatch(document["release_id"])),
        "invalid native runtime marker",
    )
    return document["release_id"]


def record_native_runtime(root: Path, release_id: str) -> None:
    """Atomically record the installed application's runtime version."""
    _require(bool(_RELEASE_ID.fullmatch(release_id)), "invalid native release ID")
    _real_private_directory(root)
    _load_marker(root / "state" / "instance.json")
    path = root / "state" / NATIVE_RUNTIME_FILE
    if native_runtime_version(root) == release_id:
        return
    temporary = path.parent / f".{path.name}.{os.urandom(8).hex()}"
    _write_exclusive_json(temporary, {"schema": NATIVE_RUNTIME_SCHEMA, "release_id": release_id})
    try:
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()
    portable.fsync_directory(path.parent)


def stage_release(root: Path, release: Release, *, apply: bool = False) -> Path:
    """Copy only validated release material into its immutable instance slot."""
    _require(apply is True, "release staging requires apply")
    _real_private_directory(root)
    _load_marker(root / "state" / "instance.json")
    releases = root / "releases"
    _real_private_directory(releases)
    destination = releases / release.release_id
    if destination.exists() or destination.is_symlink():
        _real_private_directory(destination)
        staged = load_release(destination)
        _require(
            staged.manifest_sha256 == release.manifest_sha256,
            "staged release identity conflicts with requested release",
        )
        return destination

    try:
        destination.mkdir(mode=0o700)
    except OSError as error:
        raise InstanceError("release destination cannot be created") from error
    sources = {
        Path("release.json"): release.root / "release.json",
        Path(SIGNATURE_FILE): release.root / SIGNATURE_FILE,
        release.compose_path.relative_to(release.root): release.compose_path,
        release.config_schema_path.relative_to(release.root): release.config_schema_path,
    }
    try:
        for relative, source in sources.items():
            target = destination / relative
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copyfile(source, target, follow_symlinks=False)
            os.chmod(target, 0o400, follow_symlinks=False)
        staged = load_release(destination)
        _require(
            staged.manifest_sha256 == release.manifest_sha256,
            "staged release differs from verified release",
        )
        descriptor = os.open(destination, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except (OSError, ValueError) as error:
        raise InstanceError("release staging failed; partial directory retained") from error
    return destination


def write_receipt(
    root: Path,
    name: str,
    document: dict[str, Any],
    *,
    apply: bool = False,
) -> Path:
    """Persist one non-secret lifecycle receipt without overwriting evidence."""
    _require(apply is True, "receipt write requires apply")
    _require(bool(_RECEIPT_NAME.fullmatch(name)), "invalid receipt name")
    _real_private_directory(root)
    _load_marker(root / "state" / "instance.json")
    receipts = root / "state" / "receipts"
    if receipts.exists() or receipts.is_symlink():
        _real_private_directory(receipts)
    else:
        receipts.mkdir(mode=0o700)
        _real_private_directory(receipts)
    target = receipts / name
    expected = json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if target.exists() or target.is_symlink():
        try:
            info = target.lstat()
            existing = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise InstanceError("existing receipt is unreadable") from error
        _require(portable.private_file(info), "existing receipt ownership or mode is invalid")
        _require(existing == expected, "existing receipt conflicts with requested evidence")
        return target
    _write_exclusive_json(target, document)
    portable.fsync_directory(receipts)
    return target


def require_receipt_absent(root: Path, name: str) -> None:
    """Reject an operation-ID replay before any lifecycle side effect."""
    _require(bool(_RECEIPT_NAME.fullmatch(name)), "invalid receipt name")
    _real_private_directory(root)
    _load_marker(root / "state" / "instance.json")
    receipts = root / "state" / "receipts"
    if not receipts.exists() and not receipts.is_symlink():
        return
    _real_private_directory(receipts)
    target = receipts / name
    _require(
        not target.exists() and not target.is_symlink(),
        "lifecycle receipt already exists",
    )
