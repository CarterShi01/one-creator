"""Read founder-edited Goal declarations without a generated shadow view."""

from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent


def _rows(name: str, key: str) -> list[dict] | None:
    path = ROOT / name
    if not path.is_file():
        return None
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [dict(item or {}) for item in (document.get(key) or [])]


def load_areas() -> list[dict] | None:
    rows = _rows("areas.yaml", "areas")
    if rows is None:
        return None
    for row in rows:
        for key in ("why", "standard"):
            if key in row:
                row[key] = str(row.get(key) or "").strip()
        if "objects" in row:
            row["objects"] = [str(value).strip() for value in row.get("objects") or ()]
    return rows


def load_goals() -> list[dict] | None:
    rows = _rows("goals.yaml", "goals")
    if rows is None:
        return None
    for row in rows:
        if "why" in row:
            row["why"] = str(row.get("why") or "").strip()
        if "success" in row:
            row["success"] = [str(value).strip() for value in row.get("success") or ()]
    return rows


class YamlGoalDeclarationView:
    def load_areas(self) -> list[dict] | None:
        return load_areas()

    def load_goals(self) -> list[dict] | None:
        return load_goals()


__all__ = ["YamlGoalDeclarationView", "load_areas", "load_goals"]
