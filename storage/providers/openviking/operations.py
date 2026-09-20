"""Explicit, offline-first operator CLI. No automatic activation or source writes."""

from __future__ import annotations

import argparse
import http.client
import json
import os
from pathlib import Path
import shlex
import stat
import sys
import time
from urllib.parse import urlsplit

from storage.api import StorageCatalog
from storage.adapters.filesystem import DirectoryBoundary, UnsafePath, is_reserved_name
from storage.files import FileStore, open_file_at
from storage.model import validate_scope_value

from .config import MAX_FILE_BYTES, OpenVikingConfig, normalize_path
from .store import OpenVikingStore, _digest

SOURCE_IDS = ("desk.files", "memory.global", "project.memory", "memory.task-context",
              "project.notes", "project.resources", "goal.context")
BASE_BRANCHES = ("content/desk", "content/memory/global", "content/memory/projects",
                 "content/projects", "content/goals")
MAX_ENTRIES = 10000


class OperationBlocked(RuntimeError):
    """Fixed operator messages only; never expose upstream bodies or secrets."""


def storage_root(value):
    root = Path(value)
    if not root.is_absolute() or ".." in root.parts:
        raise OperationBlocked("storage root must be an explicit absolute POSIX path")
    # Check every ancestor without resolve(), which would hide a symlink.
    DirectoryBoundary(root)
    return root


