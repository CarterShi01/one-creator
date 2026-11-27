"""Space's archive profile over the common bounded ZIP reader."""

from oc_app.platform.archive import ArchiveLimits, read_archive as _read_archive, write_archive
from collections.abc import Iterable
import json
from typing import IO


SPACE_FORMAT = "oc.space/v2"
SPACE_MARKER = "SPACE-FORMAT"
SPACE_PREFIX = "space-v2/"


def read_archive(data: bytes, limits: ArchiveLimits = ArchiveLimits()) -> dict[str, bytes]:
    return _read_archive(
        data, limits,
        wrapper_roots=frozenset({"projects", "team", "work", "agents", ".oc"}),
        ignore_metadata=True,
    )

def write_space_archive(files: Iterable[tuple[str, bytes]], limits: ArchiveLimits = ArchiveLimits()) -> IO[bytes]:
    def wrapped():
        yield SPACE_MARKER, (SPACE_FORMAT + "\n").encode("ascii")
        for path, body in files:
            yield SPACE_PREFIX + path, body
    return write_archive(wrapped(), limits=limits)


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate space manifest field")
        value[key] = item
    return value


def read_space_archive(data: bytes, limits: ArchiveLimits = ArchiveLimits()) -> dict[str, bytes]:
    files = _read_archive(
        data, limits,
        wrapper_roots=frozenset({"projects", "team", "work", "agents", ".oc", "space-v2", SPACE_MARKER}),
        ignore_metadata=True,
    )
    versioned = SPACE_MARKER in files
    if versioned:
        if files[SPACE_MARKER] != (SPACE_FORMAT + "\n").encode("ascii"):
            raise ValueError("unsupported space archive version")
        if any(not path.startswith(SPACE_PREFIX) for path in files if path != SPACE_MARKER):
            raise ValueError("mixed legacy and versioned space archive")
        files = {path[len(SPACE_PREFIX):]: body for path, body in files.items() if path != SPACE_MARKER}
        if ".oc/manifest.json" not in files:
            raise ValueError("versioned space archive requires its manifest")
    elif any(path.startswith(SPACE_PREFIX) for path in files):
        raise ValueError("versioned space archive is missing its format marker")
    raw = files.get(".oc/manifest.json")
    if raw is not None:
        try:
            manifest = json.loads(raw, object_pairs_hook=_unique_object)
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
            raise ValueError("invalid space archive manifest") from error
        if not isinstance(manifest, dict) or manifest.get("format") not in {"oc.space/v1", SPACE_FORMAT}:
            raise ValueError("unsupported space archive manifest")
        if (manifest["format"] == SPACE_FORMAT) != versioned:
            raise ValueError("space archive marker and manifest version disagree")
    return files

__all__ = ["ArchiveLimits", "read_archive", "write_archive", "read_space_archive",
           "write_space_archive", "SPACE_FORMAT"]
