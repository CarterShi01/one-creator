"""Stopped-writer, public-API OVPack recovery (Linux/WSL, fixed OV 0.4.20).

Only a private envelope is produced; Ops owns encryption and publication.
No provider-home access, automatic reconciliation, retry or production approval.
All writers, including provider jobs, must be stopped AND drained by the operator.
Caller-controlled namespaces exclude hostile same-UID mutation during recovery.

Envelope /1 is an unpublished contract with required supplements, raw_materials
and payload_bytes (archives plus raw bytes). Old incomplete envelopes fail closed.
Budgets include raw materials, generated archive bytes and ZIP metadata members.
Visible reserved directory roots use unchanged public OVPack exports. Reserved
files and reserved subtrees below .oc-meta use bounded public stat/download byte
companions, never provider-private storage or unsupported internal pack roots.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from functools import wraps
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import uuid
from urllib.parse import urlsplit

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from storage import owned_backup as owned
from storage import sqlite_backup as sql
from storage.files import atomic_replace_at
from storage.providers.openviking import pack
from storage.providers.openviking.client import OpenVikingClient
from storage.providers.openviking.config import MAX_FILE_BYTES, OpenVikingConfig, normalize_path
from storage.providers.openviking.errors import OpenVikingHTTPError
from storage.providers.openviking.pack import PackClient, validate_pack
from storage.providers.openviking.store import OpenVikingStore, _mtime

SOURCES_SCHEMA = "oc.openviking-recovery-sources/1"
DESTINATION_SCHEMA = "oc.openviking-restore-destination/1"
SCHEMA = "oc.openviking-recovery/1"
_MANIFEST_LIMIT = 32 * 1024 * 1024
_SOURCES_LIMIT = 1024 * 1024
_COORD = Path("providers/openviking/coordination")
_GENERATED = {".abstract.md", ".overview.md"}
_RESERVED = frozenset({"tasks", "_system"})


class RecoveryError(RuntimeError):
    """Fixed diagnostics only: never retain paths, credentials or upstream text."""


def _require(condition, message):
    if not condition:
        raise RecoveryError(message)


def _safe(function):
    @wraps(function)
    def call(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except RecoveryError:
            raise
        except Exception:
            raise RecoveryError("recovery operation rejected") from None
    return call


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _digest(value):
    return hashlib.sha256(_encode(value)).hexdigest()


def _path(value):
    _require(isinstance(value, (str, Path)), "invalid local locator")
    path = Path(value)
    _require(path.is_absolute() and path != Path(path.anchor)
             and ".." not in path.parts and not any(ord(c) < 32 for c in str(path)),
             "explicit absolute locator required")
    return path


def _endpoint_identity(endpoint):
    """Compare canonical authorities, also collapsing known loopback aliases.

    Distinct addresses are an operator assertion of distinct instances, not DNS
    or reverse-proxy attestation. Named hosts are rejected by PackClient itself.
    """
    url = urlsplit(endpoint)
    host = url.hostname
    if host == "localhost":
        host = "127.0.0.1"
    try:
        address = ipaddress.ip_address(host)
        host = "loopback" if address.is_loopback else str(address)
    except ValueError:
        pass
    return url.scheme, host, url.port or (443 if url.scheme == "https" else 80)


@_safe
def validate_sources(document):
    """Shape only: no stat of locators, credentials, live roots, or network."""
    _require(isinstance(document, dict) and set(document) == {
        "schema", "code_version", "source", "restore", "max_pack_bytes",
        "max_entries", "max_unpacked_bytes", "uncovered"}, "invalid sources fields")
    _require(document["schema"] == SOURCES_SCHEMA, "unsupported sources schema")
    version = document["code_version"]
    _require(isinstance(version, str) and 0 < len(version) <= 200
             and all(ord(c) >= 32 for c in version), "invalid code version")
    for role in ("source", "restore"):
        config = document[role]
        fields = {"endpoint", "root_uri", "api_key_file"}
        if role == "source":
            fields.add("coordination_dir")
        _require(isinstance(config, dict) and set(config) == fields, "invalid endpoint declaration")
        _path(config["api_key_file"])
        coord = _path(document["source"]["coordination_dir"])
        validated = OpenVikingConfig(config["endpoint"], "shape-only-not-a-key",
                                     config["root_uri"], coord).validate()
        _require(config["endpoint"] == validated.endpoint.lower(),
                 "endpoint must be lowercase canonical without trailing slash")
    coord = _path(document["source"]["coordination_dir"])
    _require(len(coord.parts) >= 5 and tuple(coord.parts[-3:]) == _COORD.parts,
             "coordination must use the owner root layout")
    _require(_endpoint_identity(document["source"]["endpoint"])
             != _endpoint_identity(document["restore"]["endpoint"]),
             "restore requires a different isolated endpoint")
    _require(document["source"]["root_uri"].rsplit("/", 1)[-1]
             == document["restore"]["root_uri"].rsplit("/", 1)[-1],
             "OVPack restore requires identical root leaf names")
    for field in ("max_pack_bytes", "max_entries", "max_unpacked_bytes"):
        _require(type(document[field]) is int and 0 < document[field] <= 2**63 - 1,
                 "invalid recovery capacity bound")
    gaps = document["uncovered"]
    _require(isinstance(gaps, list) and len(gaps) <= 1000, "invalid coverage declaration")
    seen = set()
    for gap in gaps:
        _require(isinstance(gap, dict) and set(gap) == {"dataset", "reason"}
                 and isinstance(gap["dataset"], str)
                 and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,95}", gap["dataset"])
                 and gap["dataset"] not in seen
                 and isinstance(gap["reason"], str) and 0 < len(gap["reason"]) <= 1000,
                 "invalid uncovered dataset")
        seen.add(gap["dataset"])
    raw = _encode(document)
    _require(len(raw) <= _SOURCES_LIMIT, "sources declaration exceeds bound")
    return pack._json(raw)  # Freeze caller-owned nested dictionaries.


def _read_private(path, limit):
    with pack._private_file(path) as stream:
        before = os.fstat(stream.fileno())
        _require(before.st_size <= limit, "private input exceeds bound")
        raw = stream.read(limit + 1)
        _require(len(raw) == before.st_size
                 and pack._file_state(before) == pack._file_state(os.fstat(stream.fileno())),
                 "private input changed")
        return raw


@_safe
def load_sources(path):
    """Open only the explicit private, single-link, nofollow JSON declaration."""
    return validate_sources(pack._json(_read_private(_path(path), _SOURCES_LIMIT)))


@_safe
def _validate_destination(document):
    """Shape only; key locators are never opened, resolved or statted here."""
    _require(isinstance(document, dict) and set(document) == {
        "schema", "endpoint", "root_uri", "api_key_file"}, "invalid destination fields")
    _require(document["schema"] == DESTINATION_SCHEMA, "unsupported destination schema")
    key_path = _path(document["api_key_file"])
    validated = OpenVikingConfig(document["endpoint"], "shape-only-not-a-key",
                                 document["root_uri"], key_path.parent).validate()
    _require(document["endpoint"] == validated.endpoint.lower(),
             "endpoint must be lowercase canonical without trailing slash")
    raw = _encode(document)
    _require(len(raw) <= _SOURCES_LIMIT, "destination declaration exceeds bound")
    return pack._json(raw)


@_safe
def load_destination(path):
    """Read only the private destination declaration, never its credential."""
    return _validate_destination(pack._json(_read_private(_path(path), _SOURCES_LIMIT)))


def _effective_sources(sources, destination):
    effective = deepcopy(sources)
    effective["restore"] = {key: value for key, value in destination.items() if key != "schema"}
    return validate_sources(effective)


@_safe
def destination_challenge(sources, manifest_sha256, destination):
    """Offline approval digest; does not read source/destination keys or a bundle."""
    sources = validate_sources(sources)
    destination = _validate_destination(destination)
    _require(isinstance(manifest_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", manifest_sha256),
             "invalid trusted manifest digest")
    _effective_sources(sources, destination)  # Same isolation and root-leaf rules.
    return _digest({"schema": "oc.openviking-destination-approval/1",
                    "manifest_sha256": manifest_sha256,
                    "source_identity_sha256": _identity(sources),
                    "original": sources["restore"], "destination": destination})


def _private_dir(path):
    with pack._parent(path / "probe") as (fd, _):
        info = os.fstat(fd)
        _require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
                 "owned mode-0700 directory required")


def _config(sources, role, coordination):
    declaration = sources[role]
    key_path = _path(declaration["api_key_file"])
    _private_dir(key_path.parent)
    raw = _read_private(key_path, 16384)
    # Accept one conventional final line ending; never trim arbitrary whitespace.
    key = raw.decode("ascii").removesuffix("\n").removesuffix("\r")
    return OpenVikingConfig(declaration["endpoint"], key, declaration["root_uri"],
                            coordination).validate()


def _output(target, sources, *other):
    target = _path(target)
    live = _path(sources["source"]["coordination_dir"]).parents[2]
    protected = [live, _path(sources["source"]["coordination_dir"]), *other]
    protected.extend(_path(sources[role]["api_key_file"]) for role in ("source", "restore"))
    _require(not any(owned._overlap(target, path) for path in protected),
             "recovery output overlaps protected material")
    _private_dir(target.parent)
    with pack._parent(target) as (fd, name):
        sql._absent(fd, name)
    return target


def _now():
    return datetime.now(timezone.utc).isoformat()


def _write(path, document, *, create=True):
    with pack._parent(path) as (fd, name):
        atomic_replace_at(fd, name, _encode(document), mode=0o600,
                          max_bytes=_MANIFEST_LIMIT, create_only=create)


def _pack_report(path, sources, root_uri):
    return validate_pack(path, expected_root=root_uri,
                         max_bytes=sources["max_pack_bytes"],
                         max_entries=sources["max_entries"],
                         max_unpacked_bytes=sources["max_unpacked_bytes"])


def _metadata(raw, uri):
    _require(isinstance(raw, dict) and type(raw.get("isDir")) is bool
             and type(raw.get("size")) is int and raw["size"] >= 0
             and raw.get("uri", uri) == uri, "invalid authority metadata")
    return raw["isDir"], raw["size"], _mtime(raw.get("modTime", raw.get("mtime")))


def _relations_absent(client, directory_uri):
    """One fixed public stat probe; runtime path guards intentionally forbid it.

    The directory URI is already validated by the inventory walk. Do not relax
    the client/runtime guards or read a relations body. Only HTTP 404 is absence.
    """
    try:
        client._request("GET", "/api/v1/fs/stat",
                        query={"uri": directory_uri + "/.relations.json"})
    except OpenVikingHTTPError as exc:
        if exc.status == 404:
            return
        raise
    raise RecoveryError("unsupported relations authority present")


def _inventory(client, sources):
    """Public raw ls: do not use Store.list's hidden-file filtering.

    Unsupported hidden names fail closed (including upstream-skipped relations).
    Exact provider-generated abstract/overview names are non-authoritative,
    including sidecars the provider creates under .oc-meta. Count
    these too, so a server cannot evade scan bounds with hidden/generated rows.
    Desk trash original_path is logical/relative; metadata is never rewritten.
    """
    root = client.config.root_uri
    inventory, seen, todo = {}, {""}, [("", None)]
    scanned, total = 1, 0
    while todo:
        relative, expected = todo.pop()
        uri = root + ("/" + relative if relative else "")
        before = _metadata(client.stat(uri), uri)
        _require(expected is None or before == expected, "authority listing changed")
        if not relative:
            _require(before[0], "authority root must be a directory")
        if before[0]:
            inventory[relative] = {"kind": "directory"}
            _relations_absent(client, uri)
            offset = 0
            while True:
                # One extra slot/page proves exhaustion at the configured cap.
                count = min(1000, sources["max_entries"] - scanned + 1)
                rows = client.ls(uri, limit=count, offset=offset)
                _require(isinstance(rows, list) and len(rows) <= count,
                         "invalid authority listing page")
                for raw in rows:
                    name = raw.get("name") if isinstance(raw, dict) else None
                    _require(isinstance(name, str) and "/" not in name,
                             "invalid authority listing name")
                    child = (relative + "/" if relative else "") + name
                    _require(pack._relative(child) == child and child not in seen,
                             "duplicate or unsafe authority listing")
                    seen.add(child)
                    scanned += 1
                    _require(scanned <= sources["max_entries"], "authority entry bound exceeded")
                    child_uri = root + "/" + child
                    metadata = _metadata(raw, child_uri)
                    if name in _GENERATED:
                        _require(not metadata[0] and metadata[1] <= MAX_FILE_BYTES,
                                 "unsupported generated authority entry")
                        continue
                    _require(normalize_path(child) == child, "unsupported authority path")
                    # A listing/stat type or size disagreement is not a snapshot.
                    _require(_metadata(client.stat(child_uri), child_uri) == metadata,
                             "authority listing changed")
                    todo.append((child, metadata))
                offset += len(rows)
                if len(rows) < count:
                    break
            # OV 0.4.20 filters these exact names even with show_all_hidden.
            # Two bounded public probes per visited directory, AFTER pagination.
            # Only 404 is absence; present unseen entries consume the scan cap.
            for name in sorted(_RESERVED):
                child = (relative + "/" if relative else "") + name
                if child in seen:
                    continue
                _require(pack._relative(child) == child and normalize_path(child) == child,
                         "unsupported authority path")
                child_uri = root + "/" + child
                try:
                    metadata = _metadata(client.stat(child_uri), child_uri)
                except FileNotFoundError:
                    continue
                scanned += 1
                _require(scanned <= sources["max_entries"], "authority entry bound exceeded")
                seen.add(child)
                _require(_metadata(client.stat(child_uri), child_uri) == metadata,
                         "authority listing changed")
                todo.append((child, metadata))
            _require(_metadata(client.stat(uri), uri) == before, "authority directory changed")
        else:
            _require(before[1] <= MAX_FILE_BYTES, "authority body exceeds runtime limit")
            total += before[1]
            _require(total <= sources["max_unpacked_bytes"], "authority byte bound exceeded")
            body = client.download(uri)
            _require(isinstance(body, bytes) and len(body) == before[1]
                     and _metadata(client.stat(uri), uri) == before,
                     "authority body changed")
            # Treat bodies as opaque bytes, including trashed documents that
            # legitimately mention provider URIs. Never rewrite user content.
            inventory[relative] = {"kind": "file", "size": len(body),
                                   "sha256": hashlib.sha256(body).hexdigest()}
    return {path: inventory[path] for path in sorted(inventory)}


def _plans(ledger, root_uri, sources):
    """Infer exact disjoint pack/raw coverage solely from the bounded ledger."""
    _require(isinstance(ledger, dict) and 0 < len(ledger) <= sources["max_entries"]
             and ledger.get("") == {"kind": "directory"}, "invalid source authority ledger")
    reserved, raw, raw_paths, total = [], [], set(), 0
    _require(all(isinstance(path, str) for path in ledger), "invalid authority path")
    for path in sorted(ledger, key=lambda path: (path.count("/"), path)):
        row = ledger[path]
        _require(pack._relative(path, root=True) == path
                 and normalize_path(path, allow_root=True) == path,
                 "unsupported authority path in envelope")
        _require(isinstance(row, dict), "invalid authority ledger row")
        if row.get("kind") == "directory":
            _require(row == {"kind": "directory"}, "invalid authority directory row")
        else:
            _require(set(row) == {"kind", "size", "sha256"} and row["kind"] == "file"
                     and type(row["size"]) is int and 0 <= row["size"] <= MAX_FILE_BYTES
                     and isinstance(row["sha256"], str)
                     and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]),
                     "invalid authority file row")
            total += row["size"]
        if path:
            _require(ledger.get(path.rpartition("/")[0]) == {"kind": "directory"},
                     "missing authority parent directory")
        is_reserved = path.rsplit("/", 1)[-1] in _RESERVED
        if path.rpartition("/")[0] in raw_paths or (is_reserved and (
                row["kind"] == "file" or ".oc-meta" in path.split("/")[:-1])):
            raw_paths.add(path)
            raw.append({"path": path, "kind": row["kind"],
                        "file": "raw-" + hashlib.sha256(path.encode("utf-8")).hexdigest()
                        + ".bin" if row["kind"] == "file" else None,
                        "size": row.get("size", 0), "sha256": row.get("sha256")})
        elif is_reserved:
            pack._root_name(root_uri + "/" + path)
            reserved.append(path)
    _require(total <= sources["max_unpacked_bytes"], "authority byte bound exceeded")
    reserved.sort(key=lambda path: (path.count("/"), path))
    packages = [{"path": "", "file": "content.ovpack"}] + [
        {"path": path, "file": f"supplement-{number:06d}.ovpack"}
        for number, path in enumerate(reserved, 1)]
    return packages, raw


def _package_plan(ledger, root_uri, sources):
    return _plans(ledger, root_uri, sources)[0]


def _partition(ledger, prefix):
    """Exclude every reserved boundary, including ALL raw material subtrees."""
    result = {}
    for path, row in ledger.items():
        if prefix and path != prefix and not path.startswith(prefix + "/"):
            continue
        relative = path[len(prefix) + 1:] if prefix and path != prefix else ("" if prefix else path)
        if not _RESERVED.intersection(relative.split("/")):
            result[relative] = row
    return result


def _remaining(sources, reports, raw_materials=()):
    """Global archive budgets, INCLUDING generated bodies and ZIP metadata.

    Fixed v3 has four ZIP members beyond files/directories: package directory,
    _ovpack directory, manifest and index. Never reset budgets per supplement.
    """
    raw_bytes = sum(item["size"] for item in raw_materials)
    used = {"max_pack_bytes": raw_bytes, "max_entries": len(raw_materials),
            "max_unpacked_bytes": raw_bytes}
    for report in reports:
        used["max_pack_bytes"] += report["pack_bytes"]
        used["max_entries"] += report["files"] + report["directories"] + 4
        used["max_unpacked_bytes"] += report["unpacked_bytes"]
    remaining = dict(sources)
    for field, count in used.items():
        _require(count <= sources[field], "combined package capacity bound exceeded")
        remaining[field] = sources[field] - count
    return remaining


def _package_union(packages, ledger, sources, root_uri, raw_materials):
    plan, raw_plan = _plans(ledger, root_uri, sources)
    _require(_encode(raw_materials) == _encode(raw_plan), "raw material plan mismatch")
    _require(isinstance(packages, list) and len(packages) == len(plan),
             "missing or unexpected supplemental package")
    union = {item["path"]: ledger[item["path"]] for item in raw_plan}
    reports = []
    for item, entry in zip(packages, plan):
        _require(isinstance(item, dict) and set(item) == {"path", "file", "report"}
                 and item["path"] == entry["path"] and item["file"] == entry["file"],
                 "unsafe supplemental package mapping")
        report, prefix = item["report"], entry["path"]
        uri = root_uri + ("/" + prefix if prefix else "")
        _require(report["root_uri"] == uri, "supplemental package root mismatch")
        content = report["content_inventory"]
        _require(content == _partition(ledger, prefix), "export omitted or changed source authority")
        for relative, row in content.items():
            path = (prefix + "/" + relative if relative else prefix) if prefix else relative
            if path in union:
                _require(relative == "" and row == union[path] == {"kind": "directory"},
                         "duplicate package authority")
            union[path] = row
        reports.append(report)
    _remaining(sources, reports, raw_plan)
    _require(union == ledger, "package union omitted or changed source authority")
    return {path: union[path] for path in sorted(union)}


@_safe
def package_inventory(document):
    """Union pack reports and exact raw plan; verify checks actual file integrity."""
    packages = [{"path": "", "file": "content.ovpack", "report": document["pack"]},
                *document["supplements"]]
    return _package_union(packages, document["source_ledger"], document["sources"],
                          document["sources"]["source"]["root_uri"], document["raw_materials"])


def _export_packages(config, directory, sources, ledger):
    plan, raw_plan = _plans(ledger, config.root_uri, sources)
    # Validate ALL roots before the first local export write/network mutation.
    configs = [replace(config, root_uri=config.root_uri + (
        "/" + item["path"] if item["path"] else "")).validate() for item in plan]
    packages = []
    for item, scoped in zip(plan, configs):
        limits = _remaining(sources, [entry["report"] for entry in packages], raw_plan)
        _require(all(limits[field] > 0 for field in (
            "max_pack_bytes", "max_entries", "max_unpacked_bytes")),
            "combined package capacity bound exceeded")
        path = directory / item["file"]
        transport = PackClient(scoped).export_pack(path, max_bytes=limits["max_pack_bytes"])
        report = _pack_report(path, limits, scoped.root_uri)
        _require(transport == {"bytes": report["pack_bytes"], "sha256": report["sha256"]},
                 "export receipt mismatch")
        _require(report["content_inventory"] == _partition(ledger, item["path"]),
                 "export omitted or changed source authority")
        packages.append({**item, "report": report})
        _remaining(sources, [entry["report"] for entry in packages], raw_plan)
    _package_union(packages, ledger, sources, config.root_uri, raw_plan)
    return packages


def _raw_remote(client, item):
    """Bounded public readback, also used immediately after each raw mutation."""
    uri = client.config.root_uri + "/" + item["path"]
    before = _metadata(client.stat(uri), uri)
    if item["kind"] == "directory":
        _require(before[0], "raw directory mismatch")
        return None
    _require(not before[0] and before[1] == item["size"] <= MAX_FILE_BYTES,
             "raw file metadata mismatch")
    body = client.download(uri)
    _require(isinstance(body, bytes) and len(body) == item["size"]
             and hashlib.sha256(body).hexdigest() == item["sha256"]
             and _metadata(client.stat(uri), uri) == before, "raw file readback mismatch")
    return body


def _raw_local(directory, item):
    """Only derived filenames; private/nofollow/single-link, at most 8 MiB."""
    with pack._private_file(directory / item["file"]) as stream:
        before = os.fstat(stream.fileno())
        _require(before.st_size == item["size"] <= MAX_FILE_BYTES,
                 "raw file size mismatch")
        body = stream.read(before.st_size)
        _require(len(body) == before.st_size and not stream.read(1)
                 and hashlib.sha256(body).hexdigest() == item["sha256"]
                 and pack._file_state(before) == pack._file_state(os.fstat(stream.fileno())),
                 "raw file integrity mismatch")
        return body


def _capture_raw(client, directory, materials):
    for item in materials:
        body = _raw_remote(client, item)
        if body is not None:
            with pack._private_file(directory / item["file"], create=True) as stream:
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())


def _restore_raw(client, bundle, materials):
    # Packages supply all non-raw parents first. Raw plan is depth/path ordered.
    # No Store initialization/retry path: the durable restore marker owns failure.
    for item in materials:
        uri = client.config.root_uri + "/" + item["path"]
        parent = uri.rpartition("/")[0]
        _require(_metadata(client.stat(parent), parent)[0], "restore parent is not a directory")
        body = _raw_local(bundle, item) if item["kind"] == "file" else None
        _absent_remote(client, uri)
        if body is None:
            client.mkdir(uri)
        else:
            client.batch_write(uri, body, create_only=True)
        _raw_remote(client, item)


def _identity(sources):
    source = sources["source"]
    return _digest({"endpoint": source["endpoint"], "root_uri": source["root_uri"]})


def _coverage():
    return {"scope": "configured-resources-subtree-authority-only",
            "production_gate": "blocked", "complete_oc_recovery": False,
            "excluded": ["provider-auth-and-model-configuration", "provider-private-state",
                         "watch-queue-runtime-state", "dense-vectors-and-generated-summaries",
                         "semantic-quality-and-business-probes", "other-owners-and-resources"]}


def _receipt(action, document, digest, *, anchored=False):
    return {"ok": True, "action": action, "manifest_sha256": digest,
            "payload_bytes": document["payload_bytes"], "backup_id": document["backup_id"],
            "scope": "configured-resources-subtree-authority-only", "production_gate": "blocked",
            "verification": "passed", "trusted_manifest": "matched" if anchored else "not-supplied",
            "restore": "readback-verified" if action == "restore" else "not-run",
            "business_probes": "not-run", "semantic_index": "not-verified",
            "complete_oc_recovery": False, "encryption": "external-required",
            "consistency": "operator-stop-and-drain-required"}


@_safe
def backup(root, sources, target, *, apply=False, source_stopped=False):
    """Create a sealed private envelope under an operator stop-and-drain window."""
    _require(apply is True and source_stopped is True,
             "apply and operator stop-and-drain assertion required")
    sources = validate_sources(sources)
    root = owned._absolute(_path(root), directory=True)
    coord = _path(sources["source"]["coordination_dir"])
    _require(coord == root / _COORD, "source coordination does not match owner root")
    target = _output(target, sources, root)
    config = _config(sources, "source", coord)
    store = OpenVikingStore(config)
    phases = {"started": _now()}
    # Real shared lock, not a mock mutex or a second backup lock. Never init source.
    with store.locked(shared=True):
        store._writable()
        binding_hash = _digest(store._identity())
        before = _inventory(store.client, sources)
        _, raw_materials = _plans(before, config.root_uri, sources)
        _remaining(sources, [], raw_materials)
        phases["inventory_before"] = _now()
        with owned._staging(target) as staging:
            packages = _export_packages(config, staging, sources, before)
            _capture_raw(store.client, staging, raw_materials)
            phases["pack_validated"] = _now()
            after = _inventory(store.client, sources)
            _require(before == after, "source authority changed during capture")
            store._require_binding()
            store._writable()
            _require(_digest(store._identity()) == binding_hash, "source binding changed")
            phases["inventory_after"] = _now()
            document = {"schema": SCHEMA, "backup_id": uuid.uuid4().hex,
                        "provider_version": "0.4.20", "sources": sources,
                        "source_identity_sha256": _identity(sources),
                        "source_ledger": before, "source_ledger_sha256": _digest(before),
                        "coordination": {"binding_identity_sha256": binding_hash,
                                         "state": "ready-no-pending",
                                         "operator_stop_and_drain": True},
                        "pack": packages[0]["report"], "supplements": packages[1:],
                        "raw_materials": raw_materials,
                        "payload_bytes": sum(item["report"]["pack_bytes"] for item in packages)
                        + sum(item["size"] for item in raw_materials),
                        "coverage": _coverage(), "phases": phases}
            _write(staging / "manifest.json", document)
            verified, digest = _verified(staging, sources, None)
            receipt = _receipt("backup", verified, digest)
        return receipt


def _verified(bundle, sources, expected):
    bundle = _path(bundle)
    _private_dir(bundle)
    raw = _read_private(bundle / "manifest.json", _MANIFEST_LIMIT)
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None:
        _require(isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected)
                 and expected == digest, "trusted manifest mismatch")
    document = pack._json(raw)
    _require(isinstance(document, dict) and set(document) == {
        "schema", "backup_id", "provider_version", "sources", "source_identity_sha256",
        "source_ledger", "source_ledger_sha256", "coordination", "pack", "supplements",
        "raw_materials", "payload_bytes", "coverage", "phases"},
        "invalid recovery manifest fields")
    _require(document["schema"] == SCHEMA and document["provider_version"] == "0.4.20"
             and isinstance(document["backup_id"], str)
             and re.fullmatch(r"[0-9a-f]{32}", document["backup_id"]), "invalid recovery identity")
    _require(_encode(validate_sources(document["sources"])) == _encode(sources)
             and document["source_identity_sha256"] == _identity(sources),
             "recovery sources mismatch")
    _require(document["coverage"] == _coverage(), "invalid coverage evidence")
    coordination = document["coordination"]
    _require(isinstance(coordination, dict) and set(coordination) == {
        "binding_identity_sha256", "state", "operator_stop_and_drain"}
        and isinstance(coordination["binding_identity_sha256"], str)
        and re.fullmatch(r"[0-9a-f]{64}", coordination["binding_identity_sha256"])
        and coordination["state"] == "ready-no-pending"
        and coordination["operator_stop_and_drain"] is True, "invalid coordination evidence")
    phases = document["phases"]
    names = ("started", "inventory_before", "pack_validated", "inventory_after")
    _require(isinstance(phases, dict) and set(phases) == set(names), "invalid capture phases")
    moments = []
    for name in names:
        _require(isinstance(phases[name], str) and len(phases[name]) <= 40,
                 "invalid capture timestamp")
        moment = datetime.fromisoformat(phases[name])
        _require(moment.tzinfo is not None and moment.utcoffset().total_seconds() == 0,
                 "capture timestamp must be UTC")
        moments.append(moment)
    _require(moments == sorted(moments), "capture phase order mismatch")
    ledger = document["source_ledger"]
    plan, raw_plan = _plans(ledger, sources["source"]["root_uri"], sources)
    _require(_encode(document["raw_materials"]) == _encode(raw_plan), "raw material plan mismatch")
    _require(isinstance(document["supplements"], list)
             and len(document["supplements"]) == len(plan) - 1,
             "missing or unexpected supplemental package")
    declared = [{"path": "", "file": "content.ovpack", "report": document["pack"]},
                *document["supplements"]]
    # Check mappings before accessing any declared filename or URI.
    for item, entry in zip(declared, plan):
        _require(isinstance(item, dict) and set(item) == {"path", "file", "report"}
                 and item["path"] == entry["path"] and item["file"] == entry["file"],
                 "unsafe supplemental package mapping")
    with pack._parent(bundle / "probe") as (fd, _):
        _require(set(os.listdir(fd)) == {"manifest.json", *(item["file"] for item in plan),
                                        *(item["file"] for item in raw_plan if item["file"] is not None)},
                 "unexpected recovery envelope members")
    _remaining(sources, [], raw_plan)
    for item in raw_plan:
        if item["file"] is not None:
            _raw_local(bundle, item)
    packages = []
    for item, entry in zip(declared, plan):
        limits = _remaining(sources, [part["report"] for part in packages], raw_plan)
        _require(all(limits[field] > 0 for field in (
            "max_pack_bytes", "max_entries", "max_unpacked_bytes")),
            "combined package capacity bound exceeded")
        uri = sources["source"]["root_uri"] + ("/" + entry["path"] if entry["path"] else "")
        report = _pack_report(bundle / entry["file"], limits, uri)
        _require(_encode(item["report"]) == _encode(report), "pack report mismatch")
        packages.append({**entry, "report": report})
    union = _package_union(packages, ledger, sources, sources["source"]["root_uri"], raw_plan)
    _require(document["source_ledger_sha256"] == _digest(union), "source authority ledger mismatch")
    _require(type(document["payload_bytes"]) is int and document["payload_bytes"]
             == sum(item["report"]["pack_bytes"] for item in packages)
             + sum(item["size"] for item in raw_plan),
             "combined payload byte count mismatch")
    return document, digest


@_safe
def verify(bundle, sources, *, expected_manifest_sha256=None):
    """Offline: neither credential nor source/restore endpoint is accessed.

    Without an external manifest anchor this proves integrity, not authenticity.
    Restore deliberately requires the anchor, even though this API can inspect
    a just-created owner envelope without one.
    """
    sources = validate_sources(sources)
    document, digest = _verified(bundle, sources, expected_manifest_sha256)
    return _receipt("verify", document, digest, anchored=expected_manifest_sha256 is not None)


def _absent_remote(client, uri=None):
    try:
        client.stat(uri or client.config.root_uri)
    except FileNotFoundError:
        return
    raise RecoveryError("restore remote root already exists")


def _restore_marker(target, document, digest, state, destination_evidence=None):
    return {"schema": "oc.openviking-restore-state/1", "state": state,
            "backup_id": document["backup_id"], "manifest_sha256": digest,
            "updated_at": _now(), "production_gate": "blocked",
            "readback": "passed" if state == "SUCCEEDED" else "not-activated",
            "automatic_retry": False, **(destination_evidence or {})}


class _ExistingRootClient:
    """Activation may check the verified root, but must never recreate lost data."""
    def __init__(self, client):
        self.config, self.client = client.config, client

    def stat(self, uri):
        try:
            return self.client.stat(uri)
        except FileNotFoundError:
            raise RecoveryError("verified restore root disappeared before activation") from None

    def mkdir(self, uri):
        raise RecoveryError("recovery activation must not create remote data")


@_safe
def restore(bundle, sources, target, *, apply=False, expected_manifest_sha256=None,
            destination=None, destination_approval=None):
    """Import once into a separate instance, then read back before activation.

    Local failure evidence and any remote partial data are NEVER auto-removed.
    Source credentials/coordination/service may be completely lost. Re-export
    goes to an owned temporary directory, not provider-private storage.
    """
    _require(apply is True, "explicit restore apply required")
    _require(expected_manifest_sha256 is not None, "restore requires trusted manifest anchor")
    sources = validate_sources(sources)
    effective_sources = sources
    destination_evidence = {}
    protected = []
    if destination is not None:
        destination = _validate_destination(destination)
        challenge = destination_challenge(sources, expected_manifest_sha256, destination)
        if not isinstance(destination_approval, str) or destination_approval != challenge:
            error = RecoveryError("destination approval required")
            error.approval_sha256 = challenge
            raise error
        effective_sources = _effective_sources(sources, destination)
        protected.append(_path(destination["api_key_file"]))
        destination_evidence = {"destination_sha256": _digest(destination),
                                "destination_approval_sha256": challenge}
    else:
        _require(destination_approval is None, "destination declaration required")
    bundle = _path(bundle)
    document, digest = _verified(bundle, sources, expected_manifest_sha256)
    target = _output(target, sources, bundle, *protected)
    config = _config(effective_sources, "restore", target / _COORD)
    client = OpenVikingClient(config)
    _absent_remote(client)
    # Atomically publish a durable PENDING shell BEFORE even the temp upload.
    # No staging context owns target after this point, so failures retain it.
    with owned._staging(target) as staging:
        _write(staging / "restore-state.json",
               _restore_marker(target, document, digest, "PENDING", destination_evidence))
    store = None
    try:
        # Validate once more after acquisition/preflight, immediately before upload.
        current, current_digest = _verified(bundle, sources, expected_manifest_sha256)
        _require(current_digest == digest and current == document, "restore envelope changed")
        packages = [{"path": "", "file": "content.ovpack", "report": document["pack"]},
                    *document["supplements"]]
        # Plan order is depth then path: an ordinary parent must have arrived
        # in an earlier package. Each import is ONCE, on_conflict=fail.
        for item in packages:
            uri = config.root_uri + ("/" + item["path"] if item["path"] else "")
            scoped = replace(config, root_uri=uri).validate()
            transfer = PackClient(scoped)
            if item["path"]:
                parent = uri.rpartition("/")[0]
                _require(_metadata(client.stat(parent), parent)[0], "restore parent is not a directory")
            _absent_remote(client, uri)
            upload = transfer.temp_upload(bundle / item["file"], max_bytes=item["report"]["pack_bytes"])
            _absent_remote(client, uri)
            result = transfer.import_pack(upload)
            _require(result == {"uri": uri}, "import root mismatch")
        _restore_raw(client, bundle, document["raw_materials"])
        with tempfile.TemporaryDirectory(prefix=".readback-", dir=target) as scratch:
            authority = document["source_ledger"]
            _require(_inventory(client, effective_sources) == authority,
                     "restored public authority mismatch")
            readback = _export_packages(config, Path(scratch), effective_sources, authority)
            for item in document["raw_materials"]:
                _raw_remote(client, item)
            _require(_inventory(client, effective_sources) == authority,
                     "restored public authority changed during readback")
        _write(target / "recovery-evidence.json", {
            "schema": "oc.openviking-recovery-evidence/1", "backup_id": document["backup_id"],
            "manifest_sha256": digest, "source_ledger_sha256": _digest(authority),
            "target_identity_sha256": _digest({"endpoint": config.endpoint, "root_uri": config.root_uri}),
            "target_pack_sha256": readback[0]["report"]["sha256"],
            "target_packages": [{"path": item["path"], "sha256": item["report"]["sha256"]}
                                for item in readback], "readback": "passed",
            "raw_materials_sha256": _digest(document["raw_materials"]),
            "readback_at": _now(), "production_gate": "blocked", "business_probes": "not-run",
            **destination_evidence})
        # No old binding/pending records are imported. Only now may initialize
        # create the isolated target's fresh coordination identity.
        store = OpenVikingStore(config, client=_ExistingRootClient(client))
        store.initialize()
        _write(
            target / "restore-state.json",
            _restore_marker(target, document, digest, "SUCCEEDED", destination_evidence),
            create=False,
        )
    except BaseException:
        # If initialization/final fsync failed AFTER writing binding, quarantine
        # it rather than leaving a failed local restore runtime-active. Never
        # remove evidence or attempt another remote mutation.
        if store is not None:
            try:
                with store._coord.locked():
                    binding = store._record("binding.json")
                    if binding is not None:
                        binding["state"] = "recovery-failed"
                        store._save("binding.json", binding)
            except Exception:
                pass  # PENDING remains authoritative; hardware failures need operator inspection.
        try:
            _write(
                target / "restore-state.json",
                _restore_marker(target, document, digest, "FAILED", destination_evidence),
                create=False,
            )
        except Exception:
            pass  # Never erase the durable original PENDING marker.
        raise RecoveryError("restore failed; target retained for manual inspection") from None
    return _receipt("restore", document, digest, anchored=True)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RecoveryError("invalid recovery arguments")


def main(argv=None):
    """Fixed JSON stdout; argparse/errors never echo user input or upstream text."""
    action = "invalid"
    try:
        parser = _Parser(description="Private stopped-source OpenViking owner recovery")
        parser.add_argument("action", choices=("backup", "verify", "restore"))
        parser.add_argument("--root", required=True)
        parser.add_argument("--sources", required=True)
        parser.add_argument("--target")
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--source-stopped", action="store_true",
                            help="assert ALL writers and provider jobs are stopped and drained")
        parser.add_argument("--expected-manifest-sha256")
        parser.add_argument("--restore-destination")
        parser.add_argument("--approve-destination")
        args = parser.parse_args(argv)
        action = args.action
        _require(action == "restore" or (args.restore_destination is None
                  and args.approve_destination is None), "destination arguments require restore")
        _require(args.restore_destination is not None or args.approve_destination is None,
                  "destination declaration required")
        sources = load_sources(args.sources)
        if action == "backup":
            _require(args.target is not None and args.expected_manifest_sha256 is None,
                     "invalid backup arguments")
            result = backup(args.root, sources, args.target, apply=args.apply,
                            source_stopped=args.source_stopped)
        elif action == "verify":
            _require(args.target is None and not args.apply and not args.source_stopped,
                     "invalid verify arguments")
            result = verify(args.root, sources, expected_manifest_sha256=args.expected_manifest_sha256)
        else:
            _require(args.target is not None and not args.source_stopped, "invalid restore arguments")
            destination = None
            if args.restore_destination is not None:
                destination = load_destination(args.restore_destination)
            result = restore(
                args.root, sources, args.target, apply=args.apply,
                expected_manifest_sha256=args.expected_manifest_sha256,
                destination=destination, destination_approval=args.approve_destination,
            )
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as exc:
        result = {"ok": False, "action": action, "manifest_sha256": None,
                  "payload_bytes": 0, "backup_id": None, "status": "rejected",
                  "scope": "configured-resources-subtree-authority-only",
                  "production_gate": "blocked"}
        approval = getattr(exc, "approval_sha256", None) if isinstance(exc, RecoveryError) else None
        if isinstance(approval, str) and re.fullmatch(r"[0-9a-f]{64}", approval):
            result["required_destination_approval_sha256"] = approval
        print(json.dumps(result, sort_keys=True))
        return 1


__all__ = ["RecoveryError", "load_sources", "validate_sources", "backup", "verify", "restore",
           "load_destination", "destination_challenge", "package_inventory", "main"]


if __name__ == "__main__":
    raise SystemExit(main())