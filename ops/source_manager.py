#!/usr/bin/env python3
"""Prepare exact upstream sources selected by an Operations environment.

Tracked source locks are the authority. Clean checkouts live under ``vendor/``;
tracked patches are applied to immutable, content-addressed build sources under
``.gen/build-sources`` so deployment never mutates a checkout in place.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml


ROOT = Path(__file__).resolve().parents[1]
ENVIRONMENTS = ROOT / "ops" / "environments"
BUILD_ROOT = ROOT / ".gen" / "build-sources"
COMMIT = re.compile(r"[0-9a-f]{40}")


class SourceError(RuntimeError):
    pass


@dataclass(frozen=True)
class SourceLock:
    id: str
    repository: str
    commit: str
    checkout: Path
    patches: tuple[Path, ...]
    source_file: Path

    @property
    def materialization_key(self) -> str:
        payload = {
            "id": self.id,
            "repository": self.repository,
            "commit": self.commit,
            "patches": [
                {
                    "path": str(path.relative_to(ROOT)),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
                for path in self.patches
            ],
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    @property
    def build_path(self) -> Path:
        if not self.patches:
            return self.checkout
        return BUILD_ROOT / f"{self.id}-{self.materialization_key[:16]}"


def _inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _run(*args: str, cwd: Path | None = None) -> str:
    done = subprocess.run(
        list(args), cwd=cwd, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _normalize_repository(value: str) -> str:
    return value.removesuffix(".git").rstrip("/").lower()


def load_locks(environment: str) -> list[SourceLock]:
    environment_file = ENVIRONMENTS / f"{environment}.yaml"
    if not environment_file.is_file():
        raise SourceError(f"unknown environment: {environment}")
    selection = yaml.safe_load(environment_file.read_text(encoding="utf-8")) or {}
    raw_locks = selection.get("source_locks") or []
    if not raw_locks:
        raise SourceError(f"environment {environment} has no source_locks")

    locks: list[SourceLock] = []
    seen_ids: set[str] = set()
    seen_checkouts: set[Path] = set()
    for relative in raw_locks:
        source_file = ROOT / str(relative)
        if not _inside(ROOT, source_file) or not source_file.is_file():
            raise SourceError(f"invalid source lock path: {relative}")
        payload = yaml.safe_load(source_file.read_text(encoding="utf-8")) or {}
        if payload.get("schema_version") != 1:
            raise SourceError(f"unsupported source lock schema: {relative}")
        source_id = str(payload.get("id") or "")
        repository = str(payload.get("repository") or "")
        commit = str(payload.get("commit") or "")
        checkout = ROOT / str(payload.get("checkout") or "")
        if not source_id or source_id in seen_ids:
            raise SourceError(f"missing or duplicate source id: {source_id!r}")
        if not repository.startswith(("https://", "ssh://", "git@")):
            raise SourceError(f"source {source_id} has unsupported repository URL")
        if not COMMIT.fullmatch(commit):
            raise SourceError(f"source {source_id} must pin a full 40-character commit")
        if not _inside(ROOT / "vendor", checkout):
            raise SourceError(f"source {source_id} checkout must live under vendor/")
        if checkout in seen_checkouts:
            raise SourceError(f"duplicate source checkout: {checkout}")
        patches: list[Path] = []
        for patch in payload.get("patches") or []:
            path = ROOT / str(patch)
            if not _inside(ROOT, path) or not path.is_file():
                raise SourceError(f"source {source_id} has missing patch: {patch}")
            patches.append(path)
        locks.append(SourceLock(
            id=source_id,
            repository=repository,
            commit=commit,
            checkout=checkout,
            patches=tuple(patches),
            source_file=source_file,
        ))
        seen_ids.add(source_id)
        seen_checkouts.add(checkout)
    return locks


def validate_checkout(lock: SourceLock) -> None:
    if not (lock.checkout / ".git").exists():
        raise SourceError(f"{lock.id}: missing checkout {lock.checkout}")
    actual = _run("git", "-C", str(lock.checkout), "rev-parse", "HEAD")
    if actual != lock.commit:
        raise SourceError(f"{lock.id}: expected {lock.commit}, got {actual}")
    dirty = _run("git", "-C", str(lock.checkout), "status", "--porcelain")
    if dirty:
        raise SourceError(f"{lock.id}: checkout has local changes")
    actual_repository = _run(
        "git", "-C", str(lock.checkout), "remote", "get-url", "origin"
    )
    if _normalize_repository(actual_repository) != _normalize_repository(lock.repository):
        raise SourceError(
            f"{lock.id}: origin mismatch; expected {lock.repository}, got {actual_repository}"
        )


def fetch_checkout(lock: SourceLock) -> None:
    if lock.checkout.exists():
        validate_checkout(lock)
        return
    lock.checkout.parent.mkdir(parents=True, exist_ok=True)
    _run(
        "git", "clone", "--filter=blob:none", "--no-checkout",
        lock.repository, str(lock.checkout),
    )
    _run("git", "-C", str(lock.checkout), "fetch", "origin", lock.commit)
    _run("git", "-C", str(lock.checkout), "checkout", "--detach", lock.commit)
    validate_checkout(lock)


def materialize(lock: SourceLock) -> Path:
    validate_checkout(lock)
    if not lock.patches:
        return lock.checkout
    destination = lock.build_path
    marker = destination / ".oc-source.json"
    if destination.exists():
        if not marker.is_file():
            raise SourceError(f"{lock.id}: unmanaged build source already exists: {destination}")
        payload = json.loads(marker.read_text(encoding="utf-8"))
        if payload.get("materialization_key") != lock.materialization_key:
            raise SourceError(f"{lock.id}: build source marker mismatch: {destination}")
        return destination

    BUILD_ROOT.mkdir(parents=True, exist_ok=True)
    # Atomic rename must remain on the destination filesystem (DrvFS included).
    with tempfile.TemporaryDirectory(prefix=f"oc-source-{lock.id}-", dir=BUILD_ROOT) as raw:
        temporary = Path(raw) / "source"
        _run("git", "clone", "--shared", "--no-checkout", str(lock.checkout), str(temporary))
        _run("git", "-C", str(temporary), "checkout", "--detach", lock.commit)
        for patch in lock.patches:
            # Source-controlled patches authored on Windows may use CRLF;
            # normalize only the temporary application input, not the lock/hash.
            normalized = Path(raw) / "input.patch"
            normalized.write_bytes(patch.read_bytes().replace(b"\r\n", b"\n"))
            _run("git", "-C", str(temporary), "apply", "--check", str(normalized))
            _run("git", "-C", str(temporary), "apply", str(normalized))
        marker_payload = {
            "schema": "oc.materialized-source/1",
            "id": lock.id,
            "commit": lock.commit,
            "materialization_key": lock.materialization_key,
            "patches": [str(path.relative_to(ROOT)) for path in lock.patches],
        }
        (temporary / ".oc-source.json").write_text(
            json.dumps(marker_payload, indent=2) + "\n", encoding="utf-8"
        )
        temporary.rename(destination)
    return destination


def _select(locks: list[SourceLock], source_id: str) -> SourceLock:
    for lock in locks:
        if lock.id == source_id:
            return lock
    raise SourceError(f"source not selected by environment: {source_id}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=("validate-locks", "check", "prepare", "path")
    )
    parser.add_argument("--environment", default="core")
    parser.add_argument("--id")
    args = parser.parse_args()
    try:
        locks = load_locks(args.environment)
        if args.command == "validate-locks":
            print(f"Source locks: PASS ({args.environment}, {len(locks)} sources)")
            return 0
        if args.command == "check":
            selected = [_select(locks, args.id)] if args.id else locks
            for lock in selected:
                validate_checkout(lock)
            print(f"Source checkouts: PASS ({args.environment}, {len(selected)} sources)")
            return 0
        if args.command == "prepare":
            selected = [_select(locks, args.id)] if args.id else locks
            for lock in selected:
                fetch_checkout(lock)
                path = materialize(lock)
                print(f"{lock.id}={path}")
            return 0
        if not args.id:
            raise SourceError("path requires --id")
        lock = _select(locks, args.id)
        path = materialize(lock)
        print(path)
        return 0
    except (OSError, subprocess.CalledProcessError, SourceError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
