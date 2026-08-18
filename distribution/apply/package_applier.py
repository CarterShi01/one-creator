#!/usr/bin/env python3
"""Repo-less two-phase owned-file applier shipped in every Distribution package.

``prepare`` verifies and stages the whole package, records a durable rollback
receipt, then atomically replaces owned files.  The caller performs target-native
validation/registration and calls ``commit`` only after it succeeds.  ``rollback``
restores the exact previous owned tree.  ``all`` is the offline/no-native shortcut.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


HERE = Path(__file__).resolve().parent


def sha(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    os.replace(temp, path)


def read_json(path: Path, default=None):
    return json.loads(path.read_text()) if path.is_file() else default


def pending_path(state: Path) -> Path:
    return state.with_name(state.name + ".pending.json")


def healthy(state: dict, root: Path) -> bool:
    return all((root / item["path"]).is_file()
               and sha((root / item["path"]).read_bytes()) == item["digest"]
               and stat.S_IMODE((root / item["path"]).stat().st_mode)
               == int(item.get("mode", 0o644))
               for item in state.get("owned_files", []))


def _safe_rel(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise RuntimeError(f"unsafe package path: {value}")
    return path.as_posix()


def prepare(root: Path, state: Path, fail_after: int | None = None) -> str:
    root = root.resolve(); state = state.resolve(); pending = pending_path(state)
    manifest = read_json(HERE / "package.json", {})
    previous = read_json(state, {})
    if pending.is_file():
        receipt = read_json(pending, {})
        if receipt.get("release_digest") == manifest.get("release_digest"):
            return "prepared"
        raise RuntimeError(f"unfinished different release exists: {pending}")
    if previous.get("release_digest") == manifest.get("release_digest") and healthy(previous, root):
        return "noop"

    records = list(manifest.get("files") or [])
    for item in records:
        item["path"] = _safe_rel(item["path"])
    desired = {item["path"] for item in records}
    previous_owned = {item["path"] for item in previous.get("owned_files", [])}
    conflicts = sorted(path for path in desired
                       if (root / path).exists() and path not in previous_owned)
    if conflicts:
        raise RuntimeError(f"refuse to overwrite unowned files: {conflicts}")

    state.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="oc-stage-", dir=str(state.parent)))
    backup = Path(tempfile.mkdtemp(prefix="oc-backup-", dir=str(state.parent)))
    replaced = sorted(desired)
    stale = sorted(previous_owned - desired)
    absent = []
    try:
        for item in records:
            source = HERE / "payload" / item["path"]
            if not source.is_file() or sha(source.read_bytes()) != item["digest"]:
                raise RuntimeError(f"payload digest mismatch: {item['path']}")
            destination = stage / item["path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            destination.chmod(int(item.get("mode", 0o644)))
        for rel in [*replaced, *stale]:
            source = root / rel
            if source.is_file():
                destination = backup / rel
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
            else:
                absent.append(rel)
        desired_state = {
            "schema": "oc.installed-state/1", "target": manifest["target"],
            "scope": "user", "release_digest": manifest["release_digest"],
            "adapter_version": 2, "profiles": manifest["profiles"],
            "owned_files": records, "mcp_servers": manifest["mcp_servers"],
            # Baked in so removal needs the ledger and nothing else: no repo, no
            # brain, no network. See apply/uninstall.py.
            "runtime_paths": manifest.get("runtime_paths", []),
            "applied_at": datetime.now(timezone.utc).isoformat(),
            "native_status": "validated",
        }
        receipt = {
            "schema": "oc.install-pending/1", "root": str(root),
            "state": str(state), "release_digest": manifest["release_digest"],
            "backup": str(backup), "replaced": replaced, "stale": stale,
            "absent": absent, "desired_state": desired_state,
        }
        atomic_json(pending, receipt)  # durable recovery point before target mutation
        for index, item in enumerate(records, 1):
            destination = root / item["path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / item["path"], destination)
            if fail_after is not None and index >= fail_after:
                raise RuntimeError("injected apply failure")
        for rel in stale:
            target = root / rel
            if target.is_file():
                target.unlink()
        return "prepared"
    except Exception:
        if pending.is_file():
            rollback(root, state)
        else:
            shutil.rmtree(backup, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def _receipt(root: Path, state: Path) -> tuple[Path, dict]:
    pending = pending_path(state.resolve())
    receipt = read_json(pending)
    if not isinstance(receipt, dict):
        raise RuntimeError(f"no pending install: {pending}")
    if Path(receipt.get("root", "")).resolve() != root.resolve():
        raise RuntimeError("pending receipt root mismatch")
    return pending, receipt


def commit(root: Path, state: Path) -> str:
    pending, receipt = _receipt(root, state)
    desired = receipt["desired_state"]
    if not healthy(desired, root.resolve()):
        raise RuntimeError("cannot commit unhealthy prepared tree")
    atomic_json(state.resolve(), desired)
    _leave_remover(state.resolve())
    _discard_backup(receipt, state.resolve())
    pending.unlink()
    return "applied"


def rollback(root: Path, state: Path) -> str:
    pending, receipt = _receipt(root, state)
    backup = Path(receipt["backup"]).resolve()
    for rel in reversed(receipt.get("replaced", [])):
        destination = root.resolve() / rel
        old = backup / rel
        if old.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(old, destination)
        elif destination.is_file():
            destination.unlink()
    for rel in receipt.get("stale", []):
        old = backup / rel
        destination = root.resolve() / rel
        if old.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(old, destination)
    _discard_backup(receipt, state.resolve())
    pending.unlink()
    return "rolled-back"


def _leave_remover(state: Path) -> None:
    """An installation that cannot be removed offline is not fully installed."""
    source = HERE / "uninstall.py"
    if source.is_file():
        destination = state.parent / "uninstall.py"
        shutil.copy2(source, destination)
        destination.chmod(0o755)


def _discard_backup(receipt: dict, state: Path) -> None:
    backup = Path(receipt["backup"]).resolve()
    if backup.parent != state.parent.resolve() or not backup.name.startswith("oc-backup-"):
        raise RuntimeError(f"unsafe backup path in receipt: {backup}")
    shutil.rmtree(backup, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--phase", choices=("prepare", "commit", "rollback", "all"),
                        default="all")
    parser.add_argument("--fail-after", type=int)
    args = parser.parse_args()
    root, state = Path(args.root), Path(args.state)
    if args.phase == "prepare":
        result = prepare(root, state, args.fail_after)
    elif args.phase == "commit":
        result = commit(root, state)
    elif args.phase == "rollback":
        result = rollback(root, state)
    else:
        result = prepare(root, state, args.fail_after)
        if result == "prepared":
            try:
                result = commit(root, state)
            except Exception:
                rollback(root, state)
                raise
    print(result)


if __name__ == "__main__":
    main()
