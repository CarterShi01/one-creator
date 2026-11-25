"""Pure rules of a person's schedules: their shape and when they come due.

A schedule is the person's own data: what to do, when, and in which Project.
OC keeps no timer for it. Whether a schedule is due is worked out inside a
request someone else made (a hosting computer asking for work, the router
checking in, the person opening OC); nothing here does I/O.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

TRIGGER_KINDS = ("daily", "weekly", "interval", "once")
#: ``run`` makes a Task when due; ``ask`` sends the person a Message first.
MODES = ("run", "ask")
STATES = ("on", "paused")
OUTCOMES = ("task", "asked", "missed", "skipped")
#: Schedules shorter than this belong to an Agent's own loop, not to OC.
MIN_INTERVAL_MINUTES = 15
MAX_SCHEDULES = 50
#: Tasks one schedule may make in one day, whatever its trigger says.
DAILY_RUNS = 24
DEFAULT_TIMEZONE = "UTC"


def text(value: object, field: str, maximum: int, *, required: bool = False) -> str:
    rendered = _CONTROL.sub("", str(value or "")).strip()
    if required and not rendered:
        raise ValueError(f"{field} is required")
    if len(rendered) > maximum:
        raise ValueError(f"{field} exceeds {maximum} characters")
    return rendered


def parse_time(value: object) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(timezone.utc)


def stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def zone(name: object) -> ZoneInfo:
    try:
        return ZoneInfo(str(name or DEFAULT_TIMEZONE))
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError("timezone must be an IANA name such as Asia/Shanghai") from error


def _clock(value: object) -> time:
    match = _CLOCK.fullmatch(str(value or "").strip())
    if not match:
        raise ValueError("at must be a time such as 09:00")
    return time(int(match.group(1)), int(match.group(2)))


def canonical_trigger(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("trigger must be an object")
    kind = str(value.get("kind") or "").strip().lower()
    if kind == "daily":
        return {"kind": "daily", "at": _clock(value.get("at")).strftime("%H:%M")}
    if kind == "weekly":
        days = value.get("days")
        if not isinstance(days, list) or not days:
            raise ValueError("weekly needs days, 0 for Monday to 6 for Sunday")
        picked = sorted({int(day) for day in days})
        if picked[0] < 0 or picked[-1] > 6:
            raise ValueError("days run from 0 (Monday) to 6 (Sunday)")
        return {"kind": "weekly", "days": picked, "at": _clock(value.get("at")).strftime("%H:%M")}
    if kind == "interval":
        minutes = int(value.get("minutes") or 0)
        if minutes < MIN_INTERVAL_MINUTES:
            raise ValueError(f"an interval is at least {MIN_INTERVAL_MINUTES} minutes")
        if minutes > 31 * 24 * 60:
            raise ValueError("an interval is at most 31 days")
        return {"kind": "interval", "minutes": minutes}
    if kind == "once":
        raw = str(value.get("at") or "").strip()
        try:
            moment = datetime.fromisoformat(raw)
        except ValueError as error:
            raise ValueError("once needs a local date and time such as 2026-12-01T10:00") from error
        return {"kind": "once", "at": moment.replace(tzinfo=None, second=0, microsecond=0).isoformat(timespec="minutes")}
    raise ValueError("trigger kind must be daily, weekly, interval or once")


def next_due(trigger: dict, timezone_name: str, after: datetime,
             anchor: datetime | None = None) -> datetime | None:
    """The first due time strictly after *after* (UTC), or ``None`` when there is none.

    ``anchor`` is when an interval schedule started counting.
    """

    tz = zone(timezone_name)
    kind = trigger["kind"]
    if kind == "interval":
        step = timedelta(minutes=int(trigger["minutes"]))
        start = anchor or after
        if start > after:
            return start
        periods = int((after - start) / step) + 1
        return start + periods * step
    if kind == "once":
        moment = datetime.fromisoformat(trigger["at"]).replace(tzinfo=tz).astimezone(timezone.utc)
        return moment if moment > after else None
    at = _clock(trigger["at"])
    local = after.astimezone(tz)
    for offset in range(0, 8):
        day: date = local.date() + timedelta(days=offset)
        if kind == "weekly" and day.weekday() not in trigger["days"]:
            continue
        candidate = datetime.combine(day, at, tzinfo=tz).astimezone(timezone.utc)
        if candidate > after:
            return candidate
    return None


def due_slots(schedule: dict, now: datetime, *, limit: int = 200) -> list[datetime]:
    """Every due time from ``next_due_at`` up to *now*, oldest first, at most *limit*."""

    current = schedule.get("next_due_at")
    if not current:
        return []
    moment = parse_time(current)
    slots: list[datetime] = []
    anchor = parse_time(schedule["anchor_at"]) if schedule.get("anchor_at") else None
    while moment <= now and len(slots) < limit:
        slots.append(moment)
        following = next_due(schedule["trigger"], schedule["timezone"], moment, anchor)
        if following is None:
            break
        moment = following
    return slots


def slot_key(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%MZ")


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def canonical_schedule(command: dict, *, principal: str, now: str,
                       created_by: dict, previous: dict | None = None) -> dict:
    trigger = canonical_trigger(command.get("trigger"))
    timezone_name = text(command.get("timezone") or (previous or {}).get("timezone")
                         or DEFAULT_TIMEZONE, "timezone", 64)
    zone(timezone_name)
    mode = str(command.get("mode") or "run").strip().lower()
    if mode not in MODES:
        raise ValueError("mode must be run or ask")
    state = str(command.get("state") or (previous or {}).get("state") or "on").strip().lower()
    if state not in STATES:
        raise ValueError("state must be on or paused")
    acceptance = [text(item, "acceptance", 400) for item in command.get("acceptance") or []]
    acceptance = [item for item in acceptance if item][:10]
    identity = (previous or {}).get("schedule_id") or "sch_" + _digest(
        {"principal": principal, "now": now, "name": command.get("name"),
         "what": command.get("what")})[:20]
    moment = parse_time(now)
    retimed = previous is None or previous.get("trigger") != trigger \
        or previous.get("timezone") != timezone_name
    anchor = stamp(moment) if retimed else previous.get("anchor_at")
    if retimed:
        upcoming = next_due(trigger, timezone_name, moment,
                            parse_time(anchor) + timedelta(minutes=trigger["minutes"])
                            if trigger["kind"] == "interval" else None)
        next_at = stamp(upcoming) if upcoming else None
    else:
        next_at = previous.get("next_due_at")
    return {
        "schema": "oc.automation-schedule/1",
        "schedule_id": identity,
        "principal_ref": principal,
        "name": text(command.get("name"), "name", 80) or text(command.get("what"), "what", 4000)[:40],
        "what": text(command.get("what"), "what", 4000, required=True),
        "acceptance": acceptance,
        "project": text(command.get("project"), "project", 120),
        "agent": text(command.get("agent"), "agent", 64),
        "machine": text(command.get("machine"), "machine", 160),
        "trigger": trigger,
        "timezone": timezone_name,
        "mode": mode,
        "state": state,
        "anchor_at": anchor,
        "next_due_at": next_at,
        "last_slot": (previous or {}).get("last_slot"),
        "created_at": (previous or {}).get("created_at") or now,
        "created_by": (previous or {}).get("created_by") or created_by,
        "updated_at": now,
        "revision": int((previous or {}).get("revision") or 0) + 1,
    }


def describe_trigger(trigger: dict) -> str:
    """The trigger in the words the pages use."""

    names = "一二三四五六日"
    if trigger["kind"] == "daily":
        return f"每天 {trigger['at']}"
    if trigger["kind"] == "weekly":
        return "每周" + "、".join(names[day] for day in trigger["days"]) + f" {trigger['at']}"
    if trigger["kind"] == "interval":
        minutes = int(trigger["minutes"])
        return f"每 {minutes // 60} 小时" if minutes % 60 == 0 else f"每 {minutes} 分钟"
    return "一次：" + trigger["at"].replace("T", " ")


__all__ = [
    "DAILY_RUNS", "DEFAULT_TIMEZONE", "MAX_SCHEDULES", "MIN_INTERVAL_MINUTES", "MODES",
    "OUTCOMES", "STATES", "TRIGGER_KINDS", "canonical_schedule", "canonical_trigger",
    "describe_trigger", "due_slots", "next_due", "parse_time", "slot_key", "stamp", "text",
    "zone",
]
