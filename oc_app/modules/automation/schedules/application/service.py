"""A person's schedules: keep them, and settle the ones that came due.

OC runs no timer for a schedule. ``settle`` is called at the start of three
requests that someone else makes anyway (a hosting computer asking for work,
the router checking in, the person opening OC) and works out, for the caller's
own schedules only, which due slots have passed since it last looked. Each
slot is settled once: a Task for ``run`` schedules, a Message for ``ask``
ones; older slots nobody came for are recorded as missed and never run late.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

from oc_app.kernel.references import task_ref

from ..api import ScheduleConflict
from ..domain import (
    DAILY_RUNS, MAX_SCHEDULES, canonical_schedule, describe_trigger, due_slots, parse_time,
    slot_key, stamp, text,
)

PRODUCER_ID = "automation.schedules"
DUE_MESSAGE = "automation.schedule.due"


class ScheduleRepository(Protocol):
    def schedules(self, principal_ref: str) -> list[dict]: ...
    def schedule(self, principal_ref: str, schedule_id: str) -> dict | None: ...
    def due(self, principal_ref: str, now: str) -> list[dict]: ...
    def next_due_at(self, principal_ref: str) -> str | None: ...
    def save(self, schedule: dict, *, expected_revision: int | None = None) -> dict: ...
    def delete(self, principal_ref: str, schedule_id: str) -> bool: ...
    def add_run(self, run: dict) -> bool: ...
    def save_run(self, run: dict) -> None: ...
    def runs(self, principal_ref: str, schedule_id: str = "", *, limit: int = 20) -> list[dict]: ...
    def run(self, principal_ref: str, schedule_id: str, slot: str) -> dict | None: ...
    def runs_since(self, principal_ref: str, schedule_id: str, since: str) -> int: ...
    def run_for_task(self, principal_ref: str, task_ref: str) -> dict | None: ...


class TaskMaker(Protocol):
    def create_task(self, title: str, **fields: object) -> dict: ...


class DueSink(Protocol):
    """The Inbox, addressed to the caller, for this component's one Message type."""

    def publish(self, **command: object) -> dict: ...
    def resolve(self, *, source_event_key: str, resolved_at: str | None = None) -> object: ...