def inventory(root, *, preserve_recovery_only=False):
    """Metadata only, dir-fd/NOFOLLOW traversal, no FileStore initialization."""
    root = storage_root(root)
    catalog = StorageCatalog(storage_root=root)
    boundary = DirectoryBoundary(root)
    result = {"files": [], "skipped": [], "blocked": [], "directories": [],
              "approved_recovery_only_preserved": bool(preserve_recovery_only),
              "source_counts": {sid: {"files": 0, "bytes": 0} for sid in SOURCE_IDS}}
    visited = 0

    def children(relative):
        nonlocal visited
        try:
            with boundary.open_dir(Path(relative).parts) as fd:
                rows = []
                for name in sorted(os.listdir(fd)):
                    visited += 1
                    if visited > MAX_ENTRIES:
                        raise OperationBlocked("source metadata exceeds 10000 entries")
                    try:
                        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    except FileNotFoundError:
                        raise OperationBlocked("source changed; freeze writers and re-plan") from None
                    rows.append((name, info))
                return rows
        except FileNotFoundError:
            # Missing allowlisted bases are valid on a fresh installation, but
            # a vanished/replaced/unsafe storage root must never look empty.
            with boundary.open_dir():
                pass
            return None

    def report(bucket, sid, path, reason):
        result[bucket].append({"store_id": sid, "path": path, "reason": reason})

    def internals(sid, relative):
        # Only known empty directories and stable lock are harmless. Never read
        # internal bodies; retained trash/temp/receipts block a complete cutover.
        for name, info in children(relative) or []:
            path = relative + "/" + name
            if name == "write.lock" and stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                continue
            if name == "trash" and stat.S_ISDIR(info.st_mode) and not children(path):
                continue
            if preserve_recovery_only and (
                    name == "trash" and stat.S_ISDIR(info.st_mode)
                    or name == "context-import.json" and stat.S_ISREG(info.st_mode)
                    and info.st_nlink == 1):
                report("skipped", sid, path, "approved-recovery-only-metadata-preserved")
                continue
            report("blocked", sid, path, "internal-or-trash-state-requires-owner-review")

    def walk(sid, source, target, lock_root):
        rows = children(source)
        if rows is None:
            return
        try:
            if normalize_path(target) != target:
                raise UnsafePath("noncanonical")
        except ValueError:
            report("blocked", sid, source, "unsupported-provider-path")
            return
        # Preserve existing empty scope roots as well as empty descendants.
        # Global bases are always created/verified, even without local sources.
        if target not in BASE_BRANCHES:
            result["directories"].append(target)
        for name, info in rows:
            relative, destination = source + "/" + name, target + "/" + name
            if stat.S_ISLNK(info.st_mode) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                report("blocked", sid, relative, "symlink-or-special-file")
                continue
            if name == ".oc-storage" and stat.S_ISDIR(info.st_mode):
                report("skipped", sid, relative, "local-lock-metadata-not-migrated")
                internals(sid, relative)
                continue
            if (preserve_recovery_only and name.startswith(".oc-context-lock-")
                    and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    and info.st_size == 0):
                report("skipped", sid, relative, "approved-recovery-only-metadata-preserved")
                continue
            if name.startswith(".") or is_reserved_name(name):
                report("blocked", sid, relative, "hidden-git-or-internal-not-migrated")
                continue
            try:
                if normalize_path(destination) != destination:
                    raise UnsafePath("noncanonical")
            except ValueError:
                report("blocked", sid, relative, "unsupported-provider-path")
                continue
            if stat.S_ISDIR(info.st_mode):
                walk(sid, relative, destination, lock_root)
                continue
            if info.st_nlink != 1 or info.st_size > MAX_FILE_BYTES:
                report("blocked", sid, relative, "hardlink-or-over-8MiB")
                continue
            row = {"store_id": sid, "source": relative, "target": destination,
                   "size": info.st_size, "mtime_ns": info.st_mtime_ns,
                   "lock_root": lock_root}
            result["files"].append(row)
            result["source_counts"][sid]["files"] += 1
            result["source_counts"][sid]["bytes"] += info.st_size

    def location(sid, **scope):
        # Use lexical layout expansion; Catalog.location resolves symlinks.
        return catalog.spec(sid).path.format(**scope)

    def scoped_entries(sid, scope):
        # Enumerate only a declared scope container, never an entire project,
        # native workspace or Notebook. Keep historical Project name rules.
        base = catalog.spec(sid).path.split("/{" + scope + "}", 1)[0]
        for name, info in children(base) or []:
            relative = base + "/" + name
            if name.startswith("."):
                report("skipped", sid, relative, "out-of-scope-" + scope + "-entry")
                continue
            try:
                validate_scope_value(scope, name)
                if normalize_path(name) != name:
                    raise UnsafePath("noncanonical")
            except ValueError:
                report("blocked", sid, relative, "invalid-" + scope + "-name")
                continue
            if not stat.S_ISDIR(info.st_mode):
                report("blocked", sid, relative, "unsafe-" + scope + "-entry")
                continue
            yield name

    for sid, target in zip(SOURCE_IDS[:2], BASE_BRANCHES[:2]):
        source = location(sid)
        walk(sid, source, target, source)
    for project in scoped_entries("project.memory", "project"):
        source = location("project.memory", project=project)
        target = "content/memory/projects/" + project
        # A nested 'tasks' in long-term memory would collide with TaskContext.
        if any(name == "tasks" for name, _ in children(source) or []):
            report("blocked", "project.memory", source, "reserved-task-namespace-collision")
        walk("project.memory", source, target, source)
        tasks = location("memory.task-context", project=project)
        for task, task_info in children(tasks) or []:
            if task.startswith("."):
                report("skipped", "memory.task-context", tasks + "/" + task, "task-root-internal-not-migrated")
                continue
            if not stat.S_ISDIR(task_info.st_mode):
                report("blocked", "memory.task-context", tasks + "/" + task, "unsafe-task-entry")
                continue
            context = tasks + "/" + task + "/context"
            walk("memory.task-context", context, target + "/tasks/" + task + "/context", context)
        for collection in ("notes", "resources"):
            sid = "project." + collection
            source = location(sid, project=project)
            walk(sid, source, "content/projects/" + project + "/" + collection, source)
    for goal in scoped_entries("goal.context", "goal"):
        source = location("goal.context", goal=goal)
        walk("goal.context", source, "content/goals/" + goal + "/context", source)
    targets = [row["target"] for row in result["files"]]
    if len(targets) != len(set(targets)):
        raise OperationBlocked("source target collision")
    return result


def source_read(root, row):
    lock = Path(row["lock_root"])
    files = FileStore(root / lock)
    relative = Path(row["source"]).relative_to(lock).as_posix()
    data = files.read(relative, byte_budget=MAX_FILE_BYTES)
    if data["truncated"] or data["size"] != row["size"] or data["mtime_ns"] != row["mtime_ns"]:
        raise OperationBlocked("source changed; freeze writers and re-plan")
    return data


def configuration(root, environ):
    # Use the same fail-closed configuration as runtime. Never override a stale
    # local selector or silently repair incomplete operator configuration.
    config = OpenVikingConfig.from_env(environ)
    if Path(config.coordination_dir) != root / "providers/openviking/coordination":
        raise OperationBlocked("coordination must use this storage root/providers/openviking/coordination")
    return config


