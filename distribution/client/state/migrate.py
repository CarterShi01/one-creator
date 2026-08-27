#!/usr/bin/env python3
"""Idempotently adopt legacy Client state paths into `~/.oc/client/`."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .layout import ClientLayout, atomic_private_write


def _tree_digest(path: Path) -> str:
    rows = []
    if path.is_file() and not path.is_symlink():
        rows.append((path.name, path.stat().st_size))
    elif path.exists():
        for item in sorted(path.rglob("*")):
            if item.is_file() and not item.is_symlink():
                rows.append((item.relative_to(path).as_posix(), item.stat().st_size))
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def _harden_tree(path: Path) -> None:
    """Legacy state becomes Client-private without following symlinks."""

    if path.is_symlink():
        raise RuntimeError(f"legacy Client state may not be a symlink: {path}")
    if path.is_file():
        os.chmod(path, 0o600)
        return
    os.chmod(path, 0o700)
    for item in path.rglob("*"):
        if item.is_symlink():
            raise RuntimeError(f"legacy Client state may not contain a symlink: {item}")
        os.chmod(item, 0o700 if item.is_dir() else 0o600)


def _contains_symlink(path: Path) -> bool:
    if path.is_symlink():
        return True
    return path.is_dir() and any(item.is_symlink() for item in path.rglob("*"))


def migrate(layout: ClientLayout | None = None, *, legacy_root: str | Path | None = None) -> dict:
    target = (layout or ClientLayout.resolve()).ensure()
    old_root = Path(legacy_root).expanduser().resolve() if legacy_root else Path.home() / ".oc"
    receipt_path = target.migration_receipts / "client-layout-v1.json"
    try:
        return json.loads(receipt_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass
    moved, retained = [], []
    mappings = (
        (old_root / "activity", target.root / "components" / "activity"),
    )
    for old, new in mappings:
        if _contains_symlink(old):
            retained.append({"legacy": str(old), "reason": "unsafe-symlink",
                             "legacy_digest": _tree_digest(old)})
            continue
        if not old.exists():
            continue
        if new.exists():
            retained.append({"legacy": str(old), "reason": "target-exists",
                             "legacy_digest": _tree_digest(old)})
            continue
        new.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.replace(old, new)
        _harden_tree(new)
        moved.append({"from": str(old), "to": str(new), "digest": _tree_digest(new)})

    old_ledgers = old_root / "installations"
    new_ledgers = target.root / "installations"
    if old_ledgers.is_symlink():
        retained.append({"legacy": str(old_ledgers), "reason": "unsafe-symlink",
                         "legacy_digest": _tree_digest(old_ledgers)})
    elif old_ledgers.is_dir() and old_ledgers.resolve() != new_ledgers.resolve():
        new_ledgers.mkdir(mode=0o700, parents=True, exist_ok=True)
        for item in sorted(old_ledgers.iterdir()):
            destination = new_ledgers / item.name
            if _contains_symlink(item):
                retained.append({"legacy": str(item), "reason": "unsafe-symlink",
                                 "legacy_digest": _tree_digest(item)})
                continue
            if destination.exists():
                retained.append({"legacy": str(item), "reason": "target-exists",
                                 "legacy_digest": _tree_digest(item)})
                continue
            os.replace(item, destination)
            _harden_tree(destination)
            moved.append({"from": str(item), "to": str(destination),
                          "digest": _tree_digest(destination)})
        try:
            old_ledgers.rmdir()
        except OSError:
            pass
    receipt = {
        "schema": "oc.client-state-migration/1", "migration": "client-layout-v1",
        "moved": moved, "retained": retained,
        "applied_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    atomic_private_write(receipt_path, (json.dumps(receipt, ensure_ascii=False,
                                                   sort_keys=True) + "\n").encode())
    return receipt


def migrate_distribution_v3(layout: ClientLayout | None = None) -> dict:
    """Seed canonical credentials and desired state without deleting v2 data."""
    target = (layout or ClientLayout.resolve()).ensure()
    receipt_path = target.migration_receipts / "distribution-v3.json"
    try:
        return json.loads(receipt_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass
    credentials = target.root / "credentials"
    migrated, retained = [], []
    mappings = (
        (credentials / "cc-token", credentials / "hands" / "claude-code"),
        (credentials / "codex-token", credentials / "hands" / "codex"),
        (credentials / "hermes-token", credentials / "hands" / "hermes"),
    )
    for old, new in mappings:
        if not old.is_file() or old.is_symlink() or new.exists():
            continue
        atomic_private_write(new, old.read_bytes())
        migrated.append({"from": old.name, "to": str(new.relative_to(target.root)),
                         "digest": hashlib.sha256(new.read_bytes()).hexdigest()})
    targets_path = target.root / "targets.json"
    try:
        targets = [item for item in json.loads(targets_path.read_text())
                   if item in {"claude-code", "codex", "hermes"}]
    except (FileNotFoundError, ValueError):
        targets = [item for item in ("claude-code", "codex", "hermes")
                   if (target.root / "installations" / item / "user.json").is_file()]
        if targets:
            atomic_private_write(targets_path, (json.dumps(targets) + "\n").encode())
    desired_path = target.root / "desired.json"
    if not desired_path.exists():
        desired = {"schema": "oc.client-desired-state/1", "components": {
            "activity": "present", "runner": "present",
        }}
        atomic_private_write(desired_path, (json.dumps(desired, indent=2,
                                                       sort_keys=True) + "\n").encode())
        migrated.append({"to": "desired.json", "digest": hashlib.sha256(
            desired_path.read_bytes()).hexdigest()})
    for name in ("access-token", "account-session"):
        path = credentials / name
        if path.exists():
            retained.append({"path": str(path.relative_to(target.root)),
                             "reason": "legacy-fallback-awaiting-online-repair"})
    receipt = {
        "schema": "oc.client-state-migration/1", "migration": "distribution-v3",
        "migrated": migrated, "retained": retained, "targets": targets,
        "applied_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    atomic_private_write(receipt_path, (json.dumps(receipt, ensure_ascii=False,
                                                   sort_keys=True) + "\n").encode())
    return receipt


def main() -> int:
    print(json.dumps({"layout": migrate(), "distribution": migrate_distribution_v3()},
                     ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["migrate", "migrate_distribution_v3"]
