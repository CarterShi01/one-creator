"""Immutable, bounded resource packages; domain owners interpret metadata."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
import math
import mimetypes
import re
import unicodedata
import zipfile

from .archive import ArchiveLimits, read_archive, write_archive


SCHEMA = "oc.resource-package/1"
MANIFEST_PATH = ".oc/resource-package.json"
MAX_PACKAGE_BYTES = 8 * 1024 * 1024
MAX_EXPANDED_BYTES = 32 * 1024 * 1024
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_FILES = 2000
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_JSON_DEPTH = 64
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_INVALID_PATH = re.compile(r'[\x00-\x1f<>:"|?*\\]')
_DEVICE = re.compile(r"^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)


class ResourcePackageError(ValueError):
    pass


def digest_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def package_path(value: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise ResourcePackageError("package_path_invalid")
    if value != unicodedata.normalize("NFC", value) or _INVALID_PATH.search(value):
        raise ResourcePackageError("package_path_not_portable")
    parts = value.split("/")
    if any(part in {"", ".", ".."} or part.endswith((" ", "."))
           or _DEVICE.match(part) for part in parts):
        raise ResourcePackageError("package_path_not_portable")
    if parts[0].casefold() == ".oc":
        raise ResourcePackageError("package_path_reserved")
    return value


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        _json_value(key)
        if key in result:
            raise ResourcePackageError("package_duplicate_json_key")
        result[key] = value
    return result


def _number(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ResourcePackageError("package_json_number_invalid")
    return result


def _json_value(value: object, depth: int = 0) -> None:
    if depth > MAX_JSON_DEPTH:
        raise ResourcePackageError("package_json_structure_too_deep")
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as error:
            raise ResourcePackageError("package_json_text_invalid") from error
        return
    if isinstance(value, dict):
        children = value.values()
    elif isinstance(value, (list, tuple)):
        children = value
    else:
        return
    for child in children:
        _json_value(child, depth + 1)


def _source(value: object) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != {"ref", "title", "revision"}:
        raise ResourcePackageError("package_source_invalid")
    if any(not isinstance(item, str) or not item or len(item) > 1000
           for item in value.values()):
        raise ResourcePackageError("package_source_invalid")
    return dict(value)


def _dependencies(value: object) -> list[dict]:
    if not isinstance(value, list) or len(value) > 256:
        raise ResourcePackageError("package_dependencies_invalid")
    result: list[dict] = []
    seen: set[str] = set()
    for item in value:
        if (not isinstance(item, dict) or set(item) != {"ref", "version", "required"}
                or not isinstance(item["ref"], str) or not item["ref"]
                or len(item["ref"]) > 500 or type(item["required"]) is not bool
                or (item["version"] is not None and not isinstance(item["version"], str))
                or item["ref"] in seen):
            raise ResourcePackageError("package_dependencies_invalid")
        seen.add(item["ref"])
        result.append(dict(item))
    return result


@dataclass(frozen=True, slots=True)
class ResourcePackage:
    data: bytes
    manifest: dict
    files: Mapping[str, bytes]

    @property
    def digest(self) -> str:
        return digest_of(self.data)

    @property
    def size(self) -> int:
        return len(self.data)

    def attachment(self) -> dict:
        source = self.manifest["source"]
        return {
            "name": f"{self.manifest['kind']}-{self.digest[:12]}.oc.zip",
            "digest": self.digest, "size": self.size,
            "file_count": len(self.files), "files": self.manifest["files"],
            "source_ref": source["ref"], "source_revision": source["revision"],
        }


def build_resource_package(
    *, kind: str, source: dict[str, str], files: Mapping[str, bytes],
    metadata: dict, created_at: str, dependencies: Sequence[dict] = (),
    excluded: Sequence[str] = (),
) -> ResourcePackage:
    if not isinstance(kind, str) or kind not in {"project", "team"}:
        raise ResourcePackageError("package_kind_invalid")
    _source(source)
    if not isinstance(metadata, dict) or not isinstance(created_at, str) or not created_at:
        raise ResourcePackageError("package_metadata_invalid")
    dependencies = _dependencies(list(dependencies))
    if (not isinstance(excluded, (list, tuple)) or len(excluded) > MAX_FILES
            or any(not isinstance(path, str) or len(path) > 1024 for path in excluded)):
        raise ResourcePackageError("package_excluded_invalid")
    if len(files) > MAX_FILES:
        raise ResourcePackageError("package_too_many_files")
    entries = []
    folded: set[str] = set()
    total = 0
    for path, data in sorted(files.items()):
        package_path(path)
        if path.casefold() in folded:
            raise ResourcePackageError("package_path_collision")
        folded.add(path.casefold())
        if not isinstance(data, bytes) or len(data) > MAX_FILE_BYTES:
            raise ResourcePackageError("package_file_too_large")
        total += len(data)
        if total > MAX_EXPANDED_BYTES:
            raise ResourcePackageError("package_expanded_too_large")
        entries.append({
            "path": path, "size": len(data), "sha256": digest_of(data),
            "media_type": mimetypes.guess_type(path)[0] or "application/octet-stream",
        })
    manifest = {
        "schema": SCHEMA, "kind": kind, "source": source, "metadata": metadata,
        "created_at": created_at, "files": entries, "dependencies": dependencies,
        "excluded": list(excluded),
    }
    _json_value(manifest)
    try:
        encoded = json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError, UnicodeEncodeError) as error:
        raise ResourcePackageError("package_metadata_not_json") from error
    if len(encoded) > MAX_MANIFEST_BYTES:
        raise ResourcePackageError("package_manifest_too_large")
    with write_archive([(MANIFEST_PATH, encoded), *sorted(files.items())]) as handle:
        raw = handle.read(MAX_PACKAGE_BYTES + 1)
    if len(raw) > MAX_PACKAGE_BYTES:
        raise ResourcePackageError("package_too_large")
    return read_resource_package(raw)


def read_resource_package(data: bytes) -> ResourcePackage:
    if not isinstance(data, bytes) or len(data) > MAX_PACKAGE_BYTES:
        raise ResourcePackageError("package_too_large")
    try:
        files = read_archive(data, ArchiveLimits(
            max_files=MAX_FILES + 1, max_file_bytes=MAX_FILE_BYTES,
            max_total_bytes=MAX_EXPANDED_BYTES + MAX_MANIFEST_BYTES,
        ))
    except (ValueError, zipfile.BadZipFile, RuntimeError) as error:
        raise ResourcePackageError(f"package_archive_invalid: {error}") from error
    encoded = files.pop(MANIFEST_PATH, None)
    if encoded is None or len(encoded) > MAX_MANIFEST_BYTES:
        raise ResourcePackageError("package_manifest_missing_or_large")
    try:
        manifest = json.loads(encoded, object_pairs_hook=_object,
                              parse_constant=_number, parse_float=_number)
        _json_value(manifest)
    except ResourcePackageError:
        raise
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise ResourcePackageError("package_manifest_invalid") from error
    expected = {"schema", "kind", "source", "metadata", "created_at", "files",
                "dependencies", "excluded"}
    if (not isinstance(manifest, dict) or set(manifest) != expected
            or manifest["schema"] != SCHEMA or not isinstance(manifest["kind"], str)
            or manifest["kind"] not in {"project", "team"}
            or not isinstance(manifest["metadata"], dict)
            or not isinstance(manifest["created_at"], str)):
        raise ResourcePackageError("package_manifest_invalid")
    _source(manifest["source"])
    _dependencies(manifest["dependencies"])
    excluded = manifest["excluded"]
    if (not isinstance(excluded, list) or len(excluded) > MAX_FILES
            or any(not isinstance(item, str) or len(item) > 1024 for item in excluded)):
        raise ResourcePackageError("package_excluded_invalid")
    entries = manifest["files"]
    if not isinstance(entries, list) or len(entries) != len(files) or len(entries) > MAX_FILES:
        raise ResourcePackageError("package_file_manifest_mismatch")
    seen: set[str] = set()
    folded: set[str] = set()
    total = 0
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"path", "size", "sha256", "media_type"}:
            raise ResourcePackageError("package_file_manifest_invalid")
        path = package_path(entry["path"])
        if path in seen or path.casefold() in folded:
            raise ResourcePackageError("package_path_collision")
        seen.add(path)
        folded.add(path.casefold())
        content = files.get(path)
        if (content is None or type(entry["size"]) is not int or entry["size"] < 0
                or entry["size"] != len(content) or len(content) > MAX_FILE_BYTES
                or not isinstance(entry["sha256"], str)
                or not _DIGEST.fullmatch(entry["sha256"])
                or digest_of(content) != entry["sha256"]
                or not isinstance(entry["media_type"], str)
                or len(entry["media_type"]) > 200):
            raise ResourcePackageError("package_file_integrity_failed")
        total += len(content)
    if total > MAX_EXPANDED_BYTES or seen != set(files):
        raise ResourcePackageError("package_file_manifest_mismatch")
    return ResourcePackage(data, manifest, files)


__all__ = [
    "MAX_PACKAGE_BYTES", "MAX_FILE_BYTES", "MAX_FILES", "SCHEMA",
    "ResourcePackage", "ResourcePackageError", "build_resource_package",
    "digest_of", "package_path", "read_resource_package",
]