def health(config):
    """Public /ready is NOT an API result envelope. No key, proxy or redirect."""
    url = urlsplit(config.endpoint)
    factory = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    connection = factory(url.hostname, url.port, timeout=min(config.timeout, 5))
    try:
        connection.request("GET", "/ready", headers={"Accept-Encoding": "identity"})
        response = connection.getresponse()
        return {"ready": response.status == 200, "http_status": response.status}
    except (OSError, http.client.HTTPException):
        return {"ready": False, "http_status": None}
    finally:
        connection.close()


def status(config, *, online=False):
    store = OpenVikingStore(config)
    try:
        store.require_ready()
        binding = "active"
    except (FileNotFoundError, RuntimeError, ValueError):
        binding = "not-ready"
    # Inspect only presence, never output raw binding/pending records.
    try:
        with DirectoryBoundary(config.coordination_dir).open_dir() as fd:
            pending = "pending.json" in os.listdir(fd)
    except FileNotFoundError:
        pending = False
    result = {"binding": binding, "pending": pending, "writes_blocked": pending or binding != "active",
              "content_provider": "openviking", "recovery": "manual-no-blind-clear"}
    if online:
        result["health"] = health(config)
        try:
            store._require_directory("")
            result["authenticated_root_ready"] = True
        except Exception:
            result["authenticated_root_ready"] = False
    return result


def _pending_receipt(store, pending):
    """Reject legacy/incomplete receipts; never infer expected bytes from remote."""
    if pending.get("identity") != store._identity():
        raise OperationBlocked("pending identity does not match configuration; no remote check performed")
    operation, paths = pending.get("operation"), pending.get("paths")
    count = 2 if operation == "move" else 1
    if (pending.get("version") != 1 or pending.get("state") not in ("pending", "unknown")
            or not isinstance(pending.get("id"), str) or len(pending["id"]) != 32
            or any(c not in "0123456789abcdef" for c in pending["id"])
            or operation not in ("write", "move", "delete", "mkdir", "initialize")
            or not isinstance(paths, list) or len(paths) != count):
        raise OperationBlocked("pending receipt is incomplete; manual repair remains blocked")
    for path in paths:
        if normalize_path(path, allow_root=operation == "initialize") != path:
            raise OperationBlocked("pending path is not canonical")
    if operation == "initialize" and paths != [""]:
        raise OperationBlocked("invalid initialization receipt")
    if operation == "move" and (paths[0] == paths[1] or paths[0].startswith(paths[1] + "/")
                                or paths[1].startswith(paths[0] + "/")):
        raise OperationBlocked("invalid move receipt")
    for side in ("before", "after"):
        rows = pending.get(side)
        if not isinstance(rows, list) or len(rows) != count:
            raise OperationBlocked("pending metadata is incomplete")
        for row in rows:
            kind = row.get("kind") if isinstance(row, dict) else None
            keys = ({"kind", "sha256", "size", "nodes"} if kind == "manifest" else
                    {"kind", "sha256", "size"} if kind == "file" else {"kind"})
            if kind not in ("absent", "directory", "file", "manifest") or set(row) != keys:
                raise OperationBlocked("invalid pending metadata")
            if kind in ("file", "manifest"):
                digest = row["sha256"]
                bound = MAX_FILE_BYTES if kind == "file" else 64 * 1024 * 1024
                if (not isinstance(digest, str) or len(digest) != 64
                        or any(c not in "0123456789abcdef" for c in digest)
                        or type(row["size"]) is not int or not 0 <= row["size"] <= bound
                        or kind == "manifest" and (type(row["nodes"]) is not int or not 1 <= row["nodes"] <= 4096)):
                    raise OperationBlocked("invalid pending digest or bounds")
    expected_kinds = {"write": ["file"], "move": ["absent", "manifest"],
                      "delete": ["absent"], "mkdir": ["directory"], "initialize": ["directory"]}
    receipt = {key: pending[key] for key in ("operation", "paths", "before", "after")}
    if ([row["kind"] for row in pending["after"]] != expected_kinds[operation]
            or pending.get("receipt_sha256") != _digest(receipt)):
        raise OperationBlocked("pending expected outcome or receipt digest is invalid")
    return _digest(pending["identity"])


