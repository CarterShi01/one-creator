"""Space's archive profile over the common bounded ZIP reader."""

from oc_app.platform.archive import ArchiveLimits, read_archive as _read_archive, write_archive


def read_archive(data: bytes, limits: ArchiveLimits = ArchiveLimits()) -> dict[str, bytes]:
    return _read_archive(
        data, limits,
        wrapper_roots=frozenset({"projects", "team", "work", "agents", ".oc"}),
        ignore_metadata=True,
    )


__all__ = ["ArchiveLimits", "read_archive", "write_archive"]
