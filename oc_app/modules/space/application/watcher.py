"""Observe the ordinary space folder without importing or executing anything."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from watchfiles import awatch

from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher
from ..domain import parse_space_path

_LOG = logging.getLogger("oc.space-watcher")


class SpaceChangeWatcher:
    def __init__(self, root: str | None, publisher: ChangePublisher):
        self.root = Path(root).resolve() if root else None
        self.publisher = publisher

    def _relative(self, path: str) -> str | None:
        if self.root is None:
            return None
        try:
            relative = Path(path).relative_to(self.root)
        except ValueError:
            return None
        if not relative.parts or any(part.startswith(".") for part in relative.parts):
            return None
        if relative.parts[0] not in {"projects", "team", "work", "agents"}:
            return None
        cursor = self.root
        for part in relative.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                return None
        return relative.as_posix()

    def _filter(self, change, path: str) -> bool:
        return self._relative(path) is not None

    def changed(self, path: str) -> None:
        relative = self._relative(path)
        if relative is None:
            return
        try:
            where = parse_space_path(relative)
        except ValueError:
            return
        # Unaccepted Team files are not graph facts, including their names.
        identity = "team" if where.area == "team" else where.path
        emit_change(self.publisher, "space", identity)
        if where.area == "work":
            task_id = where.rest.split("/", 1)[0]
            if task_id.isdigit():
                emit_change(self.publisher, "work", task_id)

    async def _run(self, stopped: asyncio.Event, ready: asyncio.Event) -> None:
        delay = 1
        while not stopped.is_set():
            try:
                async for changes in awatch(
                    self.root, stop_event=stopped, watch_filter=self._filter,
                    debounce=100, step=50, rust_timeout=250, yield_on_timeout=True,
                ):
                    if not ready.is_set() or not self.publisher.available:
                        self.publisher.set_source_available("space", True)
                        ready.set()
                    delay = 1
                    for _, path in changes:
                        self.changed(path)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                self.publisher.set_source_available("space", False)
                _LOG.error("space_watcher_unavailable error_type=%s", type(error).__name__)
                if not ready.is_set():
                    raise RuntimeError("Space watcher could not start") from error
                try:
                    await asyncio.wait_for(stopped.wait(), delay)
                except TimeoutError:
                    pass
                delay = min(delay * 2, 30)

    @asynccontextmanager
    async def lifespan(self):
        if self.root is None:
            yield self
            return
        self.root.mkdir(parents=True, exist_ok=True)
        self.publisher.set_source_available("space", False)
        stopped, ready = asyncio.Event(), asyncio.Event()
        task = asyncio.create_task(self._run(stopped, ready), name="oc-space-watcher")
        started = asyncio.create_task(ready.wait())
        try:
            done, _ = await asyncio.wait({task, started}, return_when=asyncio.FIRST_COMPLETED)
            if task in done:
                await task
                raise RuntimeError("Space watcher stopped before readiness")
            yield self
        finally:
            stopped.set()
            started.cancel()
            task.cancel()
            try:
                await asyncio.gather(started, task)
            except asyncio.CancelledError:
                pass
            finally:
                self.publisher.set_source_available("space", False)
