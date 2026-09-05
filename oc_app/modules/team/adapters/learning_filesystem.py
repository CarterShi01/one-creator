"""Locked Team background-learning state."""

from __future__ import annotations

from contextlib import contextmanager
import copy
import fcntl
import json
from pathlib import Path
import tempfile


class LearningRepository:
    def __init__(self, root: Path):
        self.root = Path(root) / "learning"
        self.path = self.root / "state.json"

    def read(self) -> dict:
        if not self.path.exists():
            return {"schema_version": 1, "tasks": [], "batches": [], "recommendations": []}
        return json.loads(self.path.read_text())

    @contextmanager
    def edit(self):
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.root / "state.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            value = self.read()
            yield value
            with tempfile.NamedTemporaryFile(mode="w", dir=self.root, delete=False, encoding="utf-8") as temp:
                json.dump(value, temp, ensure_ascii=False)
                temporary = Path(temp.name)
            temporary.replace(self.path)

    def snapshot(self) -> dict:
        return copy.deepcopy(self.read())


__all__ = ["LearningRepository"]
