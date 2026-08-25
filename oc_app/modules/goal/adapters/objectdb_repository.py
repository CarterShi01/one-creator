"""Object DB implementation of the Goal repository contract."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any, Mapping

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain.entities import Area, Focus, Goal
from ..application.ports import ConflictError, NotFoundError


_TABLES = {
    "area": {"key": "slug", "context": False,
             "indexed": ("owner_ref", "status", "revision", "created_at", "updated_at")},
    "goal": {"key": "slug", "context": True,
             "indexed": ("owner_ref", "area", "status", "revision", "created_at", "updated_at")},
    "focus": {"key": "id", "context": False,
              "indexed": ("owner_ref", "revision", "created_at", "updated_at")},
}


class ObjectDbGoalRepository:
    """Read and atomically change Goal truth in the shared central database."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = path

    def areas(self) -> list[Area]:
        return [Area.model_validate(row) for row in self._all("area")]

    def goals(self) -> list[Goal]:
        return [Goal.model_validate(row) for row in self._all("goal")]

    def sorted_areas(self) -> list[Area]:
        return sorted(self.areas(), key=lambda area: (-area.budget, area.slug))

    def sorted_goals(self) -> list[Goal]:
        return sorted(self.goals(), key=lambda goal: (goal.area, goal.slug))

    def area(self, slug: str) -> Area:
        row = self._one("area", slug)
        if row is None:
            raise NotFoundError(f"no area named {slug!r}")
        return Area.model_validate(row)

    def goal(self, slug: str) -> Goal:
        row = self._one("goal", slug)
        if row is None:
            raise NotFoundError(f"no goal named {slug!r}")
        return Goal.model_validate(row)

    def focus(self) -> Focus:
        row = self._one("focus", "current")
        if row is None:
            raise NotFoundError("the current focus has not been declared")
        return Focus.model_validate(row)

    def save_area(self, area: Area, *, expected_revision: int | None) -> bool:
        return self._put(
            "area", area.slug, area.model_dump(mode="json"), expected_revision
        )

    def save_goal(self, goal: Goal, *, expected_revision: int | None) -> bool:
        return self._put(
            "goal", goal.slug, goal.model_dump(mode="json"), expected_revision
        )

    def save_focus(self, focus: Focus, *, expected_revision: int) -> bool:
        return self._put(
            "focus", "current", focus.model_dump(mode="json"), expected_revision
        )

    def _connect(self):
        return connect(self._path)

    def _all(self, table: str) -> list[dict[str, Any]]:
        meta = _TABLES[table]
        with contextlib.closing(self._connect()) as connection:
            rows = connection.execute(f"SELECT * FROM {table} ORDER BY {meta['key']}").fetchall()
        return [self._decode(table, row) for row in rows]

    def _one(self, table: str, key: str) -> dict[str, Any] | None:
        meta = _TABLES[table]
        with contextlib.closing(self._connect()) as connection:
            row = connection.execute(f"SELECT * FROM {table} WHERE {meta['key']}=?", (key,)).fetchone()
        return self._decode(table, row) if row is not None else None

    def _put(self, table: str, key: str, value: Mapping[str, Any], expected_revision: int | None) -> bool:
        meta = _TABLES[table]
        columns = self._encode(table, key, value)
        with contextlib.closing(self._connect()) as connection, immediate_transaction(connection):
            current = connection.execute(f"SELECT revision FROM {table} WHERE {meta['key']}=?", (key,)).fetchone()
            actual = int(current[0]) if current is not None else None
            if current is None:
                if expected_revision is not None:
                    raise ConflictError(f"{key} revision is absent, expected {expected_revision}")
                names = list(columns)
                connection.execute(f"INSERT INTO {table}({','.join(names)}) VALUES({','.join('?' for _ in names)})",
                                   tuple(columns[name] for name in names))
                return True
            if expected_revision is None:
                raise ConflictError(f"expected_revision is required for {key}")
            if actual != expected_revision:
                raise ConflictError(f"{key} revision is {actual}, expected {expected_revision}")
            if int(columns["revision"]) != actual + 1:
                raise ConflictError(f"{key} revision must increment by one")
            names = [name for name in columns if name != meta["key"]]
            params = [columns[name] for name in names] + [key, expected_revision]
            changed = connection.execute(
                f"UPDATE {table} SET {','.join(f'{name}=?' for name in names)} "
                f"WHERE {meta['key']}=? AND revision=?", params).rowcount
            if changed != 1:
                raise ConflictError(f"{key} changed during update")
            return False

    @staticmethod
    def _encode(table: str, key: str, value: Mapping[str, Any]) -> dict[str, Any]:
        meta = _TABLES[table]
        document = dict(value)
        document.pop(meta["key"], None)
        context = document.pop("context", None)
        columns = {name: document.pop(name) for name in meta["indexed"]}
        columns[meta["key"]] = key
        columns["doc"] = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if meta["context"]:
            columns["context_json"] = json.dumps(context, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return columns

    @staticmethod
    def _decode(table: str, row: Any) -> dict[str, Any]:
        meta = _TABLES[table]
        document = json.loads(row["doc"])
        if table != "focus":
            document[meta["key"]] = row[meta["key"]]
        for name in meta["indexed"]:
            document[name] = row[name]
        if meta["context"]:
            document["context"] = json.loads(row["context_json"])
        return document


__all__ = ["ObjectDbGoalRepository"]