@dataclass(slots=True)
class ScheduleApplication:
    repository: ScheduleRepository
    work: TaskMaker
    sink: Callable[[], DueSink]
    #: The calling person's principal ref (``principal://…``).
    principal: Callable[[], str]
    #: ``{"kind": "person"|"router", "label", "quote"}`` of the caller.
    author: Callable[[], dict]
    clock: Callable[[], str]
    changed: Callable[[dict], None] = lambda _outcome: None

    # ------------------------------------------------------------------ read
    def _view(self, schedule: dict) -> dict:
        runs = self.repository.runs(schedule["principal_ref"], schedule["schedule_id"], limit=1)
        return {**schedule, "when": describe_trigger(schedule["trigger"]),
                "last_run": runs[0] if runs else None}

    def list_schedules(self) -> dict:
        principal = self.principal()
        rows = [self._view(row) for row in self.repository.schedules(principal)]
        rows.sort(key=lambda row: (row["state"] != "on", row.get("next_due_at") or "~"))
        since = stamp(parse_time(self.clock()) - timedelta(hours=24))
        missed = sum(1 for run in self.repository.runs(principal, limit=200)
                     if run["outcome"] == "missed" and run["settled_at"] >= since)
        return {"ok": True, "schema": "oc.automation-schedules/1", "schedules": rows,
                "missed_last_day": missed, "observed_at": self.clock()}

    def get_schedule(self, schedule_id: str) -> dict:
        principal = self.principal()
        schedule = self.repository.schedule(principal, text(schedule_id, "schedule_id", 40, required=True))
        if schedule is None:
            raise KeyError("no such schedule")
        return {"ok": True, "schedule": self._view(schedule),
                "runs": self.repository.runs(principal, schedule["schedule_id"], limit=10)}

    def origin_of(self, task_ref: str) -> dict | None:
        """The schedule a Task came from, if any: its name, when, and the slot."""

        principal = self.principal()
        run = self.repository.run_for_task(principal, task_ref)
        if run is None:
            return None
        schedule = self.repository.schedule(principal, run["schedule_id"])
        return {"schedule_id": run["schedule_id"], "slot": run["slot"],
                "name": (schedule or {}).get("name") or "",
                "when": describe_trigger(schedule["trigger"]) if schedule else ""}

    # ----------------------------------------------------------------- write
    def save_schedule(self, schedule_id: str = "", name: str = "", what: str = "",
                      trigger: dict | None = None, timezone: str = "", mode: str = "run",
                      project: str = "", agent: str = "", machine: str = "",
                      acceptance: list[str] | None = None, state: str = "",
                      expected_revision: int | None = None) -> dict:
        principal = self.principal()
        now = self.clock()
        previous = None
        if schedule_id:
            previous = self.repository.schedule(principal, text(schedule_id, "schedule_id", 40))
            if previous is None:
                raise KeyError("no such schedule")
        elif len(self.repository.schedules(principal)) >= MAX_SCHEDULES:
            raise PermissionError(f"a person keeps at most {MAX_SCHEDULES} schedules")
        saved = self.repository.save(canonical_schedule(
            {"name": name, "what": what, "trigger": trigger, "timezone": timezone,
             "mode": mode, "project": project, "agent": agent, "machine": machine,
             "acceptance": acceptance or [], "state": state},
            principal=principal, now=now, created_by=self.author(), previous=previous,
        ), expected_revision=expected_revision if previous is not None else None)
        result = {"ok": True, "changed": True, "schedule": self._view(saved)}
        self.changed(result)
        return result

    def set_state(self, schedule_id: str, state: str) -> dict:
        principal = self.principal()
        current = self.repository.schedule(principal, text(schedule_id, "schedule_id", 40, required=True))
        if current is None:
            raise KeyError("no such schedule")
        wanted = str(state or "").strip().lower()
        if wanted not in {"on", "paused"}:
            raise ValueError("state must be on or paused")
        if wanted == current["state"]:
            return {"ok": True, "changed": False, "schedule": self._view(current)}
        now = self.clock()
        updated = {**current, "state": wanted, "updated_at": now,
                   "revision": int(current["revision"]) + 1}
        if wanted == "on":
            # Resuming starts from now: slots that passed while paused are not owed.
            updated = canonical_schedule(
                {**{key: current[key] for key in ("name", "what", "mode", "project", "agent",
                                                  "machine", "acceptance", "timezone")},
                 "trigger": current["trigger"], "state": "on"},
                principal=principal, now=now, created_by=current["created_by"],
                previous={**current, "trigger": None},
            )
        saved = self.repository.save(updated, expected_revision=int(current["revision"]))
        result = {"ok": True, "changed": True, "schedule": self._view(saved)}
        self.changed(result)
        return result

    def remove_schedule(self, schedule_id: str) -> dict:
        removed = self.repository.delete(self.principal(), text(schedule_id, "schedule_id", 40, required=True))
        result = {"ok": True, "changed": removed}
        self.changed(result)
        return result

    def run_now(self, schedule_id: str) -> dict:
        """Make one Task from a schedule now; its due times stay as they are."""

        principal = self.principal()
        schedule = self.repository.schedule(principal, text(schedule_id, "schedule_id", 40, required=True))
        if schedule is None:
            raise KeyError("no such schedule")
        now = self.clock()
        slot = "now-" + slot_key(parse_time(now))
        run = self._run_record(schedule, slot, now, "task")
        if not self.repository.add_run(run):
            raise ScheduleConflict("this schedule was just run; try again in a minute")
        created = self._make_task(schedule, slot)
        run = {**run, "task_ref": task_ref(created["task"]["id"])}
        self.repository.save_run(run)
        result = {"ok": True, "changed": True, "run": run}
        self.changed(result)
        return result

    def start_asked(self, schedule_id: str, slot: str, approve: bool = True) -> dict:
        """The person answered an "ask me first" Message: do it now, or skip this time."""

        principal = self.principal()
        schedule = self.repository.schedule(principal, text(schedule_id, "schedule_id", 40, required=True))
        run = self.repository.run(principal, schedule_id, text(slot, "slot", 40, required=True))
        if schedule is None or run is None or run["outcome"] != "asked":
            raise KeyError("nothing from this schedule is waiting for an answer")
        if approve:
            created = self._make_task(schedule, run["slot"])
            run = {**run, "outcome": "task", "task_ref": task_ref(created["task"]["id"])}
        else:
            run = {**run, "outcome": "skipped"}
        run["settled_by"] = self.author()["kind"]
        self.repository.save_run(run)
        self.sink().resolve(source_event_key=self._event_key(schedule_id, run["slot"]),
                            resolved_at=self.clock())
        result = {"ok": True, "changed": True, "run": run}
        self.changed(result)
        return result

    # ---------------------------------------------------------------- settle
    def next_due_at(self) -> str | None:
        """When the caller's next schedule falls due; the caller keeps the time (ADR 0173)."""

        return self.repository.next_due_at(self.principal())

    def settle(self, by: str) -> dict:
        """Settle the caller's schedules whose due time has passed. Idempotent."""

        principal = self.principal()
        now = self.clock()
        moment = parse_time(now)
        settled = []
        for schedule in self.repository.due(principal, now):
            slots = due_slots(schedule, moment)
            if not slots:
                continue
            latest = slots[-1]
            for missed in slots[:-1]:
                self.repository.add_run({**self._run_record(schedule, slot_key(missed), now,
                                                            "missed"), "settled_by": by})
            key = slot_key(latest)
            since = stamp(moment - timedelta(hours=24))
            outcome = schedule["mode"] == "ask" and "asked" or "task"
            if outcome == "task" and self.repository.runs_since(principal, schedule["schedule_id"],
                                                                 since) >= DAILY_RUNS:
                outcome = "skipped"
            run = {**self._run_record(schedule, key, now, outcome), "settled_by": by}
            following = due_slots({**schedule, "next_due_at": stamp(latest)},
                                  latest + timedelta(days=3660), limit=2)
            next_at = stamp(following[1]) if len(following) > 1 else None
            advanced = {**schedule, "next_due_at": next_at, "last_slot": key,
                        "updated_at": now, "revision": int(schedule["revision"]) + 1}
            try:
                self.repository.save(advanced, expected_revision=int(schedule["revision"]))
            except ScheduleConflict:
                continue  # another request is settling this one right now
            if not self.repository.add_run(run):
                continue
            if outcome == "task":
                created = self._make_task(schedule, key)
                run = {**run, "task_ref": task_ref(created["task"]["id"])}
                self.repository.save_run(run)
            elif outcome == "asked":
                message = self.sink().publish(
                    source_event_key=self._event_key(schedule["schedule_id"], key),
                    message_type="automation.schedule.due",
                    summary=f"到点了：{schedule['name']}（{describe_trigger(schedule['trigger'])}）",
                    instruction=("这条定时设成了先问你。选「现在做」会建一个任务交给托管的电脑；"
                                 "选「这次跳过」就不做。"),
                    subject_refs=(f"automation://schedule/{schedule['schedule_id']}/{key}",),
                    occurred_at=now,
                )
                run = {**run, "message_ref": (message or {}).get("ref")}
                self.repository.save_run(run)
            settled.append(run)
        if settled:
            self.changed({"changed": True})
        return {"ok": True, "settled": settled}

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _event_key(schedule_id: str, slot: str) -> str:
        return f"schedule:{schedule_id}:{slot}"

    @staticmethod
    def _run_record(schedule: dict, slot: str, now: str, outcome: str) -> dict:
        return {"schema": "oc.automation-schedule-run/1", "schedule_id": schedule["schedule_id"],
                "principal_ref": schedule["principal_ref"], "slot": slot, "outcome": outcome,
                "task_ref": None, "message_ref": None, "settled_at": now, "settled_by": ""}

    def _make_task(self, schedule: dict, slot: str) -> dict:
        acceptance = list(schedule.get("acceptance") or []) or [
            "Publish what was done and where the result is, as findings on the Task."]
        return self.work.create_task(
            schedule["name"][:200], project=schedule.get("project") or None,
            description=schedule["what"],
            brief=f"From the schedule “{schedule['name']}” ({describe_trigger(schedule['trigger'])}).",
            execution_mode="automatic", allocation={"state": "no_team_required"},
            acceptance=acceptance,
            idempotency_key=f"schedule-{schedule['schedule_id']}-{slot}",
            unattended=True,
            machine=schedule.get("machine") or None, agent=schedule.get("agent") or None,
        )


__all__ = ["DUE_MESSAGE", "PRODUCER_ID", "ScheduleApplication"]
