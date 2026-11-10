"""Schedules live on the Autopilot; OC only shows them (ADR 0155, "automation is record-only").

At each due time the Autopilot creates one unattended Task for this machine in
the schedule's Project.  The Task's idempotency key names the due slot, so a
retry after a crash never creates the same run twice.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from .config import Config, Schedule, machine_slug
from .oc import LeaseClient, OCError
from .state import State

ANY_AGENT = {
    "state": "no_team_required", "assignments": [], "alternatives": [],
    "rationale": "Created by an OC Autopilot schedule; any Agent on that machine may run it.",
    "capability_gaps": [],
}
_RETRY = timedelta(minutes=5)
log = logging.getLogger("oc_autopilot.schedules")


def _parse(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def due_slot(schedule: Schedule, last_run: datetime | None, now: datetime) -> str | None:
    """The key of the run that is due now, or ``None``; *now* is local wall time."""

    if schedule.every_minutes:
        period = timedelta(minutes=schedule.every_minutes)
        if last_run is not None and now - last_run < period:
            return None
        epoch = int(now.timestamp() // period.total_seconds())
        return f"e{epoch}"
    hour, minute = (int(part) for part in schedule.daily_at.split(":"))
    today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if now < today or (last_run is not None and last_run >= today):
        return None
    return "d" + today.strftime("%Y%m%d")


def next_run(schedule: Schedule, last_run: datetime | None, now: datetime) -> datetime:
    if schedule.every_minutes:
        return (last_run + timedelta(minutes=schedule.every_minutes)) if last_run else now
    hour, minute = (int(part) for part in schedule.daily_at.split(":"))
    today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if last_run is not None and last_run >= today:
        return today + timedelta(days=1)
    return today if now < today else now


class ScheduleRunner:
    def __init__(self, config: Config, state: State, client: LeaseClient | None, *,
                 now=datetime.now) -> None:
        self.config, self.state, self.client, self._now = config, state, client, now
        self._failed_at: dict[str, datetime] = {}

    def tick(self) -> list[dict]:
        """Create the Tasks that are due; returns what was created."""

        if self.client is None:
            return []
        now = self._now()
        created = []
        for schedule in self.config.schedules:
            last = _parse(self.state.schedule_runs.get(schedule.id))
            slot = due_slot(schedule, last, now)
            if slot is None:
                continue
            failed = self._failed_at.get(schedule.id)
            if failed is not None and now - failed < _RETRY:
                continue
            if schedule.project not in self.config.projects:
                log.warning("定时 %s 的项目 %s 没有配置本机文件夹，跳过", schedule.id, schedule.project)
                self._failed_at[schedule.id] = now
                continue
            key = f"autopilot-{machine_slug(self.config.machine_ref.removeprefix('machine://'))}-{schedule.id}-{slot}"
            try:
                result = self.client.create_task({
                    "project": schedule.project, "title": schedule.title,
                    "description": schedule.description, "execution_mode": "automatic",
                    "allocation": ANY_AGENT,
                    "acceptance": schedule.acceptance or [f"{schedule.title}：已完成并附上结果"],
                    "unattended": True, "machine": self.config.machine_ref,
                    "idempotency_key": key[:120],
                })
            except OCError as error:
                log.warning("定时 %s 创建任务失败：%s", schedule.id, error)
                self._failed_at[schedule.id] = now
                continue
            self._failed_at.pop(schedule.id, None)
            self.state.schedule_runs[schedule.id] = now.isoformat(timespec="seconds")
            task = result.get("task") if isinstance(result, dict) else None
            created.append({"schedule": schedule.id, "task": (task or {}).get("ref")})
            log.info("定时 %s 创建了任务 %s", schedule.id, (task or {}).get("ref"))
        return created

    def summary(self) -> list[dict]:
        now = self._now()
        rows = []
        for schedule in self.config.schedules:
            last = _parse(self.state.schedule_runs.get(schedule.id))
            rows.append({
                "id": schedule.id, "project": schedule.project, "title": schedule.title,
                "every": schedule.every,
                "last_run_at": last.isoformat(timespec="minutes") if last else None,
                "next_run_at": next_run(schedule, last, now).isoformat(timespec="minutes"),
            })
        return rows


__all__ = ["ANY_AGENT", "ScheduleRunner", "due_slot", "next_run"]
