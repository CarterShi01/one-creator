"""Small Hermes-only pinned source preparer; no OC imports or ambient Git config."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import yaml
from hermes.paths import HERMES_ROOT

COMMIT = re.compile(r"[0-9a-f]{40}")
IDENTIFIER = re.compile(r"[a-z][a-z0-9-]*")


class SourceError(ValueError):
    pass


@dataclass(frozen=True)
class SourceLock:
    id: str
    repository: str
    commit: str
    checkout: Path
    patches: tuple[Path, ...]
    source_file: Path
    root: Path = HERMES_ROOT

    @property
    def materialization_key(self):
        # Retain the original lock identity while allowing the entire Hermes
        # directory to move. Paths in the public lock format start with hermes/.
        payload = {"id": self.id, "repository": self.repository,
                   "commit": self.commit, "patches": [
                       {"path": "hermes/" + p.relative_to(self.root).as_posix(),
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                       for p in self.patches]}
        return hashlib.sha256(json.dumps(
            payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    @property
    def build_path(self):
        return (self.root / ".gen/build-sources" /
                f"{self.id}-{self.materialization_key[:16]}") if self.patches else self.checkout


def _local(root, value):
    """Resolve only explicit Hermes-rooted lock paths; reject symlink escapes."""
    if not isinstance(value, str) or not value.startswith("hermes/"):
        raise SourceError("source path must start with hermes/")
    relative = Path(value.removeprefix("hermes/"))
    if relative.is_absolute() or ".." in relative.parts:
        raise SourceError("source path escapes Hermes")
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root):
        raise SourceError("source path escapes Hermes")
    return candidate


def load_locks(root=HERMES_ROOT):
    root = Path(root).resolve()
    selection = yaml.safe_load((root / "mock/locks.yaml").read_text())
    if not isinstance(selection, dict) or selection.get("schema_version") != 1:
        raise SourceError("invalid mock lock selection")
    locks, ids, checkouts = [], set(), set()
    for relative in selection.get("source_locks", []):
        source = _local(root, relative)
        payload = yaml.safe_load(source.read_text())
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise SourceError("invalid source lock schema")
        ident, repository, commit = (payload.get(k, "") for k in ("id", "repository", "commit"))
        if (not isinstance(ident, str) or not IDENTIFIER.fullmatch(ident) or ident in ids
                or not isinstance(repository, str) or not repository.startswith(("https://", "ssh://", "git@"))
                or not isinstance(commit, str) or not COMMIT.fullmatch(commit)):
            raise SourceError("invalid or duplicate pinned source")
        # Old vendor/ paths are declarations, not permission to read OC vendor.
        declared = payload.get("checkout", "")
        if (not isinstance(declared, str) or not declared.startswith("vendor/" + ident)
            or len(Path(declared).parts) != 2 or ".." in Path(declared).parts):
            raise SourceError("unexpected upstream checkout declaration")
        checkout = _local(root, "hermes/vendor/" + ident)
        if checkout in checkouts:
            raise SourceError("duplicate source checkout")
        patches = tuple(_local(root, p) for p in payload.get("patches", []))
        if any(not p.is_file() for p in patches):
            raise SourceError("missing source patch")
        locks.append(SourceLock(ident, repository, commit, checkout, patches, source, root))
        ids.add(ident)
        checkouts.add(checkout)
    if ids != {"hermes-agent", "hermes-webui"} or len(locks) != 2:
        raise SourceError("mock requires exactly both Hermes sources")
    return locks


def _run(*args, cwd=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0")
    return subprocess.run(list(args), cwd=cwd, env=env, check=True,
                          capture_output=True, text=True).stdout.strip()


def validate_checkout(lock):
    if not (lock.checkout / ".git").exists():
        raise SourceError(f"{lock.id}: missing checkout")
    if _run("git", "-C", str(lock.checkout), "rev-parse", "HEAD") != lock.commit:
        raise SourceError(f"{lock.id}: checkout commit mismatch")
    if _run("git", "-C", str(lock.checkout), "status", "--porcelain"):
        raise SourceError(f"{lock.id}: dirty checkout")
    actual = _run("git", "-C", str(lock.checkout), "remote", "get-url", "origin")
    if actual.rstrip("/").removesuffix(".git").lower() != lock.repository.rstrip("/").removesuffix(".git").lower():
        raise SourceError(f"{lock.id}: checkout origin mismatch")


def fetch_checkout(lock):
    if lock.checkout.exists():
        validate_checkout(lock)
        return
    lock.checkout.parent.mkdir(parents=True, exist_ok=True)
    _run("git", "clone", "--filter=blob:none", "--no-checkout", lock.repository, str(lock.checkout))
    _run("git", "-C", str(lock.checkout), "fetch", "origin", lock.commit)
    _run("git", "-C", str(lock.checkout), "checkout", "--detach", lock.commit)
    validate_checkout(lock)


def materialize(lock):
    validate_checkout(lock)
    if not lock.patches:
        return lock.checkout
    destination = lock.build_path
    marker = destination / ".hermes-source.json"
    if destination.exists():
        if destination.is_symlink() or not marker.is_file():
            raise SourceError("unmanaged build source")
        if json.loads(marker.read_text()).get("materialization_key") != lock.materialization_key:
            raise SourceError("build source marker mismatch")
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="hermes-source-", dir=destination.parent) as raw:
        temporary = Path(raw) / "source"
        # A self-contained clone, never alternates pointing at a different repo.
        _run("git", "clone", "--no-hardlinks", "--no-checkout", str(lock.checkout), str(temporary))
        _run("git", "-C", str(temporary), "checkout", "--detach", lock.commit)
        for patch in lock.patches:
            normalized = Path(raw) / "input.patch"
            normalized.write_bytes(patch.read_bytes().replace(b"\r\n", b"\n"))
            _run("git", "-C", str(temporary), "apply", "--check", str(normalized))
            _run("git", "-C", str(temporary), "apply", str(normalized))
        (temporary / marker.name).write_text(json.dumps({
            "schema": "hermes.materialized-source/1", "id": lock.id,
            "commit": lock.commit, "materialization_key": lock.materialization_key,
            "patches": ["hermes/" + p.relative_to(lock.root).as_posix() for p in lock.patches],
        }, indent=2) + "\n")
        temporary.rename(destination)
    return destination