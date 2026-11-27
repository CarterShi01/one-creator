"""Change history of space files, kept as plain files inside the space itself.

Layout under the shared content root (the space folder)::

    content/.oc/history/log/<YYYY-MM-DD>.jsonl   one JSON entry per line
    content/.oc/history/objects/<ab>/<sha256>    file contents by digest
    content/.oc/history/sequences/<ab>/<hash>    per-path causal order

Entries record who changed which space path, how, and the content digest
before and after. Contents are stored once per digest, so any recorded version
can be read back or restored. The history is evidence for people; it grants no
permission and is not a second authority for the files themselves.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from storage import FileConflict

LOG_ROOT = "content/.oc/history/log"
OBJECT_ROOT = "content/.oc/history/objects"
_SEQUENCE_ROOT = "content/.oc/history/sequences"
_DAY_LIMIT = 8 * 1024 * 1024


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def digest_of(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _touches(entry: dict[str, Any], prefix: str) -> bool:
    if not prefix:
        return True
    return any(isinstance(path, str) and (path == prefix or path.startswith(prefix + "/"))
               for path in (entry.get("path"), entry.get("target")))


class FileHistory:
    """Append-only, per-day JSONL log plus a content-addressed object store."""

    def __init__(self, store: Any, *, clock: Callable[[], str] | None = None) -> None:
        if store.prefix:
            raise ValueError("File history requires the shared root Store")
        self.store = store
        self.log = store.scope(LOG_ROOT)
        self.objects = store.scope(OBJECT_ROOT)
        self.clock = clock or _utc_now
        self.operations: Any = None

    # -- contents ----------------------------------------------------------

    @staticmethod
    def _object_path(digest: str) -> str:
        algorithm, _, value = digest.partition(":")
        if algorithm != "sha256" or len(value) != 64 or not all(c in "0123456789abcdef" for c in value):
            raise ValueError("invalid content digest")
        return f"{value[:2]}/{value}"

    def keep(self, data: bytes) -> str:
        """Store one content version (idempotent) and return its digest."""
        digest = digest_of(data)
        path = self._object_path(digest)
        try:
            self.objects.stat(path, hash_content=False)
        except FileNotFoundError:
            try:
                self.objects.write(path, data, create_only=True)
            except (FileConflict, FileExistsError):
                pass  # stored concurrently: same digest, same bytes
        return digest

    def keep_file(self, files: Any, path: str) -> str | None:
        """Store the current bytes of a file in ``files``; None if not a whole file."""
        try:
            row = files.read(path, byte_budget=self.store.max_file_bytes)
        except (FileNotFoundError, IsADirectoryError):
            return None
        if row.get("truncated"):
            return None
        return self.keep(bytes(row["data"]))

    def content(self, digest: str) -> bytes:
        row = self.objects.read(self._object_path(digest), byte_budget=self.store.max_file_bytes)
        if row.get("truncated"):
            raise ValueError("stored history version exceeds its content budget")
        data = bytes(row["data"])
        if digest_of(data) != digest:
            raise ValueError("stored history content does not match its digest")
        return data

    # -- log ---------------------------------------------------------------

    def reserve_order(self, path: str, target: str | None = None) -> int:
        """Allocate a per-path causal order before touching the business file.

        A repaired append can arrive after a newer writer. Append position or a
        wall clock must not then make that older recovered version the head.
        Per-path counters avoid exposing activity counts of unrelated resources.
        """
        keys = [hashlib.sha256(item.encode("utf-8")).hexdigest()
                for item in dict.fromkeys(item for item in (path, target) if item)]
        sequences = self.store.scope(_SEQUENCE_ROOT)
        with self.store.locked(create=True):
            current = []
            for key in keys:
                try:
                    row = sequences.read(f"{key[:2]}/{key}", byte_budget=64)
                except FileNotFoundError:
                    value = 0
                else:
                    if row.get("truncated"):
                        raise ValueError("invalid history version order")
                    value = int(bytes(row["data"]))
                    if value < 0:
                        raise ValueError("invalid history version order")
                current.append(value)
            order = max(current, default=0) + 1
            for key in keys:
                sequences.write(f"{key[:2]}/{key}", str(order).encode("ascii"))
        return order

    def record(self, *, actor: str, op: str, path: str, target: str | None = None,
               size: int | None = None, before: str | None = None,
               after: str | None = None, operation_id: str | None = None,
               mutation_id: str | None = None, occurred_at: str | None = None,
               recovered: bool = False, version_order: int | None = None) -> dict[str, Any]:
        """Append one entry; its id is ``<day>.<line>`` and sorts within the day."""
        at = occurred_at or self.clock()
        day = at[:10]
        name = f"{day}.jsonl"
        with self.store.locked(create=True):
            if version_order is None:
                version_order = self.reserve_order(path, target)
            if type(version_order) is not int or version_order < 1:
                raise ValueError("invalid history version order")
            try:
                row = self.log.read(name, byte_budget=_DAY_LIMIT)
                text, etag = bytes(row["data"]).decode("utf-8"), row["etag"]
                if row.get("truncated"):
                    raise ValueError("history day file exceeds its bound")
            except FileNotFoundError:
                text, etag = "", None
            line = len([item for item in text.split("\n") if item]) + 1
            entry: dict[str, Any] = {"id": f"{day}.{line}", "at": at, "actor": actor, "op": op,
                                     "path": path, "version_order": version_order}
            for key, value in (("target", target), ("size", size), ("before", before),
                               ("after", after), ("operation_id", operation_id),
                               ("mutation_id", mutation_id)):
                if value is not None:
                    entry[key] = value
            if recovered:
                entry["recovered"] = True
            data = (text + json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
            if len(data) > _DAY_LIMIT:
                raise ValueError("history day file exceeds its bound")
            if etag is None:
                self.log.write(name, data, create_only=True)
            else:
                self.log.write(name, data, expected_etag=etag)
        return entry

    def _days(self) -> list[str]:
        try:
            rows = self.log.list("", limit=10000)
        except FileNotFoundError:
            return []
        return sorted((row["name"] for row in rows
                       if row["kind"] == "file" and row["name"].endswith(".jsonl")), reverse=True)

    def _day(self, name: str) -> list[dict[str, Any]]:
        row = self.log.read(name, byte_budget=_DAY_LIMIT)
        if row.get("truncated"):
            raise ValueError("history day file exceeds its bound")
        return [json.loads(line) for line in bytes(row["data"]).decode("utf-8").split("\n") if line]

    def entries(self, *, prefix: str = "", limit: int = 50,
                cursor: str | None = None) -> tuple[list[dict[str, Any]], str | None]:
        """Newest first; ``cursor`` is the id of the last entry already returned."""
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        prefix = prefix.strip("/")
        result: list[dict[str, Any]] = []
        skipping = cursor is not None
        for name in self._days():
            if skipping and name[:10] > str(cursor)[:10]:
                continue
            for entry in reversed(self._day(name)):
                if skipping:
                    if entry["id"] == cursor:
                        skipping = False
                    continue
                if not _touches(entry, prefix):
                    continue
                if len(result) == limit:
                    return result, result[-1]["id"]
                result.append(entry)
        return result, None

    def entry(self, entry_id: str) -> dict[str, Any]:
        day, _, _line = str(entry_id).partition(".")
        if len(day) != 10:
            raise KeyError(entry_id)
        try:
            entries = self._day(f"{day}.jsonl")
        except FileNotFoundError:
            raise KeyError(entry_id) from None
        for entry in entries:
            if entry["id"] == entry_id:
                return entry
        raise KeyError(entry_id)

    def latest(self, path: str) -> dict[str, Any] | None:
        """The newest entry that left content at ``path`` (or removed it)."""
        latest = None
        for name in self._days():
            for entry in reversed(self._day(name)):
                if entry.get("path") == path or entry.get("target") == path:
                    if latest is None or entry.get("version_order", 0) > latest.get("version_order", 0):
                        latest = entry
        return latest

    def for_mutation(self, mutation_id: str) -> dict[str, Any] | None:
        """Find a committed append after a crash between history and journal."""
        for name in self._days():
            for entry in reversed(self._day(name)):
                if entry.get("mutation_id") == mutation_id:
                    return entry
        return None


__all__ = ["FileHistory", "digest_of"]
