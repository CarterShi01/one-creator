"""What the Autopilot must remember across a restart: held leases and schedule runs.

Held leases carry their token, so the file is owner-only like the credentials.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from .config import Paths, write_private

SCHEMA = "oc.autopilot-state/1"


@dataclass
class Hold:
    """One Task this machine holds under a lease, and the session working on it."""

    agent: str
    slot: int
    lease_id: str
    token: str
    project: str
    task_id: str
    task_ref: str
    title: str
    workspace: str
    work: dict = field(default_factory=dict)
    session: str = ""
    round: int = 1
    restarts: int = 0
    activity: str = ""
    control_revision: int = 0
    note: str = ""
    waiting: bool = False
    answer_nudged: bool = False
    # Monotonic instants; meaningless after a restart and reset on recovery.
    activity_at: float = 0.0
    sent_at: float = 0.0


@dataclass
class State:
    holds: list[Hold] = field(default_factory=list)
    schedule_runs: dict[str, str] = field(default_factory=dict)
    budget_day: str = ""
    tasks_started: int = 0
    # Kept outside Hold so older releases can still parse and recover held
    # leases if this runner is rolled back.
    task_started_at: dict[str, float] = field(default_factory=dict)

    @classmethod
    def load(cls, paths: Paths) -> "State":
        if not paths.state_file.is_file():
            return cls()
        try:
            raw = json.loads(paths.state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
            return cls()
        holds = []
        for row in raw.get("holds") or ():
            try:
                holds.append(Hold(**row))
            except TypeError:
                continue
        runs = raw.get("schedule_runs") if isinstance(raw.get("schedule_runs"), dict) else {}
        budget_day = str(raw.get("budget_day") or "")
        tasks_started = raw.get("tasks_started")
        if type(tasks_started) is not int or tasks_started < 0:
            tasks_started = 0
        started = raw.get("task_started_at") if isinstance(raw.get("task_started_at"), dict) else {}
        task_started_at = {str(key): float(value) for key, value in started.items()
                           if isinstance(value, (int, float)) and not isinstance(value, bool)
                           and value >= 0}
        return cls(holds=holds, schedule_runs={str(k): str(v) for k, v in runs.items()},
                   budget_day=budget_day, tasks_started=tasks_started,
                   task_started_at=task_started_at)

    def save(self, paths: Paths) -> None:
        write_private(paths.state_file, json.dumps({
            "schema": SCHEMA, "holds": [asdict(hold) for hold in self.holds],
            "schedule_runs": self.schedule_runs,
            "budget_day": self.budget_day, "tasks_started": self.tasks_started,
            "task_started_at": self.task_started_at,
        }, ensure_ascii=False, indent=1) + "\n")


__all__ = ["Hold", "State"]
