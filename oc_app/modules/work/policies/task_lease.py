"""OC's adjustable rules for one Agent's exclusive hold on one Task.

Pure decisions only: which Tasks may be claimed, how long a hold lasts, what a
holder is told to do next, and how reachable an Agent looks.  Persistence,
authorization and Task lifecycle stay with the Work application.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

TASK_LEASE_POLICY = {
    "policy_id": "oc.work.task-lease",
    "version": 1,
}

OPEN_STATES = frozenset({"active", "waiting_human"})
CLOSED_STATES = frozenset({"succeeded", "released", "expired", "revoked"})
LEASE_STATES = OPEN_STATES | CLOSED_STATES

#: What the human currently wants the holder to do.
CONTROL_DESIRED = frozenset({"continue", "pause", "stop"})
CONTROL_ACTIONS = frozenset({"stop", "pause", "resume", "steer"})

#: How an Agent says it learns that work is waiting, strongest first.
#: ``resident`` is OC Sprite: a process on the Agent's machine that asks every
#: few seconds and starts the Agent itself (ADR 0155).
WAKE_LEVELS = ("resident", "events", "provider", "channel", "session", "heartbeat", "human")
_PUSH_LEVELS = frozenset({"resident", "events", "provider", "channel", "session"})

#: Who runs an automatic Task: any Agent that claims it, or OC Sprite.
RUNNERS = ("agent", "sprite")
MACHINE_REF = re.compile(r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
#: Concurrency slots one Sprite machine may hold for one Agent kind.
MAX_SLOTS = 8

EVENT_KINDS = frozenset({
    "claimed", "progress", "asked", "answered", "control", "control_acked",
    "rejected", "submitted", "released", "expired", "revoked",
})

_AGENT = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

#: The fixed contract every holder receives with a claimed Task.
HOLDER_INSTRUCTIONS = (
    "You hold this Task exclusively until the lease ends. Enter the execution Role named "
    "in `execution.execution_ref` and work only on this Task. Call report-progress with one "
    "short sentence at least every `report_every_seconds`; each call extends the lease and "
    "returns `control`; follow the direction in `control.note` when it is not empty. On "
    "`pause`, save resumable state to notes.md and report again later. "
    "On `stop`, stop immediately and write nothing more: the lease is gone. Use ask-human "
    "when a person must decide, then keep reporting until an answer arrives. Publish findings "
    "and acceptance evidence through the execution Role's publication, then call submit-task. "
    "If you cannot continue, call release-task with the reason. Never share the lease token."
)

#: What a woken Agent is told; it carries no Task content.
WAKE_INSTRUCTION = (
    "Use the connected OC MCP: enter the `work/claim` Role and call next-task with your "
    "agent id. Follow the instructions returned with the Task. Delivery is not completion."
)


@dataclass(frozen=True, slots=True)
class LeaseSettings:
    ttl_seconds: int = 900
    wait_seconds: int = 7 * 24 * 3600
    max_expiries: int = 3
    unclaimed_seconds: int = 1800
    per_agent: int = 1

    @property
    def report_every_seconds(self) -> int:
        return max(30, self.ttl_seconds // 3)

    @classmethod
    def from_environment(cls, environment=None) -> "LeaseSettings":
        source = os.environ if environment is None else environment

        def bounded(name: str, default: int, low: int, high: int) -> int:
            try:
                value = int(str(source.get(name) or default))
            except (TypeError, ValueError):
                return default
            return max(low, min(value, high))

        return cls(
            ttl_seconds=bounded("OC_WORK_LEASE_TTL_SECONDS", 900, 60, 24 * 3600),
            wait_seconds=bounded("OC_WORK_LEASE_WAIT_SECONDS", 7 * 24 * 3600, 300, 30 * 24 * 3600),
            max_expiries=bounded("OC_WORK_LEASE_MAX_EXPIRIES", 3, 1, 20),
            unclaimed_seconds=bounded("OC_WORK_UNCLAIMED_ESCALATION_SECONDS", 1800, 60, 7 * 24 * 3600),
            per_agent=bounded("OC_WORK_LEASE_PER_AGENT", 1, 1, 16),
        )


def parse_time(value: object) -> datetime:
    """Parse an ISO instant; a naive value is refused rather than guessed."""

    parsed = datetime.fromisoformat(str(value or "").strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must carry a timezone")
    return parsed.astimezone(timezone.utc)


def format_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def later(now: str, seconds: int) -> str:
    return format_time(parse_time(now) + timedelta(seconds=int(seconds)))


def seconds_between(earlier: object, now: object) -> int:
    return int((parse_time(now) - parse_time(earlier)).total_seconds())


def agent_id(value: object) -> str:
    """A declared Agent kind such as ``claude`` or ``workbuddy``."""

    selected = str(value or "").strip().lower()
    if not _AGENT.fullmatch(selected):
        raise ValueError("agent must be a short lowercase id such as claude or workbuddy")
    return selected


def clean_text(value: object, limit: int, *, required: bool = False, label: str = "text") -> str:
    """Bound free text from an Agent or person before it is stored or shown."""

    selected = _CONTROL_CHARACTERS.sub("", str(value or "")).strip()
    if required and not selected:
        raise ValueError(f"{label} is required")
    return selected[:max(0, int(limit))]


def wake_level(value: object) -> str:
    selected = str(value or "human").strip().lower()
    if selected not in WAKE_LEVELS:
        raise ValueError("wake level must be one of " + ", ".join(WAKE_LEVELS))
    return selected


def claim_refusal(task: dict, *, automatic_only: bool) -> str | None:
    """Why *task* cannot be handed out now, or ``None`` when it can."""

    if task.get("status") != "ready":
        return "task is not ready"
    execution = task.get("execution") if isinstance(task.get("execution"), dict) else {}
    automatic = execution.get("mode") == "automatic"
    if automatic_only and not automatic:
        return "task is not automatic"
    if automatic:
        if execution.get("materials_committed") is not True:
            return "execution materials are not committed"
        allocation = task.get("allocation") if isinstance(task.get("allocation"), dict) else {}
        if not (execution.get("dispatchable") is True
                or allocation.get("state") == "no_team_required"):
            return "task has no dispatchable assignment"
    return None


def runner_value(value: object) -> str:
    """``agent`` (the default) or ``sprite``."""

    selected = str(value or "agent").strip().lower()
    if selected not in RUNNERS:
        raise ValueError("runner must be agent or sprite")
    return selected


def machine_value(value: object) -> str:
    """A ``machine://`` reference, or the empty string for any machine."""

    selected = str(value or "").strip().lower()
    if selected and not MACHINE_REF.fullmatch(selected):
        raise ValueError("machine must look like machine://name")
    return selected


