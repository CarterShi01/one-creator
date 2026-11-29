"""Agents claim, report on and submit Tasks under one exclusive lease per Task.

OC never enters an Agent Session.  An Agent that is awake calls in, receives a
Task and a secret lease token, and every later call both extends the lease and
returns what the person currently wants (continue, pause, stop).  A lease that
is not extended expires and the Task is offered again.  Work stays the only
authority for Task lifecycle; this application only decides who may move it.

A dispatch scope is one Project, or ``None`` for the Tasks without a Project;
those are governed by the global pause only.

A lease row and its Task row are written by different stores, so ending a
lease without success is two steps: the lease is closed with a pending
give-back, then the Task returns to the board and the give-back is marked done.
A step that fails or is interrupted leaves the marker, and the next lease
operation or sweep finishes the job.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from ..domain import LeaseConflict
from ..policies.task_lease import (
    CLOSED_STATES,
    CONTROL_ACTIONS,
    HOLDER_INSTRUCTIONS,
    OPEN_STATES,
    TASK_LEASE_POLICY,
    LeaseSettings,
    MAX_EXPECTED_SILENCE_SECONDS,
    agent_id,
    claim_refusal,
    clean_text,
    control_view,
    format_time,
    hand_matches,
    hosted_session_report,
    later,
    machine_value,
    parse_time,
    reachability,
    unattended_refusal,
    seconds_between,
    slot_value,
    wake_level,
)

#: A hosted Agent asks every few seconds; quieter than this means it is not running.
HOSTED_ONLINE_SECONDS = 90
#: What an Agent may ask a person through ``ask-human``.
QUESTION_KINDS = ("question", "permission")
#: The answers a permission question accepts, in the order pages show them.
PERMISSION_CHOICES = ("allow_once", "allow_always", "reject")

#: How often a hosting computer's frequent calls may rewrite its presence row.
_PRESENCE_TOUCH_SECONDS = 30
from .hosting_connections import HostingConnections
from .service import WorkActor

TENANT_SCOPE = "tenant"


class LeaseStore(Protocol):
    def create(self, lease: dict, token_hash: str) -> dict: ...
    def get(self, lease_id: str) -> dict | None: ...
    def by_token(self, token_hash: str) -> dict | None: ...
    def open_for_task(self, task_id: str) -> dict | None: ...
    def history(self, task_id: str, *, limit: int = 20) -> list[dict]: ...
    def save(self, lease: dict, *, expected_revision: int) -> dict: ...
    def open_expired(self, now: str, *, limit: int = 200) -> list[dict]: ...
    def unsettled(self, *, limit: int = 200) -> list[dict]: ...
    def open_for_holder(self, holder_key: str) -> list[dict]: ...
    def open_all(self, projects: tuple[str | None, ...] | None = None, *,
                 limit: int = 500) -> list[dict]: ...
    def append_event(self, lease: dict, kind: str, *, actor: str, summary: str,
                     detail: dict | None = None, at: str) -> dict: ...
    def events(self, task_id: str, *, limit: int = 200) -> list[dict]: ...
    def control(self, scope: str) -> dict: ...
    def set_control(self, scope: str, *, paused: bool, note: str, actor: str,
                    at: str) -> dict: ...
    def presence(self, agent_key: str) -> dict | None: ...
    def save_presence(self, presence: dict) -> dict: ...
    def presences(self, principal: str, *, limit: int = 100) -> list[dict]: ...
    def delete_presence(self, agent_key: str) -> None: ...
    def sync_offers(self, project: str | None, task_ids: list[str], *,
                    at: str) -> tuple[dict[str, str], list[str]]: ...


class LeaseAttention(Protocol):
    """Durable attention for people and wake-ups for Agents."""

    def available(self, project: str | None, *, count: int, at: str) -> dict | None: ...
    def resolve_available(self, project: str | None, *, at: str) -> int: ...
    def unclaimed(self, project: str | None, task: dict, *, at: str) -> dict | None: ...
    def resolve_unclaimed(self, task_id: object, *, at: str) -> int: ...
    def waiting(self, lease: dict, *, at: str) -> dict: ...
    def resolve_waiting(self, lease: dict, *, at: str) -> int: ...
    def blocked(self, lease: dict, *, reason: str, at: str) -> dict | None: ...
    def resolve_blocked(self, task_id: object, *, at: str) -> int: ...
    def completed(self, lease: dict, *, at: str) -> dict: ...


#: Credential kinds that are an Agent connection rather than a person's session.
_AGENT_CREDENTIALS = frozenset({"hand", "oauth_mcp"})


def _token_hash(token: object) -> str:
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def _project_scope(project: str) -> str:
    return f"project://{project}"


def _flag(value: object, label: str) -> bool:
    """HTTP bodies are untyped: the string "false" must not read as true."""

    if not isinstance(value, bool):
        raise ValueError(f"{label} must be true or false")
    return value


#: Agent kinds a registered OAuth client name reveals (05-F9); anything else is unknown.
_CLIENT_NAME_KINDS = (
    (re.compile(r"claude", re.I), "claude-code"),
    (re.compile(r"codex", re.I), "codex"),
    (re.compile(r"copilot", re.I), "copilot"),
    (re.compile(r"(?:^|[^a-z0-9])pi(?:$|[^a-z0-9])", re.I), "pi"),
)


def agent_kind_from_client_name(name: object) -> str:
    """The Agent kind its OAuth client registered under, or ``unknown``; never guessed further."""
    text = str(name or "")
    return next((kind for pattern, kind in _CLIENT_NAME_KINDS if pattern.search(text)), "unknown")


@dataclass(slots=True)
class WorkLeaseApplication:
    work: Any
    repository: LeaseStore
    actor: Callable[[], WorkActor]
    clock: Callable[[], str]
    #: Facts about the credential behind this call (``client_id``, ``label``);
    #: empty for a signed-in person.
    credential: Callable[[], dict] | None = None
    settings: LeaseSettings = field(default_factory=LeaseSettings)
    attention: LeaseAttention | None = None
    #: Other ids the same Agent kind answers to, from the adapter catalog.
    agent_aliases: Callable[[str], frozenset[str]] | None = None
    project_slugs: Callable[[], tuple[str, ...]] | None = None
    audit: Callable[[dict], object] | None = None
    changes: ChangePublisher | None = None
    #: Which hosting computers hold a wake connection now (ADR 0173); their
    #: online state follows the connection instead of the last call.
    hosting: HostingConnections | None = None
    #: The current person's Agent connections that hold a live MCP
    #: authorization (``client_id``, ``label``, ``connected_at``,
    #: ``last_seen_at``).  Read from Account; Work never stores them.
    connections: Callable[[], list[dict]] | None = None

    # ------------------------------------------------------------ helpers
    def _save_lease(self, lease: dict, *, expected_revision: int,
                    change: str | None = "state") -> dict:
        """Write a lease; publish *change* unless it is a pure renewal (``None``)."""

        saved = self.repository.save(lease, expected_revision=expected_revision)
        if change is not None:
            emit_change(self.changes, "work", str(saved["task_id"]),
                        scope=_lease_scope(saved, change))
        return saved

    @staticmethod
    def _with_hosted_session(lease: dict, report: object, *, now: str) -> tuple[dict, bool]:
        """Merge one safe hosting projection and say whether a visible fact changed."""

        value = hosted_session_report(report)
        if value is None:
            return lease, False
        holder = lease.get("holder") or {}
        if not holder.get("machine"):
            raise ValueError("only a hosting computer reports a runtime Session")
        previous = lease.get("session") if isinstance(lease.get("session"), dict) else None
        visible_changed = previous is None or any(
            previous.get(key) != value.get(key)
            for key in ("session_ref", "state", "activity", "round", "restart_count")
        )
        if not visible_changed:
            return lease, False
        started = previous.get("started_at") if previous and previous.get("session_ref") == value["session_ref"] else now
        return {**lease, "session": {**value, "started_at": started, "updated_at": now}}, True

    def _save_presence(self, presence: dict, *, previous: dict | None, now: str) -> dict:
        """Write a presence row; publish only what a person can see change (ADR 0173).

        A fresher ``last_seen_at`` alone is liveness and stays silent; a new row,
        changed facts or coming back online are published as ``agent``.
        """

        saved = self.repository.save_presence(presence)
        if (previous is None or _facts(previous) != _facts(saved)
                or self._online(saved, now) != self._online(previous, now)):
            self._agents_changed(saved["principal"])
        return saved

    def _agents_changed(self, principal: str) -> None:
        emit_change(self.changes, "agent", f"principal://{principal}",
                    scope={"origin": "presence"})

    def _online(self, presence: dict, now: str) -> bool:
        """A wake-connected hosting computer is online exactly while connected."""

        if presence.get("wake_stream") and self.hosting is not None:
            return self.hosting.connected(presence.get("principal"), presence.get("client_id"),
                                          presence.get("machine"))
        return _seen_recently(presence, now)

    def _now(self) -> str:
        """The current instant in the one format every stored time uses."""

        return format_time(parse_time(self.clock()))

    def _accepting(self, project: str | None) -> bool:
        """Whether automatic Tasks of one scope are handed out to Agents now."""

        return self._paused(project) is None

    def _holder(self, agent: object, *, machine: object = None, slot: object = None,
                machine_label: object = None) -> dict:
        selected = agent_id(agent)
        where = machine_value(machine)
        principal = str(self.actor().principal_id)
        facts = dict(self.credential() or {}) if self.credential is not None else {}
        client = clean_text(facts.get("client_id"), 200)
        parts = [principal, client, selected]
        holder: dict = {}
        if where:
            # A hosting computer: each concurrency slot on a machine holds its own lease.
            number = slot_value(slot)
            parts += [where, str(number)]
            holder = {"machine": where, "slot": number,
                      "machine_label": (clean_text(machine_label, 120)
                                        or where.removeprefix("machine://"))}
        key = hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()[:32]
        return {
            "principal": principal, "client_id": client, "agent": selected,
            "label": clean_text(facts.get("label"), 120) or selected, "key": key, **holder,
        }

    @staticmethod
    def _presence_key(holder: dict) -> str:
        """Presence is per Agent kind and machine, never per concurrency slot."""

        if not holder.get("machine"):
            return holder["key"]
        return hashlib.sha256("\0".join((
            holder["principal"], holder["client_id"], holder["agent"], holder["machine"],
        )).encode("utf-8")).hexdigest()[:32]

    def _attend(self, operation: str, *args: object, **kwargs: object) -> object | None:
        """Attention is an observer: a Message failure never undoes a lease change."""

        if self.attention is None:
            return None
        try:
            return getattr(self.attention, operation)(*args, **kwargs)
        except Exception:
            return None

    def _record(self, action: str, lease: dict, **facts: object) -> None:
        if self.audit is None:
            return
        try:
            self.audit({
                "action": action, "lease_id": lease["lease_id"],
                "project": lease["project"], "task_id": lease["task_id"],
                "actor": str(self.actor().principal_id), "occurred_at": self._now(), **facts,
            })
        except Exception:
            pass

    def _via(self) -> str:
        """The Agent connection a call came through; empty for the person themself.

        Every credential acts as its owner, so without this a router answering
        for a person cannot be told apart from the person answering.
        """

        facts = dict(self.credential() or {}) if self.credential is not None else {}
        if str(facts.get("kind") or "") not in _AGENT_CREDENTIALS:
            return ""
        return clean_text(facts.get("label") or facts.get("client_id"), 120)

    def _event(self, lease: dict, kind: str, summary: str, *, actor: str | None = None,
               detail: dict | None = None, at: str | None = None) -> None:
        """Append to the timeline; it observes state and never decides it."""

        try:
            self.repository.append_event(
                lease, kind, actor=actor or str(self.actor().principal_id),
                summary=clean_text(summary, 500), detail=detail, at=at or self._now(),
            )
            emit_change(self.changes, "work", str(lease["task_id"]))
        except Exception:
            pass

    @staticmethod
    def _public(lease: dict) -> dict:
        """The lease as anyone but its holder may see it; the token never appears."""

        holder = lease.get("holder") or {}
        value = {
            "lease_id": lease["lease_id"], "project": lease["project"],
            "task_id": lease["task_id"], "attempt_no": lease["attempt_no"],
            "state": lease["state"], "expires_at": lease["expires_at"],
            "holder": {"agent": holder.get("agent"), "label": holder.get("label"),
                       "key": holder.get("key"),
                       **({"machine": holder.get("machine"),
                           "machine_label": holder.get("machine_label"),
                           "slot": holder.get("slot")} if holder.get("machine") else {})},
            "control": control_view(lease),
            "control_delivered": (
                int(lease.get("acked_control_revision") or 0)
                >= int(lease.get("control_revision") or 0)
            ),
            "question": lease.get("question"),
            "answer": lease.get("answer"),
            "last_progress": lease.get("last_progress"),
            "close": lease.get("close"),
            "created_at": lease["created_at"], "updated_at": lease["updated_at"],
        }
        if holder.get("machine") and isinstance(lease.get("session"), dict):
            value["session"] = dict(lease["session"])
        return value

    def _paused(self, project: str | None) -> dict | None:
        tenant = self.repository.control(TENANT_SCOPE)
        if tenant["paused"]:
            return tenant
        if project is None:
            return None
        scoped = self.repository.control(_project_scope(project))
        if scoped["paused"]:
            return scoped
        return None

    def _claimable(self, project: str | None) -> list[dict]:
        """Automatic Tasks that could be handed out now, oldest first.

        A Task that someone still holds is never on offer, even if a person
        moved it back to the to-do column in the meantime.
        """

        held = {str(row["task_id"]) for row in self.repository.open_all((project,))}
        rows = [
            task for task in self.work.lease_tasks(project)
            if str(task["id"]) not in held
            and claim_refusal(task, automatic_only=True) is None
        ]
        return sorted(rows, key=lambda task: int(task["id"]))

    def _refresh_attention(self, project: str | None, *, now: str) -> dict[str, str]:
        """Record which Tasks are on offer and keep the Messages about them in step.

        Returns each offered Task id with the instant it was first offered.
        """

        try:
            rows = self._claimable(project) if self._accepting(project) else []
            offers, dropped = self.repository.sync_offers(
                project, [str(task["id"]) for task in rows], at=now,
            )
        except Exception:
            return {}
        for task_id in dropped:
            self._attend("resolve_unclaimed", task_id, at=now)
        if rows:
            self._attend("available", project, count=len(rows), at=now)
        else:
            self._attend("resolve_available", project, at=now)
        return offers

    # ------------------------------------------------------------ closing
    def _close(self, lease: dict, state: str, *, reason: str, detail: str = "",
               now: str) -> dict:
        """End a lease whose Task needs no give-back (finished, or never moved)."""

        closed = {
            **lease, "state": state, "updated_at": now,
            "close": {"reason": reason, "detail": clean_text(detail, 500), "at": now},
        }
        return self._save_lease(closed, expected_revision=int(lease["revision"]))

    def _finish(self, lease: dict, state: str, *, reason: str, blocked: bool, now: str,
                detail: str = "", exhausted: bool = False) -> dict:
        """End a lease without success and give its Task back to the board."""

        close = {"reason": reason, "detail": clean_text(detail, 500), "at": now}
        if exhausted:
            close["exhausted"] = True
        closed = self._save_lease({
            **lease, "state": state, "updated_at": now, "close": close,
            "give_back": {"state": "pending", "blocked": bool(blocked)},
        }, expected_revision=int(lease["revision"]))
        try:
            return self._settle(closed)
        except Exception:
            # The pending marker stays; the next operation or sweep settles it.
            return closed

    def _settle(self, lease: dict) -> dict:
        """Complete a pending give-back; safe to repeat."""

        pending = lease.get("give_back") or {}
        if pending.get("state") != "pending":
            return lease
        self._return_task(lease, blocked=bool(pending.get("blocked")))
        return self._save_lease(
            {**lease, "give_back": {**pending, "state": "done"}},
            expected_revision=int(lease["revision"]),
        )

    def _return_task(self, lease: dict, *, blocked: bool) -> None:
        """Move a still-running Task off ``running``; anything else is left alone.

        A person who already moved the Task (to blocked, to-do or done) made a
        newer decision, and a Task that has a new holder is no longer ours.
        """

        task_id = str(lease["task_id"])
        task = self.work.lease_task(task_id)
        if task is None or task.get("status") != "running":
            return
        if self.repository.open_for_task(task_id) is not None:
            return
        self.work.lease_transition(
            task_id, "blocked" if blocked else "todo",
            expected_revision=str(task.get("revision")),
        )

    def _prior_expiries(self, task_id: str) -> int:
        """Expiries in a row before this one, since a person last unblocked the Task."""

        count = 0
        for row in self.repository.history(task_id, limit=self.settings.max_expiries + 2):
            if row["state"] in OPEN_STATES:
                continue
            if row["state"] != "expired" or (row.get("close") or {}).get("exhausted"):
                break
            count += 1
        return count

    def _expire(self, lease: dict, *, now: str) -> dict | None:
        lease = self._end_if_task_closed(lease, now=now)
        if lease["state"] in CLOSED_STATES:
            return lease
        exhausted = (
            self._prior_expiries(str(lease["task_id"])) + 1
            >= self.settings.max_expiries
        )
        try:
            closed = self._finish(lease, "expired", reason="expired", blocked=exhausted,
                                  exhausted=exhausted, now=now)
        except LeaseConflict:
            return None
        self._event(closed, "expired", "The lease was not renewed in time", actor="system",
                    detail={"exhausted": exhausted}, at=now)
        self._attend("resolve_waiting", closed, at=now)
        if exhausted:
            self._attend("blocked", closed, reason="expired", at=now)
        self._refresh_attention(closed["project"], now=now)
        return closed

    def _expire_due(self, *, now: str) -> int:
        """Expire overdue holds and finish any give-back an earlier call left pending."""

        expired = sum(
            self._expire(lease, now=now) is not None
            for lease in self.repository.open_expired(now)
        )
        for lease in self.repository.unsettled():
            try:
                self._settle(lease)
            except Exception:
                continue
            self._refresh_attention(lease["project"], now=now)
        return expired

    def sweep(self) -> dict:
        """Run the dispatch sweep now; an owner's operation."""

        if not self.actor().founder:
            raise PermissionError("only an owner may run the dispatch sweep")
        return self.sweep_unattended()

    def sweep_unattended(self) -> dict:
        """Expire overdue leases and raise attention for Tasks nobody claims.

        Every lease operation already expires overdue holds on its way in, so a
        periodic caller is needed only for the second half: noticing that
        offered Tasks have waited too long.  The serving process calls this on
        a clock; it carries no caller and reveals nothing but counts.
        """

        now = self._now()
        expired = self._expire_due(now=now)
        unclaimed = 0
        slugs = tuple(self.project_slugs()) if self.project_slugs is not None else ()
        for project in (*slugs, None):
            try:
                unclaimed += self._escalate_unclaimed(project, now=now)
            except Exception:
                continue
        return {"ok": True, "expired": expired, "unclaimed": unclaimed, "observed_at": now}

    def _escalate_unclaimed(self, project: str | None, *, now: str) -> int:
        offers = self._refresh_attention(project, now=now)
        raised = 0
        for task_id, offered_at in sorted(offers.items(), key=lambda item: int(item[0])):
            if seconds_between(offered_at, now) < self.settings.unclaimed_seconds:
                continue
            if self._attend("unclaimed", project, {"id": task_id}, at=now) is not None:
                raised += 1
        return raised

    # ------------------------------------------------------------ holding
    def _held(self, token: object, *, now: str) -> tuple[dict | None, dict | None]:
        """Return ``(lease, None)`` for a live hold or ``(None, ended)`` otherwise."""

        lease = self.repository.by_token(_token_hash(token))
        if lease is None:
            raise PermissionError("unknown lease token")
        if (lease.get("holder") or {}).get("principal") != str(self.actor().principal_id):
            raise PermissionError("lease belongs to another principal")
        # A holder whose access to the Task's scope was withdrawn may not keep acting on it.
        self._require_scope_write(lease["project"])
        if lease["state"] in OPEN_STATES and lease["expires_at"] <= now:
            lease = self._expire(lease, now=now) or self.repository.get(lease["lease_id"]) or lease
        if lease["state"] in OPEN_STATES:
            lease = self._end_if_task_closed(lease, now=now)
        if lease["state"] in CLOSED_STATES:
            return None, {
                "ok": False, "ended": True, "state": lease["state"],
                "lease_id": lease["lease_id"], "close": lease.get("close"),
                "control": control_view(lease),
            }
        return lease, None

    def _end_if_task_closed(self, lease: dict, *, now: str) -> dict:
        """A Task that is finished or archived no longer has anything to hold."""

        task = self.work.lease_task(str(lease["task_id"]))
        if task is not None and task.get("status") not in {"done", "archived"}:
            return lease
        try:
            closed = self._close(lease, "revoked", reason="task-closed", now=now)
        except LeaseConflict:
            return self.repository.get(lease["lease_id"]) or lease
        self._event(closed, "revoked", "The Task was finished or archived",
                    actor="system", at=now)
        self._attend("resolve_waiting", closed, at=now)
        return closed

    def end_task_leases(self, task_id: str) -> int:
        """A person finished or archived the Task: end its open lease now.

        Without this the hold lasted until its holder's next call or its
        expiry (up to the seven-day wait for an answer).
        """

        lease = self.repository.open_for_task(str(task_id))
        if lease is None:
            return 0
        closed = self._end_if_task_closed(lease, now=self._now())
        if closed["state"] in CLOSED_STATES:
            self._refresh_attention(closed["project"], now=self._now())
            return 1
        return 0

    def _touch_presence(self, holder: dict, *, now: str, level: object = None,
                        projects: tuple[str, ...] | None = None,
                        machine_facts: dict | None = None, frequent: bool = False) -> dict:
        key = self._presence_key(holder)
        previous = self.repository.presence(key)
        current = previous or {
            "agent_key": key, "principal": holder["principal"],
            "client_id": holder["client_id"], "agent": holder["agent"],
            "label": holder["label"], "wake_level": "human", "created_at": now,
        }
        if (frequent and level is None and current.get("last_seen_at")
                and seconds_between(current["last_seen_at"], now) < _PRESENCE_TOUCH_SECONDS):
            # A hosting computer calls every few seconds; its row only needs a fresh time now and then.
            return current
        updated = {**current, "label": holder["label"], "last_seen_at": now}
        if holder.get("machine"):
            label = holder.get("machine_label") or holder["machine"]
            if (current.get("machine_label")
                    and label == holder["machine"].removeprefix("machine://")):
                # A call that names no label keeps the one the computer registered.
                label = current["machine_label"]
            updated.update(machine=holder["machine"], machine_label=label)
        if machine_facts:
            updated.update(machine_facts)
        if level is not None:
            updated["wake_level"] = wake_level(level)
        if projects is not None:
            updated["projects"] = list(projects)
        return self._save_presence(updated, previous=previous, now=now)

    # ------------------------------------------------------- Agent-facing
    def register_agent(self, agent: str, wake: str = "human", *,
                       projects: list[str] | None = None,
                       machine: str | None = None, machine_label: str | None = None,
                       capacity: int | None = None, version: str | None = None) -> dict:
        """Declare this Agent's kind and the Projects it serves.

        ``projects`` names the Projects this Agent works on; ``next-task`` then
        offers only their Tasks. Without it the Agent is offered every Project
        it may write to.

        An Agent takes work when its person tells it to. Only a hosting
        computer (``wake="hosted"``) takes work by itself; it also names its
        machine, how many Tasks it runs at once and its version.
        """

        holder = self._holder(agent, machine=machine, machine_label=machine_label)
        now = self._now()
        hosted = str(wake or "").strip().lower() == "hosted"
        facts = None
        if holder.get("machine"):
            if not hosted:
                raise ValueError("a machine is declared only by a hosting computer (wake hosted)")
            facts = {
                "runner": "hosting",
                "capacity": max(1, min(int(capacity or 1), 8)),
                "version": clean_text(version, 40),
            }
        elif hosted:
            raise ValueError("the hosted wake level belongs to a hosting computer and needs a machine")
        served = None
        if projects is not None:
            if not isinstance(projects, list) or len(projects) > 64:
                raise ValueError("projects must be a list of at most 64 Project slugs")
            served = tuple(sorted({self._require_project(str(item)) for item in projects}))
        presence = self._touch_presence(
            holder, now=now, level="hosted" if hosted else "human",
            projects=served, machine_facts=facts,
        )
        return {
            "ok": True, "agent": self._agent_view(presence, now=now),
            "next_step": (
                "Nothing more is needed. When your person tells you to take work from OC, "
                "call next-task with your agent id."
            ),
        }

    def next_task(self, agent: str, project: str | None = None, *,
                  machine: str | None = None, slot: int | None = None) -> dict:
        """Claim the next automatic Task this Agent may run, or say why there is none.

        A hosting computer names its *machine* and concurrency *slot*; it is offered only
        unattended Tasks for that machine, and other callers never see those.
        """

        holder = self._holder(agent, machine=machine, slot=slot)
        hosted = bool(holder.get("machine"))
        now = self._now()
        self._expire_due(now=now)
        presence = self._touch_presence(holder, now=now, frequent=hosted)
        retry = self.settings.report_every_seconds
        if self.repository.control(TENANT_SCOPE)["paused"]:
            return {"ok": True, "work": None, "reason": "paused", "retry_after_seconds": retry}
        held = self.repository.open_for_holder(holder["key"])
        if len(held) >= self.settings.per_agent:
            return {
                "ok": True, "work": None, "reason": "busy", "retry_after_seconds": retry,
                "held": [self._public(row) for row in held],
            }
        aliases = (self.agent_aliases(holder["agent"]) if self.agent_aliases is not None
                   else frozenset())
        skipped: list[dict] = []
        served = presence.get("projects")
        if not project and served:
            # An Agent that names its Projects is offered only their Tasks.
            candidates = tuple(slug for slug in served if self._can_write(slug))
        else:
            candidates = self._candidate_scopes(project)
        for slug in candidates:
            if not self._accepting(slug):
                continue
            for task in self._claimable(slug):
                refusal = unattended_refusal(task, holder.get("machine") or "", holder["agent"])
                if refusal is not None:
                    if not hosted:
                        skipped.append({"task_ref": task.get("ref"), "reason": refusal})
                    continue
                if not hand_matches((task.get("execution") or {}).get("hand"),
                                    holder["agent"], aliases):
                    skipped.append({"task_ref": task.get("ref"), "reason": "another Agent kind"})
                    continue
                try:
                    return self._claim(slug, task, holder, now=now)
                except LeaseConflict:
                    continue
                except (RuntimeError, ValueError) as error:
                    skipped.append({"task_ref": task.get("ref"), "reason": str(error)[:200]})
        for slug in candidates if not hosted else ():
            # Work this Agent kind cannot take still needs someone's attention.
            # A hosting computer asks every few seconds; the serving sweep covers it.
            self._escalate_unclaimed(slug, now=now)
        return {"ok": True, "work": None, "reason": "none", "retry_after_seconds": retry,
                "skipped": skipped[:20]}

    def claim_task(self, task_id: str, agent: str, *, project: str | None = None) -> dict:
        """Claim one named ready Task, automatic or manual."""

        holder = self._holder(agent)
        now = self._now()
        self._expire_due(now=now)
        self._touch_presence(holder, now=now)
        slug, task = self._task_scope(task_id, project, write=True)
        paused = self._paused(slug)
        if paused is not None:
            raise RuntimeError("dispatch is paused for " + paused["scope"])
        refusal = claim_refusal(task, automatic_only=False)
        if refusal is not None:
            raise ValueError(refusal)
        aliases = (self.agent_aliases(holder["agent"]) if self.agent_aliases is not None
                   else frozenset())
        if not hand_matches((task.get("execution") or {}).get("hand"), holder["agent"], aliases):
            raise ValueError("this Task is assigned to another Agent kind")
        refusal = unattended_refusal(task, "", holder["agent"])
        if refusal is not None:
            raise ValueError("this Task " + refusal)
        if len(self.repository.open_for_holder(holder["key"])) >= self.settings.per_agent:
            raise RuntimeError("this Agent already holds its maximum number of Tasks")
        return self._claim(slug, task, holder, now=now)

    def _candidate_scopes(self, project: str | None) -> tuple[str | None, ...]:
        """The writable scopes to serve: one named, or every Project plus no Project."""

        if project == "none":
            return (None,)
        if project:
            try:
                return (self._require_scope_write(project),)
            except (PermissionError, KeyError, ValueError):
                return ()
        actor = self.actor()
        slugs = tuple(self.project_slugs()) if self.project_slugs is not None else ()
        if not actor.founder:
            slugs = tuple(slug for slug in slugs if slug in actor.allowed_projects) or tuple(
                actor.allowed_projects)
        return tuple(scope for scope in (*sorted(set(slugs)), None) if self._can_write(scope))

    def _require_scope_write(self, project: str | None) -> str | None:
        return self.work.authorize_lease_scope(project, write=True)

    def _require_project(self, project: str) -> str:
        """A named Project (never the no-Project scope) the caller may write to."""

        slug = self._require_scope_write(project)
        if slug is None:
            raise ValueError("projects must name Projects")
        return slug

    def _can_write(self, project: str | None) -> bool:
        try:
            self._require_scope_write(project)
        except (PermissionError, KeyError, ValueError):
            return False
        return True

    def _claim(self, project: str | None, task: dict, holder: dict, *, now: str) -> dict:
        self._require_scope_write(project)
        descriptor = self.work.task_execution(str(task["id"]))
        token = secrets.token_urlsafe(32)
        lease = self.repository.create({
            "schema_version": "oc.work-task-lease/1", **TASK_LEASE_POLICY,
            "lease_id": "wl_" + secrets.token_hex(16),
            "project": project, "task_id": str(task["id"]), "state": "active",
            "holder": holder, "task_revision": str(task.get("revision") or ""),
            "execution": descriptor, "expires_at": later(now, self.settings.ttl_seconds),
            "control": {"desired": "continue", "note": "", "pause_reason": ""},
            "control_revision": 0, "acked_control_revision": 0,
            "question": None, "answer": None, "last_progress": None, "close": None,
            "created_at": now, "updated_at": now,
        }, _token_hash(token))
        emit_change(self.changes, "work", str(task["id"]), scope=_lease_scope(lease, "claim"))
        try:
            moved = self.work.lease_transition(
                str(task["id"]), "running", expected_revision=str(task.get("revision")),
            )["task"]
        except Exception as error:
            # The Task was never moved for this lease, so there is nothing to give back.
            self._close(lease, "released", reason="task-changed", detail=str(error), now=now)
            raise LeaseConflict("Task changed while it was being claimed") from error
        try:
            # Compile the predecessors' findings only once the Task is really held.
            prepared = self.work.prepare_context(str(task["id"]))
        except (RuntimeError, FileNotFoundError):
            prepared = None
        where = f" on {holder['machine_label']}" if holder.get("machine") else ""
        self._event(lease, "claimed", f"Claimed by {holder['label']}{where}",
                    detail={"attempt_no": lease["attempt_no"], "agent": holder["agent"],
                            **({"machine": holder["machine"], "slot": holder.get("slot")}
                               if holder.get("machine") else {})}, at=now)
        self._attend("resolve_blocked", task["id"], at=now)
        self._attend("resolve_unclaimed", task["id"], at=now)
        self._refresh_attention(project, now=now)
        self._record("lease-claimed", lease, agent=holder["agent"])
        return {"ok": True, "work": self._work_view(lease, moved, token, prepared)}

    def _work_view(self, lease: dict, task: dict, token: str, prepared: dict | None) -> dict:
        earlier = [
            {"attempt_no": row["attempt_no"], "state": row["state"],
             "close": row.get("close"), "question": row.get("question"),
             "answer": row.get("answer"), "last_progress": row.get("last_progress")}
            for row in self.repository.history(str(lease["task_id"]), limit=6)
            if row["lease_id"] != lease["lease_id"]
        ]
        return {
            "lease": {
                "lease_id": lease["lease_id"], "token": token,
                "attempt_no": lease["attempt_no"], "state": lease["state"],
                "expires_at": lease["expires_at"],
                "report_every_seconds": self.settings.report_every_seconds,
            },
            "task": {
                "id": task.get("id"), "ref": task.get("ref"), "project": lease["project"],
                "title": task.get("title"), "description": task.get("description"),
                "status": task.get("status"), "revision": task.get("revision"),
                "dependencies": task.get("dependencies") or [],
                "execution_mode": (task.get("execution") or {}).get("mode"),
            },
            "execution": {**lease["execution"], "subject_ref": task.get("ref")},
            "inherited": prepared,
            "instructions": HOLDER_INSTRUCTIONS,
            "control": control_view(lease),
            "earlier_attempts": earlier,
        }

    def report_progress(self, lease: str, summary: str, *, percent: int | None = None,
                        control_revision: int | None = None,
                        expected_silence_seconds: int | None = None,
                        session: dict | None = None) -> dict:
        """Record one sentence of progress, extend the lease and return what to do next."""

        now = self._now()
        self._expire_due(now=now)  # writes catch up on overdue holds; reads never do
        text = clean_text(summary, 500, required=True, label="summary")
        progress = {"summary": text, "at": now}
        if percent is not None:
            progress["percent"] = max(0, min(int(percent), 100))
        silence = 0
        if expected_silence_seconds is not None:
            silence = int(expected_silence_seconds)
            if silence < self.settings.report_every_seconds or silence > MAX_EXPECTED_SILENCE_SECONDS:
                raise ValueError(
                    f"expected_silence_seconds must be between {self.settings.report_every_seconds} "
                    f"and {MAX_EXPECTED_SILENCE_SECONDS}"
                )
            progress["expected_silence_seconds"] = silence
        saved, acked = None, False
        # A person may steer or answer at the same instant; the report is the
        # holder's heartbeat, so it re-reads and applies again rather than fail.
        for _ in range(3):
            held, ended = self._held(lease, now=now)
            if held is None:
                return ended
            held, _session_changed = self._with_hosted_session(held, session, now=now)
            updated = {**held, "last_progress": progress, "updated_at": now}
            if held["state"] == "active":
                extension = max(self.settings.ttl_seconds,
                                silence + self.settings.report_every_seconds)
                updated["expires_at"] = later(now, extension)
            answer = held.get("answer")
            if answer and not answer.get("delivered"):
                # This response carries the answer to the holder.
                updated["answer"] = {**answer, "delivered": True}
            acked = False
            if control_revision is not None:
                confirmed = min(int(control_revision), int(held.get("control_revision") or 0))
                if confirmed > int(held.get("acked_control_revision") or 0):
                    updated["acked_control_revision"] = confirmed
                    acked = True
            try:
                saved = self._save_lease(updated, expected_revision=int(held["revision"]),
                                         change="progress")
                break
            except LeaseConflict:
                continue
        if saved is None:
            raise LeaseConflict("the lease is changing; report again")
        self._event(saved, "progress", text, detail={
            key: value for key, value in progress.items()
            if key in {"percent", "expected_silence_seconds"}
        }, at=now)
        if acked:
            self._event(saved, "control_acked", "The Agent received the latest instruction",
                        detail={"control_revision": saved["acked_control_revision"]}, at=now)
        paused = self._paused(saved["project"])
        control = control_view(saved)
        if paused is not None and control["desired"] == "continue":
            control = {**control, "desired": "pause",
                       "pause_reason": paused.get("note") or "Dispatch is paused"}
        return {
            "ok": True, "state": saved["state"], "lease_id": saved["lease_id"],
            "expires_at": saved["expires_at"],
            "report_every_seconds": self.settings.report_every_seconds,
            "report_by": later(now, silence or self.settings.report_every_seconds),
            "control": control,
            "control_acknowledged": (
                int(saved.get("acked_control_revision") or 0)
                >= int(saved.get("control_revision") or 0)
            ),
            "answer": saved.get("answer"),
        }

    def check_lease(self, lease: str, *, control_revision: int | None = None,
                    session: dict | None = None) -> dict:
        """Read what the person wants now and keep a live hold alive; no timeline entry.

        A hosting computer calls this every few seconds while its Agent works, so a stop
        takes effect at once.  Renewal is written at most once per report interval.
        """

        now = self._now()
        held, ended = self._held(lease, now=now)
        if held is None:
            return ended
        held, session_changed = self._with_hosted_session(held, session, now=now)
        saved = held
        renew = (held["state"] == "active"
                and seconds_between(now, held["expires_at"])
                < self.settings.ttl_seconds - self.settings.report_every_seconds)
        acked = False
        ack_saved = False
        confirmed = int(held.get("acked_control_revision") or 0)
        if control_revision is not None:
            confirmed = min(int(control_revision), int(held.get("control_revision") or 0))
            acked = confirmed > int(held.get("acked_control_revision") or 0)
        if session_changed or renew or acked:
            try:
                saved = self._save_lease(
                    {**held,
                     **({"expires_at": later(now, self.settings.ttl_seconds)} if renew else {}),
                     **({"acked_control_revision": confirmed} if acked else {}),
                     "updated_at": now},
                    expected_revision=int(held["revision"]),
                    change="session" if session_changed else None,
                )
                ack_saved = acked
            except LeaseConflict:
                saved = self.repository.get(held["lease_id"]) or held
        if ack_saved and int(saved.get("acked_control_revision") or 0) >= confirmed:
            self._event(saved, "control_acked", "The Agent received the latest instruction",
                        detail={"control_revision": confirmed}, at=now)
        holder = saved.get("holder") or {}
        if holder.get("agent"):
            try:
                self._touch_presence(holder, now=now, frequent=True)
            except Exception:
                pass
        paused = self._paused(saved["project"])
        control = control_view(saved)
        if paused is not None and control["desired"] == "continue":
            control = {**control, "desired": "pause",
                       "pause_reason": paused.get("note") or "Dispatch is paused"}
        answer = saved.get("answer") or {}
        task = self.work.lease_task(str(saved["task_id"])) or {}
        return {
            "ok": True, "state": saved["state"], "lease_id": saved["lease_id"],
            "expires_at": saved["expires_at"], "control": control,
            "control_acknowledged": (
                int(saved.get("acked_control_revision") or 0)
                >= int(saved.get("control_revision") or 0)
            ),
            "answer_pending": bool(answer) and not answer.get("delivered"),
            "question": saved.get("question") if saved["state"] == "waiting_human" else None,
            "task_status": task.get("status"),
        }

    def ask_human(self, lease: str, question: str, *, options: list[str] | None = None,
                  kind: str = "question", tool: dict | None = None) -> dict:
        """Park the lease on a question only a person can answer.

        An answer the holder has not yet received is returned instead of asking
        again, so a retried call can never discard what a person wrote.
        """

        now = self._now()
        held, ended = self._held(lease, now=now)
        if held is None:
            return ended
        text = clean_text(question, 2000, required=True, label="question")
        answer = held.get("answer")
        if answer and not answer.get("delivered"):
            saved = self._save_lease(
                {**held, "answer": {**answer, "delivered": True}, "updated_at": now},
                expected_revision=int(held["revision"]),
            )
            return {
                "ok": True, "asked": False, "state": saved["state"],
                "lease_id": saved["lease_id"], "answer": saved["answer"],
                "reason": "an earlier answer had not been read; read it before asking again",
                "control": control_view(saved),
            }
        asked_kind = str(kind or "question").strip().lower()
        if asked_kind not in QUESTION_KINDS:
            raise ValueError("kind must be question or permission")
        choices = [clean_text(value, 200) for value in (options or ())][:8]
        choices = [value for value in choices if value]
        asked = {
            "id": "q_" + secrets.token_hex(8), "text": text, "options": choices,
            "asked_at": now, "kind": asked_kind,
        }
        if asked_kind == "permission":
            # A hosting computer relays an Agent's request to run one tool. The
            # answer is one of the fixed choices; the computer maps it back.
            asked["options"] = list(PERMISSION_CHOICES)
            detail = tool if isinstance(tool, dict) else {}
            asked["tool"] = {"kind": clean_text(detail.get("kind"), 40) or "other",
                             "title": clean_text(detail.get("title"), 300)}
        saved = self._save_lease({
            **held, "state": "waiting_human", "question": asked, "answer": None,
            "expires_at": later(now, self.settings.wait_seconds), "updated_at": now,
        }, expected_revision=int(held["revision"]), change="question")
        self._event(saved, "asked", text, detail={"question_id": asked["id"],
                                                   "options": choices}, at=now)
        self._attend("waiting", saved, at=now)
        return {
            "ok": True, "asked": True, "state": saved["state"], "lease_id": saved["lease_id"],
            "question_id": asked["id"], "expires_at": saved["expires_at"],
            "poll_after_seconds": self.settings.report_every_seconds,
            "control": control_view(saved),
        }

    def submit_task(self, lease: str, summary: str = "", outcome: str = "succeeded") -> dict:
        """Close one evidenced attempt as succeeded, partial or blocked."""

        now = self._now()
        self._expire_due(now=now)
        held, ended = self._held(lease, now=now)
        if held is None:
            return ended
        if held["state"] != "active":
            return {"ok": False, "ended": False, "state": held["state"],
                    "reason": "the lease is waiting for a person", "control": control_view(held)}
        if control_view(held)["desired"] == "pause":
            return {"ok": False, "ended": False, "state": held["state"],
                    "reason": "the lease is paused", "control": control_view(held)}
        project, task_id = held["project"], str(held["task_id"])
        selected = str(outcome or "").strip().lower()
        decision = self.work.completion_decision(task_id, outcome=selected)
        if not decision.get("allowed"):
            missing = list(decision.get("missing") or ())
            self._event(held, "rejected", "Submission lacks completion evidence",
                        detail={"missing": missing}, at=now)
            return {"ok": False, "ended": False, "state": held["state"],
                    "reason": "completion evidence is incomplete", "missing": missing,
                    "completion": decision, "control": control_view(held)}
        task = self.work.get_task(task_id)
        if selected != "succeeded":
            blocked = selected == "blocked"
            closed = self._finish(
                held, "released", reason=f"submitted_{selected}",
                detail=clean_text(summary, 500), blocked=blocked, now=now,
            )
            self._event(
                closed, "submitted", clean_text(summary, 500) or f"Task {selected}",
                detail={"outcome": selected, "completion": decision}, at=now,
            )
            self._attend("resolve_waiting", closed, at=now)
            if blocked:
                self._attend("blocked", closed, reason="submitted", at=now)
            self._refresh_attention(project, now=now)
            self._record("lease-submitted", closed, outcome=selected)
            current = self.work.get_task(task_id)
            return {
                "ok": True, "ended": True, "state": selected, "outcome": selected,
                "task_status": (current or {}).get("status"), "completion": decision,
            }
        try:
            done = self.work.complete_leased_task(
                task_id, expected_revision=str(task.get("revision")),
            )
        except (ValueError, PermissionError) as error:
            self._event(held, "rejected", str(error), at=now)
            return {"ok": False, "ended": False, "state": held["state"],
                    "reason": str(error), "control": control_view(held)}
        # The Task is finished. A person's instruction that lands at this instant
        # must not turn that into an error, so the close re-reads and tries again.
        closed = held
        for _ in range(3):
            current = self.repository.get(held["lease_id"]) or closed
            if current["state"] in CLOSED_STATES:
                closed = current
                break
            try:
                closed = self._close(current, "succeeded", reason="submitted",
                                     detail=clean_text(summary, 500), now=now)
                break
            except LeaseConflict:
                closed = current
        self._event(closed, "submitted", clean_text(summary, 500) or "Task completed", at=now)
        self._attend("resolve_waiting", closed, at=now)
        self._attend("resolve_blocked", task_id, at=now)
        self._attend("completed", closed, at=now)
        self._refresh_attention(project, now=now)
        self._record("lease-submitted", closed)
        unblocked = [
            row.get("ref") for row in self._claimable(project)
            if task_id in {str(value) for value in row.get("dependencies") or ()}
        ]
        return {"ok": True, "ended": True, "state": "succeeded", "outcome": "succeeded",
                "task": done["task"], "completion": done.get("completion"),
                "unblocked": unblocked}

    def release_task(self, lease: str, reason: str, *, blocked: bool = False) -> dict:
        """Give the Task back; ``blocked`` keeps it off the queue until a person acts."""

        keep_blocked = _flag(blocked, "blocked")
        now = self._now()
        held, ended = self._held(lease, now=now)
        if held is None:
            return ended
        text = clean_text(reason, 500, required=True, label="reason")
        closed = self._finish(held, "released", reason="released", detail=text,
                              blocked=keep_blocked, now=now)
        self._event(closed, "released", text, detail={"blocked": keep_blocked}, at=now)
        self._attend("resolve_waiting", closed, at=now)
        if keep_blocked:
            self._attend("blocked", closed, reason="released", at=now)
        self._refresh_attention(closed["project"], now=now)
        self._record("lease-released", closed, blocked=keep_blocked)
        task = self.work.lease_task(str(closed["task_id"]))
        return {"ok": True, "ended": True, "state": closed["state"],
                "task_status": (task or {}).get("status")}

    # ------------------------------------------------------ person-facing
    def _task_scope(self, task_id: str, project: str | None, *,
                    write: bool) -> tuple[str | None, dict]:
        """One Task and its scope, which the caller must be able to read or write."""

        stored = self.work.authorize_lease_task(task_id, project=project, write=write)
        return stored.get("project"), self.work.get_task(str(stored["id"]))

    def task_lease(self, task_id: str, *, project: str | None = None,
                   limit: int = 100) -> dict:
        """The Task's current hold, earlier attempts and progress timeline.

        Read-only: overdue holds are expired on the write paths (claim, report,
        submit) and by the dispatch sweeper, never by a read.
        """

        slug, task = self._task_scope(task_id, project, write=False)
        identifier = str(task["id"])
        history = self.repository.history(identifier, limit=20)
        current = next((row for row in history if row["state"] in OPEN_STATES), None)
        return {
            "project": slug, "task_id": identifier, "task_status": task.get("status"),
            "lease": self._public(current) if current else None,
            "attempts": [self._public(row) for row in history],
            "timeline": self.repository.events(identifier, limit=limit),
            "observed_at": self._now(),
        }

    def control_task(self, task_id: str, action: str, *, project: str | None = None,
                     note: str = "",
                     expected_control_revision: int | None = None,
                     scope: str = "task", expected_revision: str | None = None) -> dict:
        """Stop, pause, resume or redirect the Agent holding one Task.

        A direction given with ``steer`` stays in force until the next steer; a
        pause carries its own reason and neither replaces the other.
        """

        selected = str(action or "").strip().lower()
        if selected not in CONTROL_ACTIONS:
            raise ValueError("action must be stop, pause, resume or steer")
        if scope not in {"task", "affair"}:
            raise ValueError("control scope must be task or affair")
        if scope == "affair":
            _, root = self._task_scope(task_id, project, write=True)
            changed = self.work.set_affair_control(
                str(root["id"]), selected, expected_revision=expected_revision,
            )
            members = [task for task in self.work.store.list_tasks()
                       if str(task.get("affair_root_id")) == str(root["id"])]
            controls = []
            for member in members:
                lease = self.repository.open_for_task(str(member["id"]))
                if lease is None:
                    continue
                try:
                    result = self.control_task(str(member["id"]), selected, note=note)
                except (KeyError, ValueError, LeaseConflict) as error:
                    controls.append({"task_id": str(member["id"]), "recorded": False, "error": str(error)})
                    continue
                public = result["lease"]
                controls.append({
                    "task_id": str(member["id"]), "lease_id": public["lease_id"],
                    "recorded": True,
                    "state": public["state"],
                    "control_revision": public.get("control", {}).get("revision"),
                    "external_execution_confirmed": False,
                })
            return {"ok": all(row["recorded"] for row in controls), "committed": True,
                    "scope": "affair", "task": changed["task"], "controls": controls,
                    "message": "Intents recorded; external execution changes only when its Agent observes them."}
        slug, task = self._task_scope(task_id, project, write=True)
        lease = self.repository.open_for_task(str(task["id"]))
        if lease is None:
            raise KeyError("this Task has no live lease")
        if (expected_control_revision is not None
                and int(expected_control_revision) != int(lease.get("control_revision") or 0)):
            raise LeaseConflict("the lease control changed; read it again")
        now = self._now()
        text = clean_text(note, 1000, required=selected == "steer", label="note")
        if selected == "stop":
            closed = self._finish(lease, "revoked", reason="revoked", detail=text,
                                  blocked=True, now=now)
            self._event(closed, "revoked", text or "Stopped by a person",
                        detail={"via": self._via()}, at=now)
            self._attend("resolve_waiting", closed, at=now)
            self._attend("blocked", closed, reason="revoked", at=now)
            self._refresh_attention(slug, now=now)
            self._record("lease-revoked", closed)
            return {"ok": True, "lease": self._public(closed)}
        previous = lease.get("control") or {}
        control = {
            "desired": str(previous.get("desired") or "continue"),
            "note": str(previous.get("note") or ""),
            "pause_reason": str(previous.get("pause_reason") or ""),
        }
        if selected == "steer":
            control["note"] = text
        elif selected == "pause":
            control.update(desired="pause", pause_reason=text)
        else:
            control.update(desired="continue", pause_reason="")
        saved = self._save_lease({
            **lease, "control": control,
            "control_revision": int(lease.get("control_revision") or 0) + 1,
            "updated_at": now,
        }, expected_revision=int(lease["revision"]), change="control")
        self._event(saved, "control", text or selected,
                    detail={"action": selected, "control_revision": saved["control_revision"],
                            "via": self._via()},
                    at=now)
        self._record("lease-control", saved, control=selected)
        return {"ok": True, "lease": self._public(saved)}

    def control_session(self, session_ref: str, action: str, *, note: str = "",
                        expected_control_revision: int | None = None) -> dict:
        """Control exactly the current hosted Session, never a replacement instance."""

        expected = hosted_session_report({
            "session_ref": session_ref, "state": "starting", "activity": "",
            "round": 0, "restart_count": 0,
        })
        assert expected is not None
        matches = [row for row in self.repository.open_all(None)
                   if isinstance(row.get("session"), dict)
                   and row["session"].get("session_ref") == expected["session_ref"]]
        if not matches:
            raise KeyError("this hosted Session is no longer current")
        lease = matches[0]
        self._require_scope_write(lease.get("project"))
        return self.control_task(
            str(lease["task_id"]), action, project=lease.get("project"), note=note,
            expected_control_revision=expected_control_revision,
        )

    def answer_question(self, task_id: str, answer: str, *, project: str | None = None,
                        question_id: str | None = None) -> dict:
        """Answer the holder's open question and let the lease run again."""

        _slug, task = self._task_scope(task_id, project, write=True)
        lease = self.repository.open_for_task(str(task["id"]))
        if lease is None or lease["state"] != "waiting_human" or not lease.get("question"):
            raise KeyError("this Task has no open question")
        asked = lease["question"]
        if question_id is not None and str(question_id) != asked["id"]:
            raise LeaseConflict("that question is no longer the open one")
        now = self._now()
        text = clean_text(answer, 4000, required=True, label="answer")
        if asked.get("kind") == "permission" and text not in PERMISSION_CHOICES:
            raise ValueError("answer a permission question with allow_once, allow_always or reject")
        saved = self._save_lease({
            **lease, "state": "active",
            "answer": {"question_id": asked["id"], "text": text,
                       "answered_by": str(self.actor().principal_id), "answered_at": now,
                       "answered_via": self._via(), "delivered": False},
            "expires_at": later(now, self.settings.ttl_seconds), "updated_at": now,
        }, expected_revision=int(lease["revision"]), change="answer")
        self._event(saved, "answered", text,
                    detail={"question_id": asked["id"], "via": self._via()}, at=now)
        self._attend("resolve_waiting", saved, at=now)
        self._record("lease-answered", saved)
        return {"ok": True, "lease": self._public(saved)}

    # ----------------------------------------------------------- dispatch
    def _connected_only(self, presences: list[dict], *, now: str) -> list[dict]:
        """Agents the person authorized over MCP that have not declared themselves.

        A connection is on the roster from the moment the person allowed it.
        What it has not told OC yet (its kind, its Projects) is shown as
        unknown, never guessed.  The view is derived on every read; nothing is
        stored here, so revoking the authorization removes the row.
        """

        rows = self._connections()
        declared = {str(row.get("client_id") or "") for row in presences}
        views = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            client = clean_text(row.get("client_id"), 200)
            if not client or client in declared:
                continue
            seen = row.get("last_seen_at") or None
            views.append({
                "agent_key": "connection-" + hashlib.sha256(client.encode("utf-8")).hexdigest()[:24],
                "agent": (clean_text(row.get("agent_kind"), 64)
                          or agent_kind_from_client_name(row.get("client_name"))),
                "client_id": client,
                "label": clean_text(row.get("label"), 120) or "MCP Agent",
                "projects": [],
                **reachability({"wake_level": "human", "last_seen_at": seen}, now=now),
                # The person picking the kind on the consent page is enough.
                "registered": bool(row.get("agent_kind")),
                "connected_at": row.get("connected_at") or None,
            })
        return sorted(views, key=lambda item: (item["connected_at"] or "", item["agent_key"]))

    def _connections(self) -> list[dict]:
        if self.connections is None:
            return []
        try:
            return [row for row in (self.connections() or ()) if isinstance(row, dict)]
        except Exception:
            # The roster of declared Agents must not fail with Account.
            return []

    def _renamed(self) -> dict[str, str]:
        """client id -> its public Account-owned name, never its OAuth id."""
        return {
            str(row.get("client_id") or ""): clean_text(
                row.get("display_name") or row.get("label"), 120,
            )
            for row in self._connections()
            if row.get("client_id") and (row.get("display_name") or row.get("label"))
        }

    # ------------------------------------------------- hosting wake (ADR 0173)
    def hosting_identity(self, machine: object) -> tuple[str, str, str, frozenset[str] | None]:
        """The calling hosting computer: person, credential, machine and served Projects.

        Only a hosting credential that registered *machine* may hold a wake
        connection; served Projects are ``None`` when any of its Agents serves all.
        """

        facts = dict(self.credential() or {}) if self.credential is not None else {}
        where = machine_value(machine)
        if facts.get("kind") != "hand" or not where:
            raise PermissionError("only a hosting computer may wait for work")
        principal = str(self.actor().principal_id)
        client = str(facts.get("client_id") or "")
        rows = self._machine_rows(principal, client, where)
        if not rows:
            raise PermissionError("this computer is not registered for hosting")
        served: set[str] | None = set()
        for row in rows:
            projects = row.get("projects") or ()
            if not projects:
                served = None
                break
            served.update(str(slug) for slug in projects)
        return principal, client, where, None if served is None else frozenset(served)

    def wake_connection_changed(self, machine: str, *, principal: str | None = None,
                                client_id: str | None = None) -> None:
        """A wake connection opened or closed: its online state follows (one write, one event)."""

        if principal is None or client_id is None:
            facts = dict(self.credential() or {}) if self.credential is not None else {}
            principal = str(self.actor().principal_id)
            client_id = str(facts.get("client_id") or "")
        now = self._now()
        for row in self._machine_rows(principal, client_id, machine):
            self.repository.save_presence({**row, "wake_stream": True, "last_seen_at": now})
        self._agents_changed(principal)

    def _machine_rows(self, principal: str, client_id: str, machine: str) -> list[dict]:
        return [row for row in self.repository.presences(principal, limit=200)
                if str(row.get("client_id") or "") == client_id and row.get("machine") == machine]

    def forget_client(self, owner: str, client_id: str) -> dict:
        """An Agent was disconnected: its presence rows go (02-21); leases expire as usual."""
        principal = str(owner or "")
        client = str(client_id or "")
        rows = [row for row in self.repository.presences(principal, limit=200)
                if client and str(row.get("client_id") or "") == client]
        for row in rows:
            self.repository.delete_presence(row["agent_key"])
        self._agents_changed(principal)
        return {"ok": True, "removed": len(rows)}

    def _agent_view(self, presence: dict, *, now: str) -> dict:
        view = {
            "registered": True,
            "agent_key": presence["agent_key"], "agent": presence["agent"],
            "client_id": presence.get("client_id") or "",
            "last_seen_at": presence.get("last_seen_at"),
            "label": presence.get("label"),
            "projects": list(presence.get("projects") or ()),
            **reachability(presence, now=now,
                           online=bool(presence.get("machine")) and self._online(presence, now)),
        }
        if presence.get("machine"):
            view["machine"] = presence["machine"]
            view["machine_label"] = presence.get("machine_label") or presence["machine"]
        return view

    def _machines(self, presences: list[dict], held: list[dict], *, now: str) -> list[dict]:
        """Hosting computers, derived from their Agents' presence; not an authority."""

        machines: dict[str, dict] = {}
        for row in presences:
            where = row.get("machine")
            if not where or row.get("wake_level") != "hosted":
                continue
            entry = machines.setdefault(where, {
                "machine": where, "label": row.get("machine_label") or where,
                "online": False, "last_seen_at": None, "version": "",
                "agents": [], "projects": [], "capacity": 0, "held": [],
            })
            seen = row.get("last_seen_at")
            if seen and (entry["last_seen_at"] is None or seen > entry["last_seen_at"]):
                entry["last_seen_at"] = seen
                entry["label"] = row.get("machine_label") or entry["label"]
                entry["version"] = row.get("version") or entry["version"]
            entry["online"] = entry["online"] or self._online(row, now)
            entry["agents"].append(row["agent"])
            entry["projects"] = sorted(set(entry["projects"]) | set(row.get("projects") or ()))
            entry["capacity"] = max(entry["capacity"], int(row.get("capacity") or 1))
        for lease in held:
            where = (lease.get("holder") or {}).get("machine")
            if where in machines:
                machines[where]["held"].append({
                    "lease_id": lease["lease_id"], "project": lease["project"],
                    "task_id": lease["task_id"], "state": lease["state"],
                    "agent": lease["holder"].get("agent"), "slot": lease["holder"].get("slot"),
                    "last_progress": lease.get("last_progress"),
                })
        for entry in machines.values():
            entry["agents"] = sorted(set(entry["agents"]))
        return sorted(machines.values(), key=lambda item: (not item["online"], item["label"]))

    def _hosted_session_view(self, lease: dict, machines: dict[str, dict]) -> dict | None:
        """One engine-neutral runtime instance attached to its authoritative Lease."""

        runtime = lease.get("session")
        holder = lease.get("holder") or {}
        if not isinstance(runtime, dict) or not holder.get("machine"):
            return None
        machine = machines.get(str(holder["machine"])) or {}
        raw = str(runtime.get("state") or "starting")
        desired = control_view(lease)["desired"]
        if not machine.get("online"):
            state = "disconnected"
        elif lease.get("state") == "waiting_human" or raw == "waiting_input":
            state = "waiting_input"
        elif desired == "pause":
            state = "paused"
        elif raw in {"failed", "gone"}:
            state = "failed"
        elif raw in {"running", "idle", "starting"}:
            state = raw
        else:
            state = "starting"
        task = self.work.lease_task(str(lease["task_id"])) or {}
        progress = lease.get("last_progress")
        return {
            "session_ref": runtime["session_ref"], "state": state,
            "task_id": str(lease["task_id"]), "task_title": str(task.get("title") or f"Task #{lease['task_id']}"),
            "project": lease.get("project"), "lease_id": lease["lease_id"],
            "machine": holder["machine"], "machine_label": holder.get("machine_label") or holder["machine"],
            "agent": holder.get("agent") or "", "agent_label": holder.get("label") or holder.get("agent") or "Agent",
            "slot": holder.get("slot"), "activity": runtime.get("activity") or (progress or {}).get("summary") or "",
            "round": int(runtime.get("round") or 0), "restart_count": int(runtime.get("restart_count") or 0),
            "control": control_view(lease), "progress": progress, "question": lease.get("question"),
            "started_at": runtime.get("started_at") or lease["created_at"],
            "updated_at": runtime.get("updated_at") or lease["updated_at"],
        }

    def _executors(self, presences: list[dict], held: list[dict], *, now: str) -> list[dict]:
        """Selectable Agent execution capabilities, derived from hosting presence."""

        rows = []
        for presence in presences:
            machine = presence.get("machine")
            if not machine or presence.get("wake_level") != "hosted":
                continue
            agent = str(presence.get("agent") or "")
            # Hosting concurrency is shared by every Agent kind on a machine;
            # show the machine-wide load for each selectable executor.
            active = sum(1 for lease in held if (lease.get("holder") or {}).get("machine") == machine)
            machine_label = str(presence.get("machine_label") or machine)
            agent_label = agent or "Agent"
            rows.append({
                "executor_ref": f"agent-executor://{presence['agent_key']}", "kind": "hosted",
                "label": f"{machine_label} · {agent_label}", "machine": machine,
                "machine_label": machine_label, "agent": agent, "agent_label": agent_label,
                "projects": list(presence.get("projects") or ()),
                "available": self._online(presence, now),
                "capacity": max(1, int(presence.get("capacity") or 1)), "active": active,
            })
        return sorted(rows, key=lambda row: (not row["available"], row["label"], row["executor_ref"]))

    def _roster(self, presences: list[dict], *, now: str) -> list[dict]:
        renamed = self._renamed()
        declared = []
        for row in presences:
            view = self._agent_view(row, now=now)
            if renamed.get(view["client_id"]):
                view["label"] = renamed[view["client_id"]]
            declared.append(view)
        return declared + self._connected_only(presences, now=now)

    def dispatch_status(self, project: str | None = None) -> dict:
        """What is paused, what is held, what waits, and which Agents can be reached.

        Read-only: expiry and the unclaimed reminders run on the write paths
        and in the dispatch sweeper (``sweep_unattended``), never here.
        """

        now = self._now()
        actor = self.actor()
        slugs = self._candidate_scopes(project)
        presences = self.repository.presences(str(actor.principal_id))
        stored = self.repository.open_all(slugs)
        held = [self._public(row) for row in stored]
        # A lease retains the credential identity that claimed it; its current
        # human-readable name is an Account projection. This also repairs old
        # leases whose credential claim carried only the opaque OAuth id.
        names = self._renamed()
        for lease, source in zip(held, stored, strict=True):
            holder = lease.get("holder") or {}
            label = names.get(str((source.get("holder") or {}).get("client_id") or ""))
            if label:
                holder["label"] = label
        projects = []
        for slug in slugs:
            waiting = self._claimable(slug)
            projects.append({
                # ``None`` is the scope of Tasks without a Project; only the
                # global pause governs it.
                "project": slug,
                "paused": (slug is not None
                           and bool(self.repository.control(_project_scope(slug))["paused"])),
                "accepting": self._accepting(slug),
                "waiting": len(waiting),
                "oldest_waiting_task": waiting[0].get("ref") if waiting else None,
            })
        machines = self._machines(presences, held, now=now)
        machine_index = {row["machine"]: row for row in machines}
        sessions = [view for row in stored if (view := self._hosted_session_view(row, machine_index)) is not None]
        sessions.sort(key=lambda row: (row["machine_label"], row["agent_label"], row["slot"] or 0, row["session_ref"]))
        return {
            "paused": bool(self.repository.control(TENANT_SCOPE)["paused"]),
            "control": self.repository.control(TENANT_SCOPE),
            "projects": projects,
            "held": held,
            "agents": self._roster(presences, now=now),
            "machines": machines,
            "sessions": sessions,
            "executors": self._executors(presences, stored, now=now),
            "settings": {
                "lease_seconds": self.settings.ttl_seconds,
                "report_every_seconds": self.settings.report_every_seconds,
                "unclaimed_after_seconds": self.settings.unclaimed_seconds,
            },
            "observed_at": now,
        }

    def set_dispatch_pause(self, paused: bool, *, project: str | None = None,
                           note: str = "") -> dict:
        """Pause or resume handing out Tasks, everywhere or for one project.

        Tasks without a Project follow only the pause everywhere.
        """

        pause = _flag(paused, "paused")
        actor = self.actor()
        now = self._now()
        slug = None
        if project:
            slug = self._require_project(project)
            scope = _project_scope(slug)
        else:
            if not actor.founder:
                raise PermissionError("only an owner may pause dispatch everywhere")
            scope = TENANT_SCOPE
        saved = self.repository.set_control(
            scope, paused=pause, note=clean_text(note, 300),
            actor=str(actor.principal_id), at=now,
        )
        if slug:
            emit_change(self.changes, "work", f"project://{slug}", scope={
                "origin": "dispatch", "project": slug, "paused": pause,
            })
        else:
            emit_change(self.changes, "work", "work://dispatch", scope={
                "read_path": "/v1/work/dispatch", "aggregate": True,
                "origin": "dispatch", "project": "", "paused": pause,
            })
        for selected in ((slug,) if slug else self._candidate_scopes(None)):
            self._refresh_attention(selected, now=now)
        if self.audit is not None:
            try:
                self.audit({"action": "dispatch-pause", "scope": scope, "paused": pause,
                            "actor": str(actor.principal_id), "occurred_at": now})
            except Exception:
                pass
        return {"ok": True, "control": saved}

    def forget_machine(self, machine: str) -> dict:
        """Remove a hosting computer from this person's view.

        Its presence rows go away; the credentials it used are named in the
        answer so the caller can revoke them (Account owns credentials).  A
        lease the machine still holds is left to expire like any other.
        """

        where = machine_value(machine)
        if not where:
            raise ValueError("machine is required")
        principal = str(self.actor().principal_id)
        rows = [row for row in self.repository.presences(principal, limit=500)
                if row.get("machine") == where]
        if not rows:
            raise KeyError(where)
        labels = sorted({str(row.get("client_id") or "").removeprefix("oc-hand-")
                         for row in rows if str(row.get("client_id") or "").startswith("oc-hand-")})
        for row in rows:
            self.repository.delete_presence(row["agent_key"])
        self._agents_changed(principal)
        if self.audit is not None:
            try:
                self.audit({"action": "hosting-machine-removed", "machine": where,
                            "actor": principal, "occurred_at": self._now()})
            except Exception:
                pass
        return {"ok": True, "machine": where, "removed": len(rows), "credential_labels": labels}


def _seen_recently(presence: dict, now: str) -> bool:
    seen = presence.get("last_seen_at")
    return bool(seen) and seconds_between(seen, now) <= HOSTED_ONLINE_SECONDS


#: Presence fields that are liveness, not facts a person sees.
_LIVENESS = frozenset({"last_seen_at", "updated_at"})


def _facts(presence: dict) -> dict:
    return {key: value for key, value in presence.items() if key not in _LIVENESS}


def _lease_scope(lease: dict, change: str) -> dict:
    """What subscribers filter a lease change on, without reading it back."""

    holder = lease.get("holder") or {}
    return {"origin": "lease", "change": change, "project": lease.get("project") or "",
            "client_id": str(holder.get("client_id") or ""),
            "machine": str(holder.get("machine") or "")}



__all__ = ["LeaseAttention", "LeaseStore", "HOSTED_ONLINE_SECONDS", "TENANT_SCOPE",
           "WorkLeaseApplication"]