def _reconciliation_evidence(value):
    """Bounded private evidence via the existing safe FileStore open primitive."""
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts:
        raise OperationBlocked("evidence must be an absolute private file")
    with DirectoryBoundary(path.parent).open_dir() as fd, open_file_at(fd, path.name) as stream:
        info = os.fstat(stream.fileno())
        if stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise OperationBlocked("evidence must be operator-owned, single-link and mode 0600")
        raw = stream.read(32769)
        after = os.fstat(stream.fileno())
        if len(raw) > 32768 or (info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise OperationBlocked("evidence exceeds bound or changed during read")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise OperationBlocked("invalid evidence declaration")
    return result


def reconcile(config, *, acknowledge=False, pending_id=None, evidence=None):
    """No replay. Only attested termination + stored known-after can clear pending."""
    if (acknowledge and (not pending_id or not evidence)
            or not acknowledge and (pending_id is not None or evidence is not None)):
        raise OperationBlocked("acknowledge requires pending-id and private evidence together")
    store = OpenVikingStore(config)
    # Do NOT require binding: initialization itself can have an unknown outcome.
    # Keep the same exclusive FileStore flock through evidence, readback and delete.
    with store._coord.locked(shared=True):
        pass  # Require the existing stable lock; a dry run must not initialize it.
    with store._coord.locked():
        pending = store._record("pending.json")
        if pending is None:
            if acknowledge:
                raise OperationBlocked("no matching pending operation")
            return {"pending": False, "acknowledged": False, "remote_contacted": False}
        identity_sha256 = _pending_receipt(store, pending)
        if acknowledge:
            if pending_id != pending["id"]:
                raise OperationBlocked("pending-id mismatch")
            proof = _reconciliation_evidence(evidence)
            if (proof.get("pending_id") != pending["id"]
                    or proof.get("identity_sha256") != identity_sha256
                    or _digest(proof.get("expected_outcome")) != _digest(pending["after"])
                    or proof.get("receipt_sha256") != pending["receipt_sha256"]
                    or proof.get("writers_stopped") is not True
                    or proof.get("old_request_terminated") is not True
                    or proof.get("provider_restarted") is not True):
                raise OperationBlocked("evidence does not attest stopped writers, terminated request, restarted provider and exact receipt")
        try:
            aftercheck = store._aftercheck(pending)
        except Exception:
            aftercheck = {"matches": False, "error": "readback-failed"}
        if acknowledge and not aftercheck["matches"]:
            raise OperationBlocked("known-after readback failed or mismatched; manual repair remains blocked")
        result = {"pending": True, "pending_id": pending["id"], "operation": pending["operation"],
                  "paths": pending["paths"], "state": pending["state"],
                  "identity_sha256": identity_sha256, "receipt_sha256": pending["receipt_sha256"],
                  "before": pending["before"], "expected_outcome": pending["after"],
                  "aftercheck": aftercheck, "acknowledged": False, "remote_contacted": True}
        if acknowledge:
            store._coord.delete("pending.json")
            result.update(pending=False, acknowledged=True)
        return result


def transfer(root, config, *, mode=None, verify_only=False, preserve_recovery_only=False,
             write_interval_seconds=0):
    root = storage_root(root)
    plan = inventory(root, preserve_recovery_only=preserve_recovery_only)
    if plan["blocked"]:
        raise OperationBlocked("source inventory blocked; run plan and resolve unsupported entries")
    if mode == "fresh" and (plan["files"] or plan["directories"]):
        raise OperationBlocked("fresh refuses nonempty source; use copy, never delete or ignore source")
    store = OpenVikingStore(config)
    if verify_only:
        store.require_ready()
        for directory in (*BASE_BRANCHES, *plan["directories"]):
            try:
                kind = store.stat(directory, hash_content=False)["kind"]
            except FileNotFoundError:
                raise OperationBlocked("verification failed: expected remote directory missing") from None
            if kind != "directory":
                raise OperationBlocked("verification failed: expected remote directory missing")
    else:
        if mode not in ("fresh", "copy"):
            raise OperationBlocked("select exactly one fresh or copy mode")
        # Preflight source bytes/locks before the first remote mutation.
        for row in plan["files"]:
            source_read(root, row)
        store.initialize()  # Explicit provider binding; never migrate on startup.
        for branch in BASE_BRANCHES:
            store.mkdir(branch)
        for directory in plan["directories"]:
            store.mkdir(directory)
    copied, matched = 0, 0
    for row in plan["files"]:
        local = source_read(root, row)
        try:
            remote = store.read(row["target"])
        except FileNotFoundError:
            if verify_only:
                raise OperationBlocked("verification failed: remote file missing") from None
            store.write(row["target"], local["data"], create_only=True)
            copied += 1
            remote = store.read(row["target"])
            if write_interval_seconds:
                time.sleep(write_interval_seconds)
        else:
            matched += 1
        if remote["etag"] != local["etag"] or remote["size"] != local["size"] or remote["truncated"]:
            raise OperationBlocked("verification failed: collision or content hash mismatch; no overwrite")
        # Detect a local edit during remote work as well as source-tree additions.
        if source_read(root, row)["etag"] != local["etag"]:
            raise OperationBlocked("source changed during copy/verify")
    if inventory(root, preserve_recovery_only=preserve_recovery_only) != plan:
        raise OperationBlocked("source inventory changed during copy/verify")
    state = status(config)
    if state["pending"]:
        raise OperationBlocked("pending outcome requires manual reconciliation; cutover blocked")
    return {"mode": "verify" if verify_only else mode, "copied": copied, "same_hash": matched,
            "verified": len(plan["files"]), "source_counts": plan["source_counts"],
            "skipped": plan["skipped"], "binding": "active", "source_deleted": False,
            "content_provider": "openviking", "scope": "allowlisted-source-files-only"}


def validate_server_config(environ):
    """Local template/deployment preflight, not upstream model connectivity."""
    path = Path(environ.get("OC_OPENVIKING_CONFIG_FILE", ""))
    if not path.is_absolute() or ".." in path.parts:
        raise OperationBlocked("OC_OPENVIKING_CONFIG_FILE must be a managed absolute host file")
    with DirectoryBoundary(path.parent).open_dir() as fd:
        info = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077:
            raise OperationBlocked("server config must be a single-link private regular file (0600)")
        from storage.files import open_file_at
        with open_file_at(fd, path.name) as stream:
            raw = stream.read(65537)
    if len(raw) > 65536:
        raise OperationBlocked("server config exceeds 64 KiB")
    config = json.loads(raw)
    # Upstream expands $VAR in raw JSON; this runbook intentionally requires
    # rendered literals, including keys without dollar signs (no ambiguity).
    if b"REPLACE_" in raw or b"${" in raw or b"$" in raw:
        raise OperationBlocked("render all config placeholders to literal values before deployment")
    server, storage = config["server"], config["storage"]
    dense = config["embedding"]["dense"]
    for name in ("OC_OPENVIKING_UID", "OC_OPENVIKING_GID"):
        value = environ.get(name, "")
        if not value.isascii() or not value.isdecimal() or int(value) <= 0:
            raise OperationBlocked("explicit nonzero numeric provider UID/GID required")
    uid, gid = (int(environ[name]) for name in ("OC_OPENVIKING_UID", "OC_OPENVIKING_GID"))
    if info.st_uid != uid:
        raise OperationBlocked("private config owner must match provider UID")
    home = storage_root(environ.get("OC_STORAGE_ROOT", "")) / "providers/openviking/home"
    with DirectoryBoundary(home).open_dir() as fd:
        home_info = os.fstat(fd)
    if (home_info.st_uid != uid or home_info.st_gid != gid
            or home_info.st_mode & 0o077 or home_info.st_mode & 0o700 != 0o700):
        raise OperationBlocked("native home must be provider UID/GID owned with mode 0700")
    if (server.get("auth_mode") != "api_key" or not server.get("root_api_key")
            or server.get("host") != "0.0.0.0" or server.get("port") != 1933):
        raise OperationBlocked("server must bind container 0.0.0.0:1933 with api_key authentication")
    if (storage.get("workspace") != "/var/lib/openviking/workspace"
            or storage.get("agfs", {}).get("backend") != "local"
            or storage.get("vectordb", {}).get("backend") != "local"):
        raise OperationBlocked("server workspace and local storage must match managed native home")
    if (dense.get("provider") != "openai" or not dense.get("api_key") or not dense.get("model")
            or not dense.get("api_base") or type(dense.get("dimension")) is not int
            or dense["dimension"] <= 0 or dense["dimension"] != storage["vectordb"].get("dimension")):
        raise OperationBlocked("explicit OpenAI-compatible embedding and matching dimensions required")
    if "vlm" in config:
        vlm = config["vlm"]
        if vlm.get("provider") != "openai" or not all(vlm.get(k) for k in ("model", "api_key", "api_base")):
            raise OperationBlocked("VLM must be omitted or explicitly configured")
    for model in (dense, *([config["vlm"]] if "vlm" in config else [])):
        url = urlsplit(model["api_base"])
        if (url.scheme not in ("http", "https") or not url.hostname or url.username
                or url.password or url.query or url.fragment):
            raise OperationBlocked("model api_base must be an explicit HTTP(S) endpoint without credentials")
    return {"valid": True, "models_contacted": False, "upstream_schema_validation": "external-gate"}


def main(argv=None, *, environ=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", default="plan",
                        choices=("plan", "status", "migrate", "verify", "validate-config", "reconcile"))
    parser.add_argument("--storage-root", required=True)
    parser.add_argument("--mode", choices=("fresh", "copy"), action="append")
    parser.add_argument("--hashes", action="store_true", help="plan only: read source hashes, never initialize")
    parser.add_argument("--online", action="store_true", help="status only: public /ready and authenticated root stat")
    parser.add_argument("--acknowledge", action="store_true", help="reconcile only: attest and verify known-after, never replay")
    parser.add_argument("--pending-id")
    parser.add_argument("--evidence", help="operator-owned mode 0600 JSON file; never printed")
    parser.add_argument("--preserve-approved-recovery-only", action="store_true",
                        help="preserve reviewed legacy locks, receipts and trash without importing them")
    parser.add_argument("--write-interval-seconds", type=float, default=0,
                        help="migrate only: bounded delay after each new remote write")
    args = parser.parse_args(argv)
    if (args.command == "migrate" and len(args.mode or []) != 1
            or args.command != "migrate" and args.mode
            or args.hashes and args.command != "plan"
            or args.online and args.command != "status"
            or args.preserve_approved_recovery_only
            and args.command not in ("plan", "migrate", "verify")
            or args.write_interval_seconds != 0 and args.command != "migrate"
            or not 0 <= args.write_interval_seconds <= 60
            or args.command != "reconcile" and (args.acknowledge or args.pending_id or args.evidence)
            or args.command == "reconcile" and (args.acknowledge != bool(args.pending_id and args.evidence)
                                               or not args.acknowledge and (args.pending_id or args.evidence))):
        parser.error("migrate requires exactly one --mode fresh|copy; flags are command-specific")
    env = os.environ if environ is None else environ
    try:
        root = storage_root(args.storage_root)
        if args.command == "plan":
            result = inventory(root, preserve_recovery_only=args.preserve_approved_recovery_only)
            if args.hashes:
                for row in result["files"]:
                    row["etag"] = source_read(root, row)["etag"]
            base = "uv run --python 3.14 python -m storage.providers.openviking.operations"
            suffix = " --storage-root " + shlex.quote(str(root))
            approved = " --preserve-approved-recovery-only" if args.preserve_approved_recovery_only else ""
            result["suggested_commands"] = [base + " migrate" + suffix + " --mode " +
                                            ("copy" if result["files"] or result["directories"] else "fresh") + approved,
                                            base + " verify" + suffix + approved]
            result["remote_contacted"] = False
            result["initialized"] = False
        elif args.command == "validate-config":
            result = validate_server_config(dict(env, OC_STORAGE_ROOT=str(root)))
        else:
            config = configuration(root, env)
            if args.command == "status":
                result = status(config, online=args.online)
            elif args.command == "reconcile":
                result = reconcile(config, acknowledge=args.acknowledge,
                                   pending_id=args.pending_id, evidence=args.evidence)
            else:
                result = transfer(root, config, mode=(args.mode or [None])[0],
                                  verify_only=args.command == "verify",
                                  preserve_recovery_only=args.preserve_approved_recovery_only,
                                  write_interval_seconds=args.write_interval_seconds)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 2 if result.get("blocked") else 0
    except Exception as exc:
        # No traceback, original error text, HTTP response, paths or env values.
        message = str(exc) if isinstance(exc, OperationBlocked) else "operation failed; inspect configuration or protected operator evidence"
        print(json.dumps({"error": type(exc).__name__, "message": message}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
