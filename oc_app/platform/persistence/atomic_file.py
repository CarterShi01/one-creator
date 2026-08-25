"""Small file primitives owned by the OC App platform persistence boundary.

They are deliberately local to the application so declaration writers do not
keep the retired Citizen framework alive merely for locking and atomic writes.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import threading

import yaml


_THREAD_LOCKS: dict[str, threading.RLock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


def _thread_lock(path: str) -> threading.RLock:
    with _THREAD_LOCKS_GUARD:
        return _THREAD_LOCKS.setdefault(os.path.abspath(path), threading.RLock())


@contextlib.contextmanager
def file_lock(path: str):
    """Hold an advisory cross-process lock and an in-process lock."""
    with _thread_lock(path):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "a+b") as handle:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def write_text(path: str, text: str, encoding: str = "utf-8") -> None:
    """Atomically replace a text file after flushing it to disk."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".atomic-", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding=encoding, newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def _render_entry(name: str, entry: dict, id_key: str) -> str:
    document = {id_key: name, **{key: value for key, value in entry.items() if key != id_key}}
    body = yaml.safe_dump(document, allow_unicode=True, default_flow_style=False,
                          sort_keys=False).rstrip("\n")
    return "".join(("- " if index == 0 else "  ") + line + "\n"
                   for index, line in enumerate(body.split("\n")))


def upsert_entry(text: str, list_key: str, name: str, entry: dict,
                 id_key: str = "name") -> tuple[str, bool]:
    """Replace or append one flush-left YAML list entry without reformatting comments."""
    lines = text.splitlines(keepends=True)
    start = next((index + 1 for index, line in enumerate(lines)
                  if line.rstrip("\n") == f"{list_key}:"), None)
    if start is None:
        raise ValueError(f"declaration has no `{list_key}:` section")

    def top_key(line: str) -> bool:
        return bool(line.strip()) and line[0] not in (" ", "-", "#")

    hit = None
    end_of_list = len(lines)
    top_level_items = 0
    for index in range(start, len(lines)):
        if top_key(lines[index]):
            end_of_list = index
            break
        if lines[index].startswith("- "):
            top_level_items += 1
        if lines[index].rstrip("\n") == f"- {id_key}: {name}":
            hit = index

    try:
        parsed = (yaml.safe_load(text) or {}).get(list_key) or []
    except yaml.YAMLError as error:
        raise ValueError("declaration cannot be parsed") from error
    if len(parsed) != top_level_items:
        raise ValueError(f"`{list_key}:` must use flush-left list entries")

    replacement = _render_entry(name, entry, id_key)
    if hit is None:
        return "".join(lines[:end_of_list]) + replacement + "".join(lines[end_of_list:]), True
    stop = end_of_list
    for index in range(hit + 1, end_of_list):
        if lines[index].startswith("- ") or top_key(lines[index]):
            stop = index
            break
    return "".join(lines[:hit]) + replacement + "".join(lines[stop:]), False
