"""Pure rules of the Automation module: the seat, its definition and decisions.

OC has no model and runs no loop. A person names one of their connected Agents
as the *router* (中控); that Agent reads what arrives, decides what to do with
each item according to a written *definition*, and leaves a *decision* record.
This file holds the shapes and the deterministic rules; nothing here does I/O.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TYPE_ID = re.compile(r"^[a-z][a-z0-9-]{0,39}$")

SEAT_STATES = ("on", "paused")
#: How far the router may go on its own. ``relay`` is the narrow default.
AUTONOMY = ("relay", "ask", "auto")
#: What happens to an item of one type.
HANDLING = ("record", "tell", "ask", "auto")
OUTCOMES = ("relay", "open_work", "attach", "record", "ignore")
STRENGTHS = ("explicit", "inferred")
WAITING_ON = ("you", "router", "work", "done")

#: A router that has not checked in for this long is treated as absent, and
#: everything it has not handled goes back to the person.
SEAT_LIVENESS_SECONDS = 30 * 60
#: How long an item may wait for the router before it goes to the person.
ROUTER_GRACE_SECONDS = 10 * 60
#: Work a router may open in one day.
DAILY_WORK_LIMIT = 50
#: How often the router is asked to come back; the sentence and the role say so.
EXPECTED_INTERVAL_SECONDS = 5 * 60
#: Check-ins kept on the seat to measure how often the router really comes.
CHECK_IN_HISTORY = 6
#: A router whose typical gap is longer than the grace time misses items.
SLOW_INTERVAL_SECONDS = ROUTER_GRACE_SECONDS

UNCLASSIFIED = "unclassified"

DEFAULT_TALK = (
    "一句话说清，不超过 100 字。只在三种情况找我：需要我决定、有结果可以用了、事情卡住了。"
    "一次只问一个具体问题。我说过的事不用再确认第二遍。"
)

#: The types every new definition starts with. ``sources`` are Message types
#: that fall into the type without any judgement by the router.
BUILTIN_TYPES: tuple[dict, ...] = (
    {"id": "waiting", "name": "等我回答", "when": "有 Agent 在等我回答问题，或有内容等我确认。",
     "sources": ["work.lease.waiting", "project.knowledge-promotion.pending"],
     "handling": "tell", "project": ""},
    {"id": "blocked", "name": "执行受阻", "when": "任务卡住了，或者很久没有 Agent 来领。",
     "sources": ["work.lease.blocked", "work.dispatch.unclaimed"],
     "handling": "tell", "project": ""},
    {"id": "progress", "name": "任务动态", "when": "任务完成了，或者有新任务可以领。",
     "sources": ["work.lease.completed", "work.dispatch.available"],
     "handling": "record", "project": ""},
    {"id": "change", "name": "资料变更", "when": "Agent 改了项目、团队或任务里的内容。",
     "sources": ["project.change", "team.change", "work.change"],
     "handling": "record", "project": ""},
    {"id": "alert", "name": "系统告警", "when": "OC 自己的某个部分出了问题。",
     "sources": ["operations.component.red", "operations.learning_observability.stale"],
     "handling": "tell", "project": ""},
    {"id": "external", "name": "外部消息", "when": "从外部连接进来的消息。",
     "sources": ["information.event.received", "idea_factory.daily_top3"],
     "handling": "tell", "project": ""},
    {"id": "schedule", "name": "定时到点", "when": "你设成「先问我」的定时到点了。",
     "sources": ["automation.schedule.due"], "handling": "ask", "project": ""},
    {"id": UNCLASSIFIED, "name": "未分类", "when": "不属于上面任何一类。",
     "sources": [], "handling": "tell", "project": ""},
)


def text(value: object, field: str, maximum: int, *, required: bool = False) -> str:
    rendered = _CONTROL.sub("", str(value or "")).strip()
    if required and not rendered:
        raise ValueError(f"{field} is required")
    if len(rendered) > maximum:
        raise ValueError(f"{field} exceeds {maximum} characters")
    return rendered


def choice(value: object, field: str, allowed: tuple[str, ...], default: str = "") -> str:
    selected = str(value or default).strip().lower()
    if selected not in allowed:
        raise ValueError(f"{field} must be one of " + ", ".join(allowed))
    return selected


def principal_ref(value: object) -> str:
    rendered = str(value or "").strip()
    if not rendered:
        raise ValueError("principal is required")
    return rendered if rendered.startswith("principal://") else f"principal://{rendered}"


def parse_time(value: object) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(timezone.utc)


def later(value: str, seconds: int) -> str:
    moment = parse_time(value) + timedelta(seconds=int(seconds))
    return moment.isoformat().replace("+00:00", "Z")


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


# ----------------------------------------------------------------- definition
def _types(value: object) -> list[dict]:
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError("a definition needs at least one type")
    if len(value) > 40:
        raise ValueError("a definition holds at most 40 types")
    result: list[dict] = []
    seen: set[str] = set()
    claimed: dict[str, str] = {}
    for row in value:
        if not isinstance(row, dict):
            raise ValueError("each type must be an object")
        identity = str(row.get("id") or "").strip().lower()
        if not _TYPE_ID.fullmatch(identity):
            raise ValueError("a type id is lowercase letters, digits and hyphens")
        if identity in seen:
            raise ValueError(f"type {identity} is listed twice")
        seen.add(identity)
        sources = row.get("sources") or []
        if not isinstance(sources, (list, tuple)) or len(sources) > 40:
            raise ValueError("sources must be a short list of Message types")
        normalized_sources: list[str] = []
        for source in sources:
            name = text(source, "source", 128, required=True)
            if claimed.setdefault(name, identity) != identity:
                raise ValueError(f"source {name} belongs to two types")
            if name not in normalized_sources:
                normalized_sources.append(name)
        result.append({
            "id": identity,
            "name": text(row.get("name"), "type name", 40, required=True),
            "when": text(row.get("when"), "type description", 400),
            "sources": normalized_sources,
            "handling": choice(row.get("handling"), "handling", HANDLING, "tell"),
            "project": text(row.get("project"), "project", 120),
        })
    if UNCLASSIFIED not in seen:
        # The fallback type cannot be removed: every item must land somewhere.
        result.append(dict(next(row for row in BUILTIN_TYPES if row["id"] == UNCLASSIFIED)))
    return result


def default_definition(principal: str) -> dict:
    """What a person has before they save anything (version 0, never stored)."""

    body = {
        "direction": "", "talk": DEFAULT_TALK, "notes": "", "autonomy": "relay",
        "types": [dict(row, sources=list(row["sources"])) for row in BUILTIN_TYPES],
    }
    return {
        "schema": "oc.automation-definition/1", "principal_ref": principal_ref(principal),
        "version": 0, "previous": None, "saved_at": None, "saved_by": None,
        **body, "digest": _digest(body),
    }


def canonical_definition(command: dict, *, principal: str, version: int,
                         previous: int | None, saved_by: str, now: str) -> dict:
    body = {
        "direction": text(command.get("direction"), "direction", 4000),
        "talk": text(command.get("talk"), "talk", 2000),
        "notes": text(command.get("notes"), "notes", 4000),
        "autonomy": choice(command.get("autonomy"), "autonomy", AUTONOMY, "relay"),
        "types": _types(command.get("types")),
    }
    return {
        "schema": "oc.automation-definition/1", "principal_ref": principal_ref(principal),
        "version": int(version), "previous": previous, "saved_at": now,
        "saved_by": text(saved_by, "saved_by", 200, required=True),
        **body, "digest": _digest(body),
    }


def type_for(definition: dict, message_type: str) -> dict:
    """The type a Message type falls into without judgement, else the fallback."""

    fallback = None
    for row in definition["types"]:
        if message_type in row["sources"]:
            return row
        if row["id"] == UNCLASSIFIED:
            fallback = row
    return fallback or dict(next(row for row in BUILTIN_TYPES if row["id"] == UNCLASSIFIED))


def type_by_id(definition: dict, identity: str) -> dict | None:
    wanted = str(identity or "").strip().lower()
    return next((row for row in definition["types"] if row["id"] == wanted), None)


# ----------------------------------------------------------------------- seat
def canonical_seat(command: dict, *, principal: str, now: str,
                   previous: dict | None = None) -> dict:
    client = text(command.get("client_id"), "client_id", 200, required=True)
    return {
        "schema": "oc.automation-seat/1",
        "principal_ref": principal_ref(principal),
        "client_id": client,
        "label": text(command.get("label"), "label", 80) or client,
        "agent": text(command.get("agent"), "agent", 80),
        "state": choice(command.get("state"), "state", SEAT_STATES, "on"),
        "created_at": (previous or {}).get("created_at") or now,
        "updated_at": now,
        # A new binding has never been heard from, whoever sat there before.
        "last_check_in_at": (
            (previous or {}).get("last_check_in_at")
            if previous and previous.get("client_id") == client else None
        ),
        "check_ins": (
            list((previous or {}).get("check_ins") or [])
            if previous and previous.get("client_id") == client else []
        ),
        "last_wake_at": None,
        "revision": int((previous or {}).get("revision") or 0) + 1,
    }


def record_check_in(seat: dict, *, now: str, label: str = "") -> dict:
    """The seat after one check-in: the time, and the last few times to measure the gap."""

    history = [*list(seat.get("check_ins") or []), now][-CHECK_IN_HISTORY:]
    return {**seat, "last_check_in_at": now, "updated_at": now, "check_ins": history,
            "label": label or seat["label"], "revision": int(seat["revision"]) + 1}


def check_in_interval(seat: dict | None) -> int | None:
    """The typical gap between the router's recent check-ins, in seconds.

    ``None`` until there are three check-ins: two gaps say little.
    """

    history = sorted(str(item) for item in (seat or {}).get("check_ins") or [])
    if len(history) < 3:
        return None
    gaps = sorted(
        int((parse_time(later_one) - parse_time(earlier)).total_seconds())
        for earlier, later_one in zip(history, history[1:])
    )
    middle = len(gaps) // 2
    return gaps[middle] if len(gaps) % 2 else (gaps[middle - 1] + gaps[middle]) // 2


def seat_health(seat: dict | None, *, now: str) -> str:
    """``none`` / ``paused`` / ``waiting`` (never heard from) / ``on`` / ``slow`` / ``absent``.

    ``slow`` is a router that keeps coming, but typically less often than the
    grace time, so items reach the person before it sees them.
    """

    if not seat:
        return "none"
    if seat.get("state") == "paused":
        return "paused"
    seen = seat.get("last_check_in_at")
    if not seen:
        return "waiting"
    age = (parse_time(now) - parse_time(seen)).total_seconds()
    if age > SEAT_LIVENESS_SECONDS:
        return "absent"
    interval = check_in_interval(seat)
    return "slow" if interval is not None and interval > SLOW_INTERVAL_SECONDS else "on"


# ------------------------------------------------------------------- decision
def canonical_decision(command: dict, *, principal: str, actor: dict,
                       definition_version: int, now: str) -> dict:
    outcome = choice(command.get("outcome"), "outcome", OUTCOMES)
    message_ref = text(command.get("message_ref"), "message_ref", 48)
    if message_ref and not message_ref.startswith("message://"):
        raise ValueError("message_ref must be a message:// reference")
    task_ref = text(command.get("task_ref"), "task_ref", 200)
    if outcome in {"open_work", "attach"} and not task_ref:
        raise ValueError(f"{outcome} needs the Task it produced or joined")
    strength = choice(command.get("strength"), "strength", STRENGTHS, "inferred")
    quote = text(command.get("quote"), "quote", 1000)
    if strength == "explicit" and not quote:
        raise ValueError("an explicit decision quotes what the person said")
    value = {
        "schema": "oc.automation-decision/1",
        "principal_ref": principal_ref(principal),
        "message_ref": message_ref or None,
        "outcome": outcome,
        "type": text(command.get("type"), "type", 40) or UNCLASSIFIED,
        "note": text(command.get("note"), "note", 200),
        "task_ref": task_ref or None,
        "confirm": choice(command.get("confirm"), "confirm", ("", "pending", "confirmed"), ""),
        "strength": strength,
        "quote": quote,
        "actor": {
            "kind": choice(actor.get("kind"), "actor kind", ("router", "agent", "person")),
            "client_id": text(actor.get("client_id"), "client_id", 200),
            "label": text(actor.get("label"), "label", 80),
        },
        "definition_version": int(definition_version),
        "created_at": now,
    }
    seed = _digest({key: value[key] for key in (
        "principal_ref", "message_ref", "outcome", "type", "note", "task_ref",
        "strength", "quote", "actor", "created_at",
    )})
    value["decision_id"] = "dec_" + seed[:24]
    return value


def waiting_on(*, message: dict, effective_disposition: str, handling: str,
               decision: dict | None, task_open: bool, seat_state: str, now: str) -> str:
    """Who an item waits for. Exactly one answer, for every item.

    ``you``     a person has to look or act.
    ``router``  the router has it and is still within its grace time.
    ``work``    it turned into a Task that is still running.
    ``done``    nothing is owed.
    """

    if message.get("state") != "open" or effective_disposition == "acknowledged":
        return "done"
    required = message.get("kind") == "action_required"
    if not required and handling == "record":
        return "done"
    if decision is not None:
        outcome = decision.get("outcome")
        if decision.get("confirm") == "pending":
            return "you"
        if outcome in {"open_work", "attach"} and task_open:
            return "work"
        if required:
            return "you"
        if outcome == "relay":
            return "done" if effective_disposition == "read" else "you"
        return "done"
    if not required and effective_disposition == "read":
        return "done"
    if seat_state == "on" and message.get("priority") != "urgent":
        age = (parse_time(now) - parse_time(message["received_at"])).total_seconds()
        if age < ROUTER_GRACE_SECONDS:
            return "router"
    return "you"


__all__ = [
    "CHECK_IN_HISTORY", "EXPECTED_INTERVAL_SECONDS", "SLOW_INTERVAL_SECONDS",
    "check_in_interval", "record_check_in",
    "AUTONOMY", "BUILTIN_TYPES", "DAILY_WORK_LIMIT", "DEFAULT_TALK", "HANDLING", "OUTCOMES",
    "ROUTER_GRACE_SECONDS", "SEAT_LIVENESS_SECONDS", "SEAT_STATES", "STRENGTHS",
    "UNCLASSIFIED", "WAITING_ON", "canonical_decision", "canonical_definition",
    "canonical_seat", "choice", "default_definition", "later", "parse_time", "principal_ref",
    "seat_health", "text", "type_by_id", "type_for", "waiting_on",
]
