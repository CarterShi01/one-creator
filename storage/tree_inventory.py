"""Read-only inventory and digests for frozen file recovery sources."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat

from .adapters.filesystem import DirectoryBoundary, normalize_relative_path, is_reserved_name
from .files import open_file_at


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _facts(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, info.st_mode, info.st_uid, info.st_gid)


def inventory(root: Path, *, internal=False):
    """Read-only nofollow snapshot, WITHOUT FileStore's writable lock.

    Frozen sources only: detects in-flight drift, not a live native snapshot.
    atime may change. ACL/xattrs and hardlink topology need separate review.
    """
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("explicit absolute root without traversal required")
    try:
        boundary = DirectoryBoundary(root)
    except FileNotFoundError:
        return {"exists": False, "identity": None, "root_mode": None,
            "root_uid": None, "root_gid": None, "entries": {}}
    rows = {}

    def walk(fd, prefix=""):
        before = os.fstat(fd)
        names = sorted(os.listdir(fd))
        for name in names:
            path = prefix + name
            if not internal and name == ".git":
                raise ValueError("Git repository metadata is native custody; explicit owner review required")
            if not internal and is_reserved_name(name):
                if path == ".oc-storage":
                    with boundary.open_dir((name,)) as meta:
                        if set(os.listdir(meta)) - {"write.lock", "trash", "context-import.json"}:
                            raise ValueError("unreconciled internal Storage material")
                        try:
                            with boundary.open_dir((name, "trash")) as trash:
                                if os.listdir(trash):
                                    raise ValueError("nonempty trash requires recovery review before cutover")
                        except FileNotFoundError:
                            pass
                    continue
                raise ValueError("unreconciled reserved/temp material")
            if not internal and normalize_relative_path(path) != path:
                raise ValueError("noncanonical path requires explicit mapping review")
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            DirectoryBoundary.reject_symlink(info, path)
            record = {"mode": stat.S_IMODE(info.st_mode), "uid": info.st_uid,
                      "gid": info.st_gid, "mtime_ns": info.st_mtime_ns,
                      "identity": [info.st_dev, info.st_ino], "ctime_ns": info.st_ctime_ns}
            if stat.S_ISDIR(info.st_mode):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    if _facts(os.fstat(child)) != _facts(info):
                        raise ValueError("directory drift")
                    if not internal and os.listxattr(child):
                        raise ValueError("directory ACL/xattrs unsupported; owner review required")
                    record.update(kind="directory", size=0, sha256=None)
                    rows[path] = record
                    walk(child, path + "/")
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                if info.st_nlink != 1 and not internal:
                    raise ValueError("hardlink topology needs explicit review")
                with open_file_at(fd, name) as stream:
                    if not internal and os.listxattr(stream.fileno()):
                        raise ValueError("ACL/xattr migration unsupported; owner review required")
                    h = hashlib.sha256()
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        h.update(block)
                    if _facts(os.fstat(stream.fileno())) != _facts(info):
                        raise ValueError("file drift during inventory")
                record.update(kind="file", size=info.st_size, sha256=h.hexdigest())
                rows[path] = record
            else:
                raise ValueError("special files unsupported")
        if _facts(os.fstat(fd)) != _facts(before) or sorted(os.listdir(fd)) != names:
            raise ValueError("directory drift during inventory")

    with boundary.open_dir() as fd:
        info = os.fstat(fd)
        if not internal and os.listxattr(fd):
            raise ValueError("root ACL/xattrs unsupported; owner review required")
        walk(fd)
        return {"exists": True, "identity": [info.st_dev, info.st_ino],
            "root_mode": stat.S_IMODE(info.st_mode), "root_uid": info.st_uid,
            "root_gid": info.st_gid, "entries": rows}