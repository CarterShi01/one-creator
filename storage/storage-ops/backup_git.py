#!/usr/bin/env python3
"""Backup the Storage durable Git tree to a one-way remote replica.

Unlike the legacy provider-home backup, this path is deliberately not a
bidirectional sync surface.  It never pulls or rebases a live authority tree:
it commits an atomic snapshot of the index, rejects remote divergence, pushes,
and verifies the remote ref equals local HEAD.  Files changed concurrently
remain dirty for the next run rather than making the current backup fail.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.api import StorageCatalog  # noqa: E402


_SECRET_NAMES = re.compile(
    r"(^|/)(\.env(?:\..*)?|credentials(?:\..*)?|id_(?:rsa|dsa|ecdsa|ed25519)|[^/]*\.pem)$",
    re.I)
_SECRET_CONTENT = [
    ("private-key", re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github-token", re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("aws-access-key", re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
]


class BackupError(RuntimeError):
    pass


def _write_receipt(root: Path, *, branch: str, head: str) -> dict[str, Any]:
    receipt = root / ".git" / "oc-storage-last-push.json"
    document = {
        "schema": 1,
        "branch": branch,
        "head": head,
        "remote_verified_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    descriptor, temporary = tempfile.mkstemp(prefix=".oc-storage-push-",
                                              dir=receipt.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            json.dump(document, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, receipt)
        parent_fd = os.open(receipt.parent, os.O_RDONLY |
                            getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return document


def _git(root: Path, *args: str, check=True, text=True):
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=text, env=env)
    if check and done.returncode:
        stderr = done.stderr.strip() if text else done.stderr.decode("utf-8", "replace").strip()
        raise BackupError("git %s failed: %s" % (args[0], stderr or "exit %d" % done.returncode))
    return done


def _repo_state(root: Path) -> dict[str, Any]:
    inside = _git(root, "rev-parse", "--is-inside-work-tree").stdout.strip()
    top = Path(_git(root, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
    if inside != "true" or top != root.resolve():
        raise BackupError("durable Git root must be the repository top-level")
    branch = _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip()
    if not branch:
        raise BackupError("detached HEAD is forbidden for backup")
    head_result = _git(root, "rev-parse", "--verify", "HEAD", check=False)
    head = head_result.stdout.strip() if head_result.returncode == 0 else None
    dirty = bool(_git(root, "status", "--porcelain").stdout)
    has_origin = _git(root, "config", "--get", "remote.origin.url", check=False).returncode == 0
    tracking = "origin/%s" % branch
    remote_ref = _git(root, "rev-parse", "--verify", tracking, check=False)
    ahead = behind = None
    if remote_ref.returncode == 0:
        counts = _git(root, "rev-list", "--left-right", "--count",
                      "%s...HEAD" % tracking).stdout.split()
        behind, ahead = (int(counts[0]), int(counts[1]))
    return {"branch": branch, "head": head, "dirty": dirty,
            "origin_configured": has_origin, "ahead": ahead, "behind": behind}


def _staged_paths(root: Path) -> list[str]:
    raw = _git(root, "diff", "--cached", "--name-only", "-z",
               "--diff-filter=ACMR", text=False).stdout
    return [item.decode("utf-8", "surrogateescape") for item in raw.split(b"\0") if item]


def _is_digest_only_account_ledger(path: str, blob: bytes) -> bool:
    """Allow the catalog-declared Account ledger, which stores hashes only."""
    if path == "platform/credentials.json.lock":
        # Advisory-lock bytes are runtime coordination, not credential data.
        return True
    if path != "platform/credentials.json":
        return False
    try:
        document = json.loads(blob)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    if (not isinstance(document, dict)
            or document.get("schema") != "oc.account-credentials/1"
            or not isinstance(document.get("credentials"), list)):
        return False
    forbidden = {"token", "secret", "password", "api_key", "access_token"}
    allowed = {
        "label", "hash", "owner", "engine", "kind", "issued_at",
        "expires_at", "projects", "revoked", "migrated", "last_seen",
    }
    for row in document["credentials"]:
        if not isinstance(row, dict) or set(row) - allowed or forbidden & set(row):
            return False
        digest = row.get("hash")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            return False
    return True


def _secret_findings(root: Path) -> list[dict[str, str]]:
    findings = []
    for path in _staged_paths(root):
        blob = _git(root, "show", ":%s" % path, check=False, text=False)
        if blob.returncode:
            continue
        if (_SECRET_NAMES.search(path)
                and not _is_digest_only_account_ledger(path, blob.stdout)):
            findings.append({"path": path, "rule": "secret-filename"})
            continue
        for rule, pattern in _SECRET_CONTENT:
            if pattern.search(blob.stdout):
                findings.append({"path": path, "rule": rule})
    return findings


def _commit(root: Path) -> dict[str, Any]:
    _git(root, "add", "-A")
    findings = _secret_findings(root)
    if findings:
        raise BackupError("secret scan rejected staged paths: %s" %
                          ", ".join("%s(%s)" % (row["path"], row["rule"])
                                    for row in findings))
    staged = _git(root, "diff", "--cached", "--quiet", check=False).returncode != 0
    if not staged:
        return {"created": False, "head": _git(root, "rev-parse", "HEAD").stdout.strip()}
    timestamp = subprocess.run(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"],
                               capture_output=True, text=True, check=True).stdout.strip()
    _git(root, "-c", "user.name=oc-storage", "-c",
         "user.email=storage@one-creator.local", "commit", "-q",
         "-m", "backup: %s" % timestamp)
    return {"created": True, "head": _git(root, "rev-parse", "HEAD").stdout.strip()}


def _push(root: Path, branch: str) -> dict[str, Any]:
    if _git(root, "config", "--get", "remote.origin.url", check=False).returncode:
        raise BackupError("origin is not configured")
    # Never print/get the remote URL: it may contain a credential.
    _git(root, "fetch", "-q", "origin", branch, check=False)
    tracking = "origin/%s" % branch
    if _git(root, "rev-parse", "--verify", tracking, check=False).returncode == 0:
        ancestor = _git(root, "merge-base", "--is-ancestor", tracking, "HEAD", check=False)
        if ancestor.returncode != 0:
            raise BackupError("remote diverged; one-way backup refuses pull/rebase/force-push")
    _git(root, "push", "-q", "origin", "HEAD:refs/heads/%s" % branch)
    local = _git(root, "rev-parse", "HEAD").stdout.strip()
    remote = _git(root, "ls-remote", "origin", "refs/heads/%s" % branch).stdout.split()
    if not remote or remote[0] != local:
        raise BackupError("push returned but remote ref does not equal local HEAD")
    return {"ok": True, "head": local, "remote_verified": True}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--storage-root", help="absolute OC_STORAGE_ROOT")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--commit", action="store_true")
    parser.add_argument("--push", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    selected = args.storage_root or os.environ.get("OC_STORAGE_ROOT")
    if not selected or not Path(selected).expanduser().is_absolute():
        parser.error("--storage-root/OC_STORAGE_ROOT must be an absolute path")
    catalog = StorageCatalog(storage_root=selected)
    root = catalog.location("storage.repository", purpose="admin").path
    report: dict[str, Any] = {"repository": str(root)}
    failed = False
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock_path = root / ".git" / "oc-storage-backup.lock"
        if not lock_path.parent.is_dir():
            raise BackupError("durable Git root is not initialized")
        with lock_path.open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            before = _repo_state(root)
            report["before"] = before
            if args.commit:
                report["commit"] = _commit(root)
            if args.push:
                report["push"] = _push(root, before["branch"])
                report["receipt"] = _write_receipt(
                    root, branch=before["branch"], head=report["push"]["head"])
            report["after"] = _repo_state(root)
    except (OSError, BackupError) as exc:
        failed = True
        report["error"] = str(exc)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print("repository: %s" % report["repository"])
        if report.get("error"):
            print("ERROR: %s" % report["error"])
        else:
            print("head: %s" % report["after"]["head"])
            print("dirty: %s" % report["after"]["dirty"])
            if "push" in report:
                print("remote_verified: %s" % report["push"]["remote_verified"])
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
