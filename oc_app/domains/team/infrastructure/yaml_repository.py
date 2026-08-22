"""Separate YAML adapters for Team's roster and capability-catalog authorities."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


_REPO = Path(__file__).resolve().parents[4]


class TeamYamlRepository:
    def __init__(self, roster_path: Path | None = None, catalog_path: Path | None = None, hands_path: Path | None = None) -> None:
        self.roster_path = roster_path or _REPO / "team" / "core" / "roster.yaml"
        self.catalog_path = catalog_path or _REPO / "team" / "core" / "catalog.yaml"
        self.hands_path = hands_path or _REPO / "team" / "core" / "hands.yaml"

    def roster(self) -> dict[str, Any]: return self._load(self.roster_path)
    def catalog(self) -> dict[str, Any]: return self._load(self.catalog_path)
    def hands(self) -> dict[str, Any]: return self._load(self.hands_path)

    @staticmethod
    def _load(path: Path) -> dict[str, Any]:
        try: return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except OSError as error: raise RuntimeError(f"Team declaration unavailable: {path}") from error
