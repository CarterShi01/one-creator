"""Bounded, traversal-safe ZIP encoding shared by owner adapters."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import io
import stat
import tempfile
from typing import IO
import zipfile


@dataclass(frozen=True, slots=True)
class ArchiveLimits:
    max_files: int = 50_000
    max_file_bytes: int = 8 * 1024 * 1024
    max_total_bytes: int = 1024 * 1024 * 1024


def write_archive(files: Iterable[tuple[str, bytes]], *, limits: ArchiveLimits | None = None) -> IO[bytes]:
    """A rewound zip of ``(path, bytes)`` pairs, spooled to disk past 64 MiB."""
    handle = tempfile.SpooledTemporaryFile(max_size=64 * 1024 * 1024)
    try:
        seen: set[str] = set()
        total = 0
        with zipfile.ZipFile(handle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path, data in files:
                if limits is not None:
                    safe = _safe(path)
                    if safe is None or safe != path or path in seen:
                        raise ValueError(f"unsafe or duplicate archive output path: {path[:200]}")
                    seen.add(path)
                    total += len(data)
                    if len(seen) > limits.max_files or len(data) > limits.max_file_bytes or total > limits.max_total_bytes:
                        raise ValueError("archive output exceeds its file or byte budget")
                info = zipfile.ZipInfo(path, date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                archive.writestr(info, data)
        handle.seek(0)
        return handle
    except BaseException:
        handle.close()
        raise


def _safe(name: str) -> str | None:
    """The archive member's space path, or None for a folder entry."""
    path = name.replace("\\", "/")
    if path.endswith("/"):
        return None
    parts = path.split("/")
    if path.startswith("/") or (parts and ":" in parts[0]) or any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"unsafe archive path: {name[:200]}")
    return path


def read_archive(
    data: bytes, limits: ArchiveLimits = ArchiveLimits(), *,
    wrapper_roots: frozenset[str] | None = None,
    ignore_metadata: bool = False,
) -> dict[str, bytes]:
    """Every regular file in a zip, refusing traversal, links and oversized content.

    Owners may request removal of a single wrapping folder, preserving their
    own known root names. Package readers omit that option.
    """
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise ValueError("the import file is not a zip archive") from error
    members = [info for info in archive.infolist() if not info.is_dir()]
    if len(members) > limits.max_files:
        raise ValueError(f"the archive has more than {limits.max_files} files")
    total = 0
    files: dict[str, bytes] = {}
    for info in members:
        mode = info.external_attr >> 16
        if mode and stat.S_ISLNK(mode):
            raise ValueError(f"links are not allowed in an import: {info.filename[:200]}")
        path = _safe(info.filename)
        if path is None or (ignore_metadata and (
            path.split("/")[-1] in (".DS_Store", "Thumbs.db") or path.startswith("__MACOSX/")
        )):
            continue
        if info.file_size > limits.max_file_bytes:
            raise ValueError(f"file exceeds 8 MiB: {path[:200]}")
        total += info.file_size
        if total > limits.max_total_bytes:
            raise ValueError("the archive expands beyond 1 GiB")
        with archive.open(info) as member:
            content = member.read(limits.max_file_bytes + 1)
        if len(content) > limits.max_file_bytes:
            raise ValueError(f"file exceeds 8 MiB: {path[:200]}")
        if path in files:
            raise ValueError(f"duplicate archive path: {path[:200]}")
        files[path] = content
    roots = {path.split("/", 1)[0] for path in files}
    if wrapper_roots is not None and len(roots) == 1 and not roots & wrapper_roots:
        root = roots.pop() + "/"
        files = {path[len(root):]: content for path, content in files.items() if path.startswith(root)}
    return files


__all__ = ["ArchiveLimits", "read_archive", "write_archive"]
