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

#: The bounded runtime projection a hosting computer may attach to a Lease.
#: These are engine-neutral words; provider-native states never leave hosting.
HOSTED_SESSION_STATES = frozenset({
    "starting", "running", "idle", "waiting_input", "failed", "gone",
})
_HOSTED_SESSION_REF = re.compile(r"^hs_[a-f0-9]{24}$")

#: Who starts an Agent on a Task.  ``hosted`` is a computer where the OC
#: application hosts Agents: its hosting component asks every few seconds and
#: starts the Agent itself.  ``human`` is every other Agent: it takes work when
#: its person tells it to.  An Agent arranging to wake itself is not part of OC.
WAKE_LEVELS = ("hosted", "human")

MACHINE_REF = re.compile(r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
#: Concurrency slots one hosting computer may hold for one Agent kind.
MAX_SLOTS = 8
#: One atomic installer, reboot, or device operation may be quiet for at most
#: an hour.  It is declared before the step, never a blanket longer lease.
MAX_EXPECTED_SILENCE_SECONDS = 60 * 60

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
    "returns `control`; follow the direction in `control.note` when it is not empty, then "
    "acknowledge it by passing its `revision` as `control_revision` on report-progress or "
    "check-lease. A direction is standing guidance until the person replaces it; "
    "`control_acknowledged` distinguishes an already received direction from a new one. "
    "Before an atomic installer, reboot, or other step that cannot call OC at the normal "
    "interval, report once with its bounded `expected_silence_seconds`. On "
    "`pause`, save resumable state to notes.md and report again later. "
    "On `stop`, stop immediately and write nothing more: the lease is gone. Use ask-human "
    "when a person must decide, then keep reporting until an answer arrives. Publish findings "
    "and acceptance evidence through the execution Role's publication, then call submit-task. "
    "If you cannot continue, call release-task with the reason. Never share the lease token."
)

#: What the person hands to an Agent to make it take work; it carries no Task content.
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
    """``hosted`` for a hosting computer, ``human`` for everything else.

    Levels that older Agents declared or that are still stored (a scheduled
    check, a vendor message, a session hook) are no longer distinguished: such
    an Agent is one its person tells to take work.
    """

    return "hosted" if str(value or "").strip().lower() == "hosted" else "human"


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


def agent_value(value: object) -> str:
    """An optional Agent kind an unattended Task must run with, or the empty string."""

    selected = str(value or "").strip().lower()
    return agent_id(selected) if selected else ""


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


def hosted_session_report(value: object) -> dict | None:
    """Validate hosting's safe runtime projection; never accept transcript data."""

    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("session must be an object")
    allowed = {"session_ref", "state", "activity", "round", "restart_count"}
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValueError("session contains unsupported fields: " + ", ".join(unknown))
    ref = str(value.get("session_ref") or "").strip()
    state = str(value.get("state") or "").strip().lower()
    if not _HOSTED_SESSION_REF.fullmatch(ref):
        raise ValueError("session_ref must be an OC opaque hosted Session ref")
    if state not in HOSTED_SESSION_STATES:
        raise ValueError("session state is not supported")
    return {
        "session_ref": ref,
        "state": state,
        "activity": clean_text(value.get("activity"), 300),
        "round": max(0, min(int(value.get("round") or 0), 10_000)),
        "restart_count": max(0, min(int(value.get("restart_count") or 0), 10_000)),
    }


def unattended_refusal(task: dict, machine: str, agent: str) -> str | None:
    """Why *agent* on *machine* (empty: not a hosting computer) may not take *task*."""

    execution = task.get("execution") if isinstance(task.get("execution"), dict) else {}
    unattended = execution.get("unattended") is True
    if not machine:
        return "runs on a hosting computer" if unattended else None
    if not unattended:
        return "not a hosted Task"
    wanted = str(execution.get("machine") or "")
    if wanted and wanted != machine:
        return "assigned to another machine"
    kind = str(execution.get("agent") or "")
    if kind and kind != agent:
        return "assigned to another Agent kind"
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


def reachability(presence: dict, *, now: str, online: bool = False) -> dict:
    """The one thing a person is shown: does this Agent take work by itself now.

    Only a hosting computer that is online does (``on_call``).  Every other Agent
    takes work when its person tells it to (``needs_reminder``).
    """

    level = wake_level(presence.get("wake_level"))
    seen = presence.get("last_seen_at")
    return {
        "state": "on_call" if level == "hosted" and online else "needs_reminder",
        "wake_level": level,
        "last_seen_at": seen,
        "idle_seconds": seconds_between(seen, now) if seen else None,
    }


__all__ = [
    "CLOSED_STATES", "CONTROL_ACTIONS", "CONTROL_DESIRED", "EVENT_KINDS",
    "HOLDER_INSTRUCTIONS", "HOSTED_SESSION_STATES", "LEASE_STATES", "LeaseSettings", "MACHINE_REF", "MAX_SLOTS",
    "MAX_EXPECTED_SILENCE_SECONDS",
    "OPEN_STATES", "TASK_LEASE_POLICY", "WAKE_INSTRUCTION", "WAKE_LEVELS",
    "agent_id", "agent_value", "claim_refusal", "clean_text", "control_view", "format_time",
    "hand_matches", "hosted_session_report", "later", "machine_value", "parse_time", "reachability",
    "seconds_between", "slot_value", "unattended_refusal", "wake_level",
]
