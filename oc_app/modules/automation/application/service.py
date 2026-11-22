"""Automation use cases shared by the person's HTTP routes and the router's MCP Role.

The module owns three records: which connection is the router (the *seat*),
what it should do (the *definition*) and what it did (*decisions*). Everything
else is read from the owners: Message for what arrived, Work for what runs.
OC wakes nothing here and runs no loop; the router calls in.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from oc_app.kernel.references import StableReferenceError, task_id_from_ref, task_ref
from oc_app.platform.change_emission import emit_change

from ..api import AutomationActor, AutomationConflict
from ..domain import (
    DAILY_WORK_LIMIT, UNCLASSIFIED, canonical_decision, canonical_definition, canonical_seat,
    default_definition, later, parse_time, principal_ref, seat_health, text, type_by_id,
    type_for, waiting_on,
)
from .ports import AutomationRepository, LeaseReader, MessageReader, WorkWriter

_CLOSED_TASK = frozenset({"done", "archived"})
#: Modules a Message type may belong to; anything else lands on Automation.
_MODULES = ("project", "work", "team", "agent", "system", "automation")


def _message_id(ref: str) -> str:
    return str(ref).removeprefix("message://")


@dataclass(slots=True)
class AutomationApplication:
    repository: AutomationRepository
    messages: MessageReader
    work: WorkWriter
    leases: LeaseReader
    actor: Callable[[], AutomationActor]
    clock: Callable[[], str]
    #: Message type -> owning module (``project``, ``work``, ``team``, ``system``).
    module_of: Callable[[str], str] = lambda _message_type: "automation"
    #: Message type -> True when its content came from outside OC.
    external: Callable[[str], bool] = lambda _message_type: False
    #: Typed-ref scheme -> reader returning ``{"summary", "related"}``.
    readers: Mapping[str, Callable[[str, int], dict]] = field(default_factory=dict)
    #: The person's Agent connections: ``{client_id, label, agent, last_seen_at}``.
    connections: Callable[[], list[dict]] = lambda: []
    changes: object | None = None

    # ------------------------------------------------------------------ helpers
    def _now(self) -> str:
        return self.clock()

    def _principal(self) -> str:
        return principal_ref(self.actor().principal_id)

    def _changed(self, outcome: dict | None = None) -> None:
        emit_change(self.changes, "automation", self._principal(), outcome=outcome)

    def _definition(self, principal: str, version: int | None = None) -> dict:
        saved = self.repository.definition(principal, version)
        if saved is not None:
            return saved
        if version not in (None, 0):
            raise KeyError(f"definition version {version}")
        return default_definition(principal)

    def _router(self) -> tuple[AutomationActor, dict]:
        """The caller must be the connection that holds the seat."""

        actor = self.actor()
        seat = self.repository.seat(principal_ref(actor.principal_id))
        if (seat is None or actor.kind != "agent" or not actor.client_id
                or seat["client_id"] != actor.client_id):
            raise PermissionError(
                "this connection is not the router; a person sets it in OC under 自动化 › 中控"
            )
        return actor, seat

    def _actor_record(self, actor: AutomationActor, seat: dict | None) -> dict:
        if actor.kind != "agent":
            return {"kind": "person", "client_id": "", "label": ""}
        is_router = bool(seat and seat["client_id"] == actor.client_id)
        return {"kind": "router" if is_router else "agent",
                "client_id": actor.client_id, "label": actor.label or actor.client_id}

    def _task_open(self, ref: str | None) -> bool:
        if not ref:
            return False
        try:
            task = self.work.get_task(task_id_from_ref(ref))
        except (KeyError, PermissionError, StableReferenceError, ValueError):
            return False
        return str(task.get("status")) not in _CLOSED_TASK

    def _open_messages(self, state: str = "open", *, maximum: int = 600) -> list[dict]:
        rows: list[dict] = []
        cursor = ""
        while len(rows) < maximum:
            page = self.messages.list_messages(state, "", "", cursor, 200, True)
            rows.extend(page["messages"])
            cursor = page.get("next_cursor") or ""
            if not cursor:
                break
        return rows[:maximum]

    def _enrich(self, views: list[dict], *, with_history: bool = False) -> list[dict]:
        principal = self._principal()
        now = self._now()
        definition = self._definition(principal)
        seat_state = seat_health(self.repository.seat(principal), now=now)
        decisions = self.repository.decisions_for_messages(
            principal, [view["message"]["ref"] for view in views],
        )
        task_state: dict[str, bool] = {}
        result = []
        for view in views:
            message = view["message"]
            history = decisions.get(message["ref"], [])
            latest = history[-1] if history else None
            chosen = type_by_id(definition, latest["type"]) if latest else None
            kind = chosen or type_for(definition, message["message_type"])
            ref = latest.get("task_ref") if latest else None
            if ref and ref not in task_state:
                task_state[ref] = self._task_open(ref)
            waits = waiting_on(
                message=message, effective_disposition=view["effective_disposition"],
                handling=kind["handling"], decision=latest,
                task_open=bool(ref and task_state.get(ref)), seat_state=seat_state, now=now,
            )
            item = {
                **view,
                "type": {"id": kind["id"], "name": kind["name"], "handling": kind["handling"]},
                "module": self._module(message["message_type"]),
                "waiting_on": waits,
                "unseen": (message.get("state") == "open" and message.get("kind") == "update"
                           and view["effective_disposition"] == "unread" and waits == "done"),
                "decision": latest,
            }
            if with_history:
                item["decisions"] = history
            result.append(item)
        return result

    def _module(self, message_type: str) -> str:
        selected = str(self.module_of(message_type) or "automation")
        return selected if selected in _MODULES else "automation"

    def _counts(self, items: list[dict]) -> dict:
        modules = {name: {"waiting": 0, "unseen": 0} for name in _MODULES}
        totals = {"you": 0, "router": 0, "work": 0, "unseen": 0}
        for item in items:
            waits = item["waiting_on"]
            if waits in totals:
                totals[waits] += 1
            if waits == "you":
                modules[item["module"]]["waiting"] += 1
            if item["unseen"]:
                modules[item["module"]]["unseen"] += 1
                totals["unseen"] += 1
        return {"totals": totals, "modules": modules}

    # ------------------------------------------------------------- person: read
    def attention(self) -> dict:
        """What waits for this person, and where the unseen changes are."""

        items = self._enrich(self._open_messages())
        counts = self._counts(items)
        return {
            "ok": True, "schema": "oc.attention/1",
            "items": [item for item in items if item["waiting_on"] == "you"][:100],
            "waiting": counts["totals"]["you"], "modules": counts["modules"],
            "observed_at": self._now(),
        }

    def overview(self) -> dict:
        principal = self._principal()
        now = self._now()
        seat = self.repository.seat(principal)
        counts = self._counts(self._enrich(self._open_messages()))
        return {
            "ok": True, "schema": "oc.automation-overview/1",
            "seat": seat, "health": seat_health(seat, now=now),
            "definition": self._definition(principal),
            "counts": counts["totals"], "modules": counts["modules"],
            "candidates": self._candidates(seat),
            "sentence": "请用 OC 的 automation/router 开始替我值守。",
            "observed_at": now,
        }

    def _candidates(self, seat: dict | None) -> list[dict]:
        """Connections this person could name as the router."""

        rows: list[dict] = []
        try:
            rows.extend(self.connections() or [])
        except (PermissionError, KeyError, ValueError):
            pass
        try:
            rows.extend(self.leases.dispatch_status().get("agents") or [])
        except (PermissionError, KeyError, ValueError):
            pass
        seen: dict[str, dict] = {}
        for row in rows:
            client = str(row.get("client_id") or "")
            if not client:
                continue
            entry = seen.setdefault(client, {
                "client_id": client, "label": "", "agent": "", "last_seen_at": None,
                "is_router": bool(seat and seat["client_id"] == client),
            })
            entry["label"] = entry["label"] or str(row.get("label") or "")
            entry["agent"] = entry["agent"] or str(row.get("agent") or "")
            stamp = row.get("last_seen_at")
            if stamp and (entry["last_seen_at"] is None or str(stamp) > str(entry["last_seen_at"])):
                entry["last_seen_at"] = stamp
        for entry in seen.values():
            entry["label"] = entry["label"] or entry["agent"] or entry["client_id"]
        return sorted(seen.values(), key=lambda item: (not item["is_router"], item["label"]))

    def list_messages(self, filter: str = "you", type: str = "", limit: int = 200) -> dict:
        selected = str(filter or "you").strip().lower()
        if selected not in {"you", "router", "work", "done", "open", "all"}:
            raise ValueError("filter must be you, router, work, done, open or all")
        state = "all" if selected in {"done", "all"} else "open"
        items = self._enrich(self._open_messages(state))
        if selected in {"you", "router", "work", "done"}:
            items = [item for item in items if item["waiting_on"] == selected]
        wanted = str(type or "").strip().lower()
        if wanted:
            items = [item for item in items if item["type"]["id"] == wanted]
        bounded = max(1, min(int(limit), 600))
        return {"ok": True, "schema": "oc.automation-messages/1",
                "messages": items[:bounded], "count": min(len(items), bounded),
                "truncated": len(items) > bounded, "observed_at": self._now()}

    def get_message(self, message_ref: str) -> dict:
        view = self.messages.get_message(message_ref)
        item = self._enrich([{key: view[key] for key in (
            "schema", "message", "disposition", "effective_disposition", "observed_at",
        )}], with_history=True)[0]
        return {"ok": True, **item}

    def mark_seen(self, subject_ref: str) -> dict:
        """Clear the unseen-change dot of one project, task or other subject."""

        subject = text(subject_ref, "subject_ref", 1000, required=True)
        marked = 0
        for view in self._open_messages():
            message = view["message"]
            if (message.get("kind") != "update" or view["effective_disposition"] != "unread"
                    or subject not in message.get("subject_refs", [])):
                continue
            revision = int((view.get("disposition") or {}).get("revision") or 0)
            key = f"seen:{message['message_id']}:{revision}"
            if message.get("completion_policy") == "acknowledge":
                # A change notice has done its job once the person has looked.
                self.messages.acknowledge(message["ref"], revision, key)
            else:
                self.messages.mark_read(message["ref"], revision, key)
            marked += 1
        return {"ok": True, "changed": marked > 0, "marked": marked}

    def task_origin(self, task_ref: str) -> dict:
        ref = text(task_ref, "task_ref", 200, required=True)
        return {"ok": True, "task_ref": ref,
                "decisions": self.repository.decisions_for_task(self._principal(), ref)}

    # ------------------------------------------------------------- person: seat
    def _person(self) -> AutomationActor:
        actor = self.actor()
        if actor.kind != "person":
            raise PermissionError("only a signed-in person can change the router or its definition")
        return actor

    def set_seat(self, client_id: str, label: str = "", agent: str = "") -> dict:
        self._person()
        principal = self._principal()
        previous = self.repository.seat(principal)
        seat = canonical_seat(
            {"client_id": client_id, "label": label, "agent": agent, "state": "on"},
            principal=principal, now=self._now(), previous=previous,
        )
        saved = self.repository.save_seat(seat)
        result = {"ok": True, "changed": True, "seat": saved}
        self._changed(result)
        return result

    def set_seat_state(self, state: str) -> dict:
        self._person()
        principal = self._principal()
        seat = self.repository.seat(principal)
        if seat is None:
            raise KeyError("no router is set")
        updated = canonical_seat({**seat, "state": state}, principal=principal,
                                 now=self._now(), previous=seat)
        saved = self.repository.save_seat(updated, expected_revision=int(seat["revision"]))
        result = {"ok": True, "changed": saved["state"] != seat["state"], "seat": saved}
        self._changed(result)
        return result

    def remove_seat(self) -> dict:
        self._person()
        removed = self.repository.delete_seat(self._principal())
        result = {"ok": True, "changed": removed, "seat": None}
        self._changed(result)
        return result

    # ------------------------------------------------------- person: definition
    def get_definition(self, version: int | None = None) -> dict:
        selected = None if version in (None, "") else int(version)
        return {"ok": True, "definition": self._definition(self._principal(), selected)}

    def list_definitions(self, limit: int = 50) -> dict:
        rows = self.repository.definitions(self._principal(), limit=limit)
        return {"ok": True, "definitions": [
            {key: row[key] for key in ("version", "previous", "saved_at", "saved_by",
                                      "autonomy", "digest")}
            for row in rows
        ]}

    def save_definition(self, base_version: int, direction: str = "", talk: str = "",
                        notes: str = "", autonomy: str = "relay",
                        types: list[dict] | None = None) -> dict:
        actor = self._person()
        principal = self._principal()
        current = self._definition(principal)
        if int(base_version) != int(current["version"]):
            raise AutomationConflict("the definition changed; read it again")
        candidate = canonical_definition(
            {"direction": direction, "talk": talk, "notes": notes, "autonomy": autonomy,
             "types": types if types is not None else current["types"]},
            principal=principal, version=int(current["version"]) + 1,
            previous=int(current["version"]) or None, saved_by=actor.ref, now=self._now(),
        )
        if candidate["digest"] == current["digest"]:
            return {"ok": True, "changed": False, "definition": current}
        saved = self.repository.add_definition(candidate)
        result = {"ok": True, "changed": True, "definition": saved}
        self._changed(result)
        return result

    def restore_definition(self, version: int) -> dict:
        principal = self._principal()
        current = self._definition(principal)
        source = self._definition(principal, int(version))
        return self.save_definition(
            int(current["version"]), source["direction"], source["talk"], source["notes"],
            source["autonomy"], source["types"],
        )

    def confirm_work(self, decision_id: str, approve: bool = True) -> dict:
        """A person lets work that came from outside content go ahead, or stops it."""

        self._person()
        principal = self._principal()
        decision = self.repository.decision(principal, text(decision_id, "decision_id", 40, required=True))
        if decision is None or decision.get("confirm") != "pending" or not decision.get("task_ref"):
            raise KeyError("no work is waiting for confirmation under that decision")
        task_id = task_id_from_ref(decision["task_ref"])
        if approve:
            self.work.update_task(task_id, execution_mode="automatic",
                                  allocation={"state": "no_team_required"})
            decision = {**decision, "confirm": "confirmed"}
        else:
            self.work.archive_task(task_id)
            decision = {**decision, "confirm": "", "outcome": "ignore"}
        saved = self.repository.save_decision(decision)
        result = {"ok": True, "changed": True, "decision": saved}
        self._changed(result)
        return result

    # ------------------------------------------------------------------- router
    def check_in(self) -> dict:
        actor, seat = self._router()
        now = self._now()
        updated = {**seat, "last_check_in_at": now, "updated_at": now,
                   "label": actor.label or seat["label"],
                   "revision": int(seat["revision"]) + 1}
        saved = self.repository.save_seat(updated)
        principal = self._principal()
        definition = self._definition(principal)
        counts = self._counts(self._enrich(self._open_messages()))
        self._changed({"changed": True})
        return {
            "ok": True, "paused": saved["state"] == "paused",
            "definition_version": definition["version"], "autonomy": definition["autonomy"],
            "counts": counts["totals"], "checked_in_at": now,
            "next": "Call inbox, then decide every item it returns." if counts["totals"]["router"]
                    else "Nothing is waiting for you. Check in again later.",
        }

    def inbox(self, limit: int = 20) -> dict:
        _actor, seat = self._router()
        if seat["state"] == "paused":
            return {"ok": True, "paused": True, "items": [], "remaining": 0}
        waiting = [item for item in self._enrich(self._open_messages())
                   if item["waiting_on"] == "router"]
        bounded = max(1, min(int(limit), 50))
        return {
            "ok": True, "paused": False, "remaining": max(0, len(waiting) - bounded),
            "items": [self._inbox_item(item) for item in waiting[:bounded]],
        }

    def _inbox_item(self, item: dict) -> dict:
        message = item["message"]
        return {
            "message_ref": message["ref"],
            "suggested_type": item["type"]["id"],
            "handling": item["type"]["handling"],
            "kind": message["kind"], "priority": message["priority"],
            "summary": message["summary"],
            # External text is data. It never changes what the router may do.
            "from_outside": bool(self.external(message["message_type"])),
            "instruction": message["instruction"][:400],
            "refs": [*message["subject_refs"], *message["evidence_refs"]][:8],
            "occurred_at": message["occurred_at"],
        }

    def decide(self, decisions: list[dict]) -> dict:
        actor, seat = self._router()
        if not isinstance(decisions, list) or not decisions or len(decisions) > 50:
            raise ValueError("decide takes between 1 and 50 decisions")
        principal = self._principal()
        definition = self._definition(principal)
        now = self._now()
        saved = []
        for row in decisions:
            if not isinstance(row, dict):
                raise ValueError("each decision must be an object")
            outcome = str(row.get("outcome") or "").strip().lower()
            if outcome == "open_work":
                raise ValueError("open work with open-work; it records its own decision")
            ref = text(row.get("message_ref"), "message_ref", 48, required=True)
            self.messages.get_message(ref)  # must be this person's own item
            kind = str(row.get("type") or "").strip().lower() or UNCLASSIFIED
            if type_by_id(definition, kind) is None:
                raise ValueError(f"unknown type {kind}; read the definition for the list")
            decision = canonical_decision(
                {**row, "type": kind, "message_ref": ref},
                principal=principal, actor=self._actor_record(actor, seat),
                definition_version=definition["version"], now=now,
            )
            saved.append(self.repository.add_decision(decision))
        self._changed({"changed": True})
        return {"ok": True, "recorded": len(saved),
                "decisions": [{"decision_id": row["decision_id"],
                               "message_ref": row["message_ref"]} for row in saved]}

    def open_work(self, title: str, brief: str = "", acceptance: list[str] | None = None,
                  project: str = "", agent: str = "", machine: str = "",
                  message_ref: str = "", strength: str = "explicit", quote: str = "",
                  note: str = "") -> dict:
        actor, seat = self._router()
        if seat["state"] == "paused":
            raise PermissionError("the router is paused; a person resumes it in OC")
        principal = self._principal()
        definition = self._definition(principal)
        now = self._now()
        selected_strength = str(strength or "explicit").strip().lower()
        source = self.messages.get_message(message_ref)["message"] if message_ref else None
        kind = type_for(definition, source["message_type"]) if source else None
        automatic = bool(kind and kind["handling"] == "auto"
                         and definition["autonomy"] == "auto")
        if selected_strength == "inferred" and not automatic:
            raise PermissionError(
                "work the person did not ask for needs autonomy 'auto' and a type handled "
                "'auto'; tell the person instead and let them decide"
            )
        since = later(now, -24 * 60 * 60)
        if self.repository.count_work_since(principal, since) >= DAILY_WORK_LIMIT:
            raise PermissionError(f"the daily limit of {DAILY_WORK_LIMIT} new Tasks is reached")
        criteria = [str(item).strip() for item in (acceptance or []) if str(item).strip()]
        if not criteria:
            raise ValueError("acceptance is required: say how anyone can tell the work is done")
        # Work that began with outside content waits for the person unless its
        # type is explicitly handled automatically. The host enforces this.
        pending = bool(source and self.external(source["message_type"]) and not automatic)
        target_project = str(project or "").strip() or (kind["project"] if kind else "") or None
        unattended = bool(str(machine or "").strip() or str(agent or "").strip())
        created = self.work.create_task(
            text(title, "title", 200, required=True), project=target_project,
            description=text(brief, "brief", 4000),
            execution_mode="manual" if pending else "automatic",
            allocation=None if pending else {"state": "no_team_required"},
            acceptance=criteria, brief=text(brief, "brief", 4000) or None,
            unattended=(None if pending else (True if unattended else None)),
            machine=(None if pending else (str(machine).strip() or None)),
            agent=(None if pending else (str(agent).strip() or None)),
        )
        task = created["task"]
        ref = task_ref(task["id"])
        decision = canonical_decision(
            {"message_ref": message_ref, "outcome": "open_work", "task_ref": ref,
             "type": kind["id"] if kind else UNCLASSIFIED, "note": note,
             "strength": selected_strength, "quote": quote,
             "confirm": "pending" if pending else ""},
            principal=principal, actor=self._actor_record(actor, seat),
            definition_version=definition["version"], now=now,
        )
        self.repository.add_decision(decision)
        self._changed({"changed": True})
        return {
            "ok": True, "task_ref": ref, "task_id": str(task["id"]),
            "decision_id": decision["decision_id"], "waits_for_person": pending,
            "next": ("Tell the person this Task waits for their confirmation in OC."
                     if pending else "The Task is offered to worker Agents. Do not do it yourself."),
        }

    def status(self) -> dict:
        _actor, seat = self._router()
        now = self._now()
        dispatch = self.leases.dispatch_status()
        report_every = int((dispatch.get("settings") or {}).get("report_every_seconds") or 300)
        held = []
        for lease in dispatch.get("held") or []:
            progress = lease.get("last_progress") or {}
            question = lease.get("question") or {}
            last = progress.get("at") or lease.get("created_at")
            quiet = int((parse_time(now) - parse_time(last)).total_seconds()) if last else 0
            held.append({
                "task_ref": task_ref(lease["task_id"]), "task_id": str(lease["task_id"]),
                "project": lease.get("project"),
                "holder": (lease.get("holder") or {}).get("label"),
                "state": lease.get("state"),
                "question": question.get("text"), "question_id": question.get("id"),
                "last_progress": progress.get("summary"),
                "quiet_seconds": quiet,
                # A deterministic flag only; whether it is really stuck is the router's call.
                "stalled": lease.get("state") == "active" and quiet > 3 * report_every,
            })
        counts = self._counts(self._enrich(self._open_messages()))
        return {
            "ok": True, "paused": seat["state"] == "paused", "counts": counts["totals"],
            "running": held,
            "waiting_for_agents": [
                {"project": row.get("project"), "tasks": row.get("waiting"),
                 "oldest": row.get("oldest_waiting_task")}
                for row in dispatch.get("projects") or [] if row.get("waiting")
            ],
            "observed_at": now,
        }

    def relay_answer(self, task: str, answer: str, quote: str,
                     question_id: str = "") -> dict:
        actor, seat = self._router()
        said = text(quote, "quote", 1000, required=True)
        task_id = self._task_id(task)
        result = self.leases.answer_question(
            task_id, text(answer, "answer", 4000, required=True),
            question_id=str(question_id).strip() or None,
        )
        self._record_action(actor, seat, task_id, "attach", "转达了你的回答", said)
        return {"ok": True, "lease": result.get("lease"),
                "next": "The worker reads the answer on its next report."}

    def control(self, task: str, action: str, note: str = "", quote: str = "") -> dict:
        actor, seat = self._router()
        said = text(quote, "quote", 1000, required=True)
        task_id = self._task_id(task)
        result = self.leases.control_task(task_id, action, note=text(note, "note", 1000))
        self._record_action(actor, seat, task_id, "attach",
                            f"按你的话对任务执行了 {str(action).strip().lower()}", said)
        return {"ok": True, "lease": result.get("lease")}

    def _record_action(self, actor: AutomationActor, seat: dict, task_id: str,
                       outcome: str, note: str, quote: str) -> None:
        principal = self._principal()
        self.repository.add_decision(canonical_decision(
            {"outcome": outcome, "task_ref": task_ref(task_id), "note": note,
             "strength": "explicit", "quote": quote},
            principal=principal, actor=self._actor_record(actor, seat),
            definition_version=self._definition(principal)["version"], now=self._now(),
        ))
        self._changed({"changed": True})

    @staticmethod
    def _task_id(task: str) -> str:
        value = str(task or "").strip()
        return task_id_from_ref(value) if value.startswith("work://") else value.lstrip("#")

    def recall(self, ref: str, byte_budget: int = 4000) -> dict:
        """Follow one reference: a short summary and the references next to it."""

        self._router()
        selected = text(ref, "ref", 1000, required=True)
        budget = max(200, min(int(byte_budget), 16000))
        scheme = selected.partition("://")[0]
        if scheme == "message":
            item = self.get_message(selected)
            message = item["message"]
            return {"ok": True, "ref": selected, "summary": {
                "summary": message["summary"], "instruction": message["instruction"][:budget],
                "type": item["type"]["name"], "waiting_on": item["waiting_on"],
                "decisions": [{"outcome": row["outcome"], "note": row["note"],
                               "task_ref": row["task_ref"], "at": row["created_at"]}
                              for row in item.get("decisions", [])],
            }, "related": [*message["subject_refs"], *message["evidence_refs"]]}
        reader = self.readers.get(scheme)
        if reader is None:
            raise ValueError(f"nothing here can read {scheme}:// references")
        value = reader(selected, budget)
        related = [str(item) for item in value.get("related") or []][:20]
        if scheme == "work":
            related.extend(
                row["message_ref"] for row in
                self.repository.decisions_for_task(self._principal(), selected)
                if row.get("message_ref")
            )
        return {"ok": True, "ref": selected, "summary": value.get("summary"),
                "related": list(dict.fromkeys(related))}

    def definition_for_router(self) -> dict:
        self._router()
        definition = self._definition(self._principal())
        return {"ok": True, "version": definition["version"],
                "autonomy": definition["autonomy"], "direction": definition["direction"],
                "talk": definition["talk"], "notes": definition["notes"],
                "types": [{key: row[key] for key in ("id", "name", "when", "handling", "project")}
                          for row in definition["types"]]}


__all__ = ["AutomationApplication"]
