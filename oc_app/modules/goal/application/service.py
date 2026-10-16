"""Concrete Goal façade assembled with an application-owned repository port."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from collections.abc import Callable

from . import commands, queries
from .ports import GoalRepository


@dataclass(slots=True)
class GoalApplication:
    repository: GoalRepository
    clock: Callable[[], str] = lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    context_storage: Any | None = None
    context_authorize: Callable[[str, bool], None] | None = None
    access_authorize: Callable[[str], None] | None = None

    def list_areas(self) -> dict:
        self._authorize("read")
        return queries.list_areas(self.repository)

    def list_goals(self) -> dict:
        self._authorize("read")
        return queries.list_goals(self.repository)

    def get_area(self, slug: str) -> dict:
        self._authorize("read")
        return queries.get_area(self.repository, slug)

    def get_goal(self, slug: str) -> dict:
        self._authorize("read")
        return queries.get_goal(self.repository, slug)

    def current_focus(self) -> str:
        self._authorize("read")
        return queries.current_focus(self.repository)

    def object_shapes(self) -> str:
        return queries.object_shapes()

    def upsert_area(self, **command: Any) -> dict:
        self._authorize("update" if command.get("expected_revision") is not None else "create")
        return commands.upsert_area(self.repository, now=self.clock(), **command)

    def upsert_goal(self, **command: Any) -> dict:
        self._authorize("update" if command.get("expected_revision") is not None else "create")
        return commands.upsert_goal(self.repository, now=self.clock(), **command)

    def update_focus(
        self,
        *,
        main_thread: str | None = None,
        week_top: list[str] | None = None,
        not_doing: list[str] | None = None,
    ) -> dict:
        self._authorize("update")
        return commands.update_focus(
            self.repository,
            main_thread=main_thread,
            week_top=week_top,
            not_doing=not_doing,
            now=self.clock(),
        )

    def list_context(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        slug = self._context_subject(subject_ref, write=False)
        return self._context_store().list(slug, path, limit=limit)

    def read_context(self, subject_ref: str, *, ref: str, byte_budget: int = 262_144) -> dict:
        slug = self._context_subject(subject_ref, write=False)
        return self._context_store().read(
            slug, self._context_path(slug, ref), byte_budget=byte_budget)

    def write_context(self, subject_ref: str, *, ref: str, body: str,
                      expected_etag: str | None = None) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        return self._context_store().write(
            slug, self._context_path(slug, ref), body, expected_etag=expected_etag)

    def append_context(self, subject_ref: str, *, destination: str, body: str,
                       title: str | None = None, expected_etag: str | None = None) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        return self._context_store().append(
            slug, self._context_path(slug, destination), body, title=title,
            expected_etag=expected_etag)

    def _context_subject(self, subject_ref: str, *, write: bool) -> str:
        value = str(subject_ref)
        if not value.startswith("goal://"):
            raise ValueError("GoalContext subject_ref must be a goal:// ref")
        slug = value.removeprefix("goal://")
        goal = self.repository.goal(slug)
        if self.context_authorize is not None:
            self.context_authorize(slug, write)
        if write and goal.status != "active":
            raise PermissionError(f"terminal Goal context is read-only: goal://{slug}")
        return slug

    def _context_store(self):
        if self.context_storage is None:
            raise RuntimeError("GoalContext storage is not configured")
        return self.context_storage

    def _authorize(self, action: str) -> None:
        if self.access_authorize is not None:
            self.access_authorize(action)

    @staticmethod
    def _context_path(slug: str, ref: str) -> str:
        prefix = f"goal://{slug}/context/"
        value = str(ref)
        if value.startswith(prefix):
            return value[len(prefix):]
        if "://" in value:
            raise PermissionError("context ref belongs to another subject")
        return value.strip("/")


__all__ = ["GoalApplication"]
