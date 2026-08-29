"""OC Client managed-unit lifecycle ledger.

The release applier owns payload files.  This module extends that same ledger to
native integrations (service units, tasks, registrations) and provides the one
safe removal path used by optional/default-provisioned machine units.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .state.layout import atomic_private_write


def _digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != "oc.installed-state/1":
        raise ValueError(f"unsupported managed-unit ledger: {path}")
    return value


def _write(path: Path, value: dict) -> None:
    atomic_private_write(
        path,
        (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(),
    )


def record(
    state: str | Path,
    *,
    activation: str | None = None,
    integrations: list[tuple[str, str | Path]] = (),
    runtime_paths: list[str] = (),
) -> dict:
    selected = Path(state).expanduser().resolve()
    value = _read(selected)
    existing = {
        (str(row.get("kind")), str(row.get("path"))): dict(row)
        for row in value.get("integrations") or ()
    }
    for kind, raw_path in integrations:
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"managed-unit integration is not a regular file: {path}")
        existing[(kind, str(path))] = {
            "kind": kind,
            "path": str(path),
            "digest": _digest(path),
        }
    value["integrations"] = [existing[key] for key in sorted(existing)]
    runtime = set(str(item) for item in value.get("runtime_paths") or ())
    for raw in runtime_paths:
        relative = Path(raw)
        if relative.is_absolute() or not relative.parts or ".." in relative.parts:
            raise ValueError(f"unsafe managed-unit runtime path: {raw}")
        runtime.add(relative.as_posix())
    value["runtime_paths"] = sorted(runtime)
    if activation is not None:
        if activation not in {"enabled", "disabled"}:
            raise ValueError("managed-unit activation must be enabled or disabled")
        value["activation"] = activation
    _write(selected, value)
    return value


def remove(root: str | Path, state: str | Path) -> dict:
    selected, component_root = Path(state).expanduser().resolve(), Path(root).expanduser().resolve()
    value = _read(selected)
    removed: list[str] = []
    preserved: list[dict] = []

    for row in value.get("integrations") or ():
        path = Path(str(row.get("path") or "")).expanduser().resolve()
        _remove_owned(path, str(row.get("digest") or ""), removed, preserved)

    config = Path(str(value.get("config") or "")).expanduser()
    if value.get("config_created") and value.get("config_digest"):
        _remove_owned(config.resolve(), str(value["config_digest"]), removed, preserved)

    for raw in value.get("runtime_paths") or ():
        relative = Path(str(raw))
        if relative.is_absolute() or not relative.parts or ".." in relative.parts:
            preserved.append({"path": str(relative), "reason": "unsafe-runtime-path"})
            continue
        path = (component_root / relative).resolve()
        try:
            path.relative_to(component_root)
        except ValueError:
            preserved.append({"path": str(path), "reason": "outside-component-root"})
            continue
        _remove_runtime(path, removed, preserved)

    for row in reversed(value.get("owned_files") or []):
        relative = Path(str(row.get("path") or ""))
        if relative.is_absolute() or ".." in relative.parts:
            preserved.append({"path": str(relative), "reason": "unsafe-ledger-path"})
            continue
        path = (component_root / relative).resolve()
        try:
            path.relative_to(component_root)
        except ValueError:
            preserved.append({"path": str(path), "reason": "outside-component-root"})
            continue
        _remove_owned(path, str(row.get("digest") or ""), removed, preserved)

    # Python may have compiled an owned source before newer launchers began
    # setting PYTHONDONTWRITEBYTECODE. Those cache files are deterministic
    # derivatives, not user content; remove only names derived from ledger-owned
    # .py paths and never follow links.
    for row in value.get("owned_files") or []:
        relative = Path(str(row.get("path") or ""))
        if relative.suffix != ".py" or relative.is_absolute() or ".." in relative.parts:
            continue
        cache = component_root / relative.parent / "__pycache__"
        if not cache.is_dir() or cache.is_symlink():
            continue
        for compiled in cache.glob(relative.stem + ".*.pyc"):
            if compiled.is_file() and not compiled.is_symlink():
                compiled.unlink()
                removed.append(str(compiled))

    _prune_empty(component_root)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archived = selected.with_name(f"{selected.name}.removed-{stamp}")
    result = {
        **value,
        "activation": "removed",
        "removed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "removal": {"removed": removed, "preserved": preserved},
    }
    _write(archived, result)
    selected.unlink()
    return {"ok": not preserved, "archive": str(archived), **result["removal"]}


def _remove_owned(path: Path, expected: str, removed: list[str], preserved: list[dict]) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or not path.is_file():
        preserved.append({"path": str(path), "reason": "not-regular-file"})
        return
    if expected and _digest(path) != expected:
        preserved.append({"path": str(path), "reason": "modified"})
        return
    path.unlink()
    removed.append(str(path))


def _prune_empty(root: Path) -> None:
    if not root.is_dir() or root.is_symlink():
        return
    for directory in sorted((path for path in root.rglob("*") if path.is_dir()),
                            key=lambda path: len(path.parts), reverse=True):
        try:
            directory.rmdir()
        except OSError:
            pass
    try:
        root.rmdir()
    except OSError:
        pass


def _remove_runtime(path: Path, removed: list[str], preserved: list[dict]) -> None:
    if path.is_symlink():
        path.unlink(); removed.append(str(path)); return
    if path.is_file():
        path.unlink(); removed.append(str(path)); return
    if not path.exists():
        return
    if not path.is_dir():
        preserved.append({"path": str(path), "reason": "unsupported-runtime-type"})
        return
    for item in sorted(path.rglob("*"), key=lambda value: len(value.parts), reverse=True):
        if item.is_symlink() or item.is_file():
            item.unlink(); removed.append(str(item))
        elif item.is_dir():
            item.rmdir()
    path.rmdir(); removed.append(str(path))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oc managed-unit")
    sub = parser.add_subparsers(dest="command", required=True)
    note = sub.add_parser("record")
    note.add_argument("--state", required=True)
    note.add_argument("--activation", choices=("enabled", "disabled"))
    note.add_argument("--service", action="append", default=[])
    note.add_argument("--runtime", action="append", default=[])
    drop = sub.add_parser("remove")
    drop.add_argument("--state", required=True)
    drop.add_argument("--root", required=True)
    args = parser.parse_args(argv)
    if args.command == "record":
        result = record(args.state, activation=args.activation,
                        integrations=[("service", path) for path in args.service],
                        runtime_paths=args.runtime)
    else:
        result = remove(args.root, args.state)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("ok", True) else 2


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["record", "remove"]
