"""Filesystem authority for Team Ops metadata and reviewed evidence."""

from __future__ import annotations

import json
import threading
from pathlib import Path


class JsonTeamOpsRepository:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self._lock = threading.RLock()

    @property
    def _state_path(self) -> Path:
        return self.root / "team-ops.json"

    def state(self) -> dict:
        with self._lock:
            if not self._state_path.is_file():
                return {"schema_version": 1, "runs": [], "routines": [], "promotions": {}}
            value = json.loads(self._state_path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError("Team Ops state must be a JSON object")
            value.setdefault("schema_version", 1)
            value.setdefault("runs", [])
            value.setdefault("routines", [])
            value.setdefault("promotions", {})
            return value

    def save_state(self, value: dict) -> None:
        with self._lock:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            temporary = self._state_path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            temporary.replace(self._state_path)

    def put_taskset(self, taskset_id: str, value: dict) -> None:
        path = self.taskset_path(taskset_id)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)

    def get_taskset(self, taskset_id: str) -> dict | None:
        path = self.taskset_path(taskset_id)
        if not path.is_file():
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None

    def list_tasksets(self) -> list[dict]:
        directory = self.root / "tasksets"
        if not directory.is_dir():
            return []
        rows = []
        for path in sorted(directory.glob("tset_*.json"), reverse=True):
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                continue
            if isinstance(value, dict):
                rows.append(value)
        return rows

    def taskset_path(self, taskset_id: str) -> Path:
        return self.root / "tasksets" / f"{taskset_id}.json"


__all__ = ["JsonTeamOpsRepository"]
