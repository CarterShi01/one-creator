"""Per-task Team Ops records. File locks cover read/modify/write across workers."""

from __future__ import annotations

from contextlib import contextmanager
import copy
import fcntl
import json
from pathlib import Path
import re
import tempfile


class AcquisitionRepository:
    def __init__(self, root: Path):
        self.root = Path(root) / "acquisitions"

    @contextmanager
    def edit(self, task_id: str, *, create: dict | None = None):
        if not re.fullmatch(r"ta_[a-f0-9]{24}", task_id):
            raise ValueError("invalid Team acquisition id")
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = self.root / f"{task_id}.json"
        with (self.root / f"{task_id}.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            value = json.loads(path.read_text()) if path.exists() else copy.deepcopy(create)
            if value is None:
                raise ValueError("团队建设任务不存在")
            yield value
            with tempfile.NamedTemporaryFile(mode="w", dir=self.root, delete=False, encoding="utf-8") as temp:
                json.dump(value, temp, ensure_ascii=False)
                temporary = Path(temp.name)
            temporary.replace(path)

    def get(self, task_id: str) -> dict:
        if not re.fullmatch(r"ta_[a-f0-9]{24}", task_id):
            raise ValueError("invalid Team acquisition id")
        path = self.root / f"{task_id}.json"
        if not path.exists():
            raise ValueError("团队建设任务不存在")
        return json.loads(path.read_text())

    def list(self) -> list[dict]:
        rows = [json.loads(path.read_text()) for path in self.root.glob("ta_*.json")]
        return sorted(rows, key=lambda row: row["updated_at"], reverse=True)[:100]

    def create_idempotent(self, value: dict, request_key: str = "") -> tuple[dict, bool]:
        """Create once across workers for a caller-provided operation key."""
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.root / ".create.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if request_key:
                for path in self.root.glob("ta_*.json"):
                    current = json.loads(path.read_text())
                    if current.get("request_key") == request_key:
                        return current, False
            path = self.root / f"{value['task_id']}.json"
            if path.exists():
                raise ValueError("团队建设任务已存在")
            with tempfile.NamedTemporaryFile(mode="w", dir=self.root, delete=False,
                                             encoding="utf-8") as temp:
                json.dump(value, temp, ensure_ascii=False)
                temporary = Path(temp.name)
            temporary.replace(path)
            return copy.deepcopy(value), True