def slot_value(value: object) -> int:
    try:
        selected = int(value or 0)
    except (TypeError, ValueError):
        raise ValueError("slot must be a small number") from None
    if not 0 <= selected < MAX_SLOTS:
        raise ValueError(f"slot must be between 0 and {MAX_SLOTS - 1}")
    return selected


def runner_refusal(task: dict, machine: str) -> str | None:
    """Why a caller on *machine* (empty: not a Sprite) may not take *task*."""

    execution = task.get("execution") if isinstance(task.get("execution"), dict) else {}
    runner = str(execution.get("runner") or "agent")
    wanted = str(execution.get("machine") or "")
    if not machine:
        return "runs unattended on a machine" if runner == "sprite" else None
    if runner != "sprite":
        return "not an unattended Task"
    if wanted and wanted != machine:
        return "assigned to another machine"
    return None


def hand_matches(required: object, agent: str, aliases: frozenset[str]) -> bool:
    """A Task without a required Hand is open to every Agent kind."""

    wanted = str(required or "").strip().lower()
    return not wanted or wanted == agent or wanted in aliases


def control_view(lease: dict) -> dict:
    """The instruction a holder receives with every answer from OC."""

    control = lease.get("control") if isinstance(lease.get("control"), dict) else {}
    desired = str(control.get("desired") or "continue")
    if lease.get("state") in CLOSED_STATES:
        desired = "stop"
    elif lease.get("state") == "waiting_human" and desired == "continue":
        desired = "wait"
    return {
        "desired": desired,
        # The person's standing direction; it survives a pause and a resume.
        "note": str(control.get("note") or ""),
        "pause_reason": str(control.get("pause_reason") or "") if desired == "pause" else "",
        "revision": int(lease.get("control_revision") or 0),
    }


def reachability(presence: dict, *, now: str) -> dict:
    """Derive the one thing a person is shown: how soon this Agent answers."""

    level = str(presence.get("wake_level") or "human")
    minutes = int(presence.get("heartbeat_minutes") or 0)
    seen = presence.get("last_seen_at")
    idle = seconds_between(seen, now) if seen else None
    latency = presence.get("last_wake_latency_seconds")
    pending = bool(presence.get("probe_sent_at")) and not presence.get("probe_answered_at")
    if pending:
        # An unanswered probe means reachability is not established yet.
        state = "needs_reminder"
    elif level in _PUSH_LEVELS and isinstance(latency, int) and latency <= 120:
        state = "on_call"
    elif level == "heartbeat" and minutes > 0 and idle is not None and idle <= 2 * minutes * 60:
        state = "periodic"
    else:
        state = "needs_reminder"
    return {
        "state": state,
        "wake_level": level,
        "heartbeat_minutes": minutes or None,
        "last_seen_at": seen,
        "idle_seconds": idle,
        "last_wake_latency_seconds": latency if isinstance(latency, int) else None,
        "probe_pending": pending,
    }


__all__ = [
    "CLOSED_STATES", "CONTROL_ACTIONS", "CONTROL_DESIRED", "EVENT_KINDS",
    "HOLDER_INSTRUCTIONS", "LEASE_STATES", "LeaseSettings", "MACHINE_REF", "MAX_SLOTS",
    "OPEN_STATES", "RUNNERS", "TASK_LEASE_POLICY", "WAKE_INSTRUCTION", "WAKE_LEVELS",
    "agent_id", "claim_refusal", "clean_text", "control_view", "format_time",
    "hand_matches", "later", "machine_value", "parse_time", "reachability",
    "runner_refusal", "runner_value", "seconds_between", "slot_value", "wake_level",
]
