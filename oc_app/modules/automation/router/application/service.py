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
    DAILY_WORK_LIMIT, EXPECTED_INTERVAL_SECONDS, UNCLASSIFIED, canonical_decision,
    canonical_definition, canonical_seat, check_in_interval, default_definition, later,
    parse_time, principal_ref, record_check_in, seat_health, text, type_by_id, type_for,
    waiting_on,
)
from .ports import AutomationRepository, LeaseReader, MessageReader, Schedules, WorkWriter

_CLOSED_TASK = frozenset({"done", "archived"})
#: How long "the next connection you allow becomes the router" stays meant.
SEAT_INTENT_SECONDS = 30 * 60
#: What a person tells a router that is slow or has stopped coming.
DUTY_FIX_SENTENCE = ("用 OC 的 automation/router 签到，并确认每 5 分钟回来一次的定时还在运行；"
                     "如果间隔比 5 分钟长，请改成 5 分钟。")
#: The fixed answers of a permission question, with the words pages show.
PERMISSION_LABELS = {"allow_once": "允许一次", "allow_always": "这个任务里始终允许",
                     "reject": "拒绝"}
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
    #: The Schedules component; ``None`` in tests that do not need it.
    schedules: Schedules | None = None
    #: The person's view of the Agent directory: ``public_directory(endpoint)`` rows.
    directory: Callable[[], list[dict]] = lambda: []
    #: This OC's MCP endpoint, for the sentence a person gives an Agent.
    endpoint: Callable[[], str] = lambda: ""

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
        questions = self._open_questions(views)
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
            answer = self._answerable(message, questions)
            if answer is not None and waits == "you":
                item["answer"] = answer
            if with_history:
                item["decisions"] = history
            result.append(item)
        return result

    def _open_questions(self, views: list[dict]) -> dict[str, dict]:
        """Open lease questions by lease ref, read only when a waiting Message needs one."""

        if not any(view["message"].get("message_type") == "work.lease.waiting" for view in views):
            return {}
        try:
            held = self.leases.dispatch_status().get("held") or []
        except (PermissionError, KeyError, ValueError):
            return {}
        return {f"task://lease/{lease['lease_id']}": lease for lease in held
                if lease.get("state") == "waiting_human" and lease.get("question")}

    @staticmethod
    def _answerable(message: dict, questions: dict[str, dict]) -> dict | None:
        """What a person can answer right in the list: a question, a permission, a due schedule."""

        kind = message.get("message_type")
        if kind == "work.lease.waiting":
            lease = next((questions[ref] for ref in message.get("subject_refs") or []
                          if ref in questions), None)
            if lease is None:
                return None
            asked = lease["question"]
            permission = asked.get("kind") == "permission"
            return {
                "kind": "permission" if permission else "question",
                "task_id": str(lease["task_id"]), "project": lease.get("project"),
                "question_id": asked["id"], "text": asked.get("text") or "",
                "holder": (lease.get("holder") or {}).get("label") or "",
                "agent": (lease.get("holder") or {}).get("agent") or "",
                "tool": asked.get("tool"),
                "options": ([{"id": key, "label": PERMISSION_LABELS[key]}
                             for key in asked.get("options") or () if key in PERMISSION_LABELS]
                            if permission else
                            [{"id": option, "label": option} for option in asked.get("options") or ()]),
            }
        if kind == "automation.schedule.due":
            subject = next((ref for ref in message.get("subject_refs") or []
                            if ref.startswith("automation://schedule/")), "")
            schedule_id, _, slot = subject.removeprefix("automation://schedule/").partition("/")
            if not schedule_id or not slot:
                return None
            return {"kind": "schedule", "schedule_id": schedule_id, "slot": slot,
                    "options": [{"id": "run", "label": "现在做"}, {"id": "skip", "label": "这次跳过"}]}
        return None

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
    def settle_schedules(self, by: str) -> dict:
        """Settle the caller's due schedules; never fails the request it rides on."""

        if self.schedules is None:
            return {"ok": True, "settled": []}
        try:
            return self.schedules.settle(by)
        except (PermissionError, KeyError, ValueError):
            return {"ok": False, "settled": []}

    def next_schedule_due(self) -> str | None:
        """When the person's next schedule falls due, for a caller that keeps time itself."""

        if self.schedules is None:
            return None
        try:
            return self.schedules.next_due_at()
        except (PermissionError, KeyError, ValueError):
            return None

    def attention(self) -> dict:
        """What waits for this person, and where the unseen changes are."""

        if self.actor().kind == "person":
            self.settle_schedules("person")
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
            "ok": True, "schema": "oc.automation-overview/2",
            "seat": seat, "health": seat_health(seat, now=now),
            "interval_seconds": check_in_interval(seat),
            "expected_interval_seconds": EXPECTED_INTERVAL_SECONDS,
            "definition": self._definition(principal),
            "counts": counts["totals"], "modules": counts["modules"],
            "candidates": self._candidates(seat),
            "agents": self._router_agents(),
            "sentence": self.router_sentence(""),
            "duty_sentence": self.duty_sentence(seat.get("agent") if seat else ""),
            "fix_sentence": DUTY_FIX_SENTENCE,
            "intent": self._live_intent(principal, now),
            "recent": self.repository.recent_decisions(principal, limit=20),
            "observed_at": now,
        }

    # ------------------------------------------------- person: connecting one
    def _router_agents(self) -> list[dict]:
        """Directory rows that can keep watch, then "other" for any MCP Agent."""

        rows = [{"id": row["id"], "name": row["name"], "verified": row["verified"]}
                for row in self.directory() if "router" in row["roles"]]
        return [*rows, {"id": "other", "name": "其他 Agent", "verified": False}]

    def router_sentence(self, agent: str) -> str:
        """The one sentence that connects an Agent and puts it on duty."""

        endpoint = self.endpoint() or "{endpoint}"
        row = next((item for item in self.directory() if item["id"] == agent), None)
        connect = (row or {}).get("connect") or {}
        if connect.get("lines"):
            step_one = ("① 运行：" + "；".join(connect["lines"]) + "。" + str(connect.get("then") or ""))
        elif connect.get("then"):
            step_one = "① " + str(connect["then"])
        else:
            step_one = (f"① 把 {endpoint} 添加为名为 oc 的 MCP 服务（streamable-http），"
                        "然后发起它的登录，我会在浏览器里同意。")
        recipe = ((row or {}).get("resident") or {}).get("schedule_recipe") or (
            "给你自己建一个每 5 分钟运行一次的定时任务，内容是：用 OC 的 automation/router 签到并处理收件箱。")
        return ("请把你自己接入我的 OC 并替我值守。" + step_one +
                " ② 连上后打开 automation/router，先签到（check-in），再按它的说明处理收件箱。"
                " ③ " + recipe +
                " 不要向我要密码或 token；哪一步做不到，如实告诉我是哪一步。")

    def duty_sentence(self, agent: str) -> str:
        """For an Agent that is already connected: go on duty and keep coming back."""

        row = next((item for item in self.directory() if item["id"] == agent), None)
        recipe = ((row or {}).get("resident") or {}).get("schedule_recipe") or (
            "给你自己建一个每 5 分钟运行一次的定时任务，内容是：用 OC 的 automation/router 签到并处理收件箱。")
        return ("请用 OC 的 automation/router 替我值守：先签到（check-in），再按它的说明处理收件箱。"
                + recipe)

    def _live_intent(self, principal: str, now: str) -> dict | None:
        intent = self.repository.intent(principal)
        if intent is None or str(intent.get("expires_at") or "") <= now:
            return None
        return intent

    def set_seat_intent(self, agent: str = "") -> dict:
        """The person copied the router sentence: the next connection they allow may be the router."""

        self._person()
        principal = self._principal()
        now = self._now()
        selected = str(agent or "").strip().lower()[:64]
        intent = self.repository.save_intent({
            "principal_ref": principal, "agent": selected, "created_at": now,
            "expires_at": later(now, SEAT_INTENT_SECONDS),
        })
        return {"ok": True, "intent": intent, "sentence": self.router_sentence(selected)}

    def consent_choices(self, principal_id: str, client_name: str) -> dict:
        """What the consent page offers for one connection: which Agent, and which role."""

        principal = principal_ref(principal_id)
        now = self._now()
        intent = self._live_intent(principal, now)
        seat = self.repository.seat(principal)
        name = str(client_name or "").lower()
        guess = next((row["id"] for row in self.directory()
                      if row["id"] in name or row["name"].lower() in name), "")
        return {
            "agents": [{"id": row["id"], "name": row["name"]} for row in self.directory()],
            "agent": (intent or {}).get("agent") or guess,
            "router_preselected": intent is not None,
            "current_router": (seat or {}).get("label") or "",
        }

    def bind_at_consent(self, principal_id: str, client_id: str, client_name: str,
                        agent: str, role: str) -> dict:
        """The person allowed a connection on the consent page and chose its role.

        Called only by the consent form, which has already proved the signed-in
        person; this is the one place a seat is set without the Automation page.
        """

        principal = principal_ref(principal_id)
        now = self._now()
        self.repository.clear_intent(principal)
        if str(role or "").strip().lower() != "router":
            return {"ok": True, "changed": False, "seat": self.repository.seat(principal)}
        previous = self.repository.seat(principal)
        seat = canonical_seat(
            {"client_id": client_id, "label": client_name, "agent": agent, "state": "on"},
            principal=principal, now=now, previous=previous,
        )
        saved = self.repository.save_seat(seat)
        emit_change(self.changes, "automation", principal, outcome={"changed": True})
        return {"ok": True, "changed": True, "seat": saved}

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
        schedule = None
        if self.schedules is not None:
            try:
                schedule = self.schedules.origin_of(ref)
            except (PermissionError, KeyError, ValueError):
                schedule = None
        return {"ok": True, "task_ref": ref,
                "decisions": self.repository.decisions_for_task(self._principal(), ref),
                "schedule": schedule}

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
        saved = self.repository.save_seat(record_check_in(seat, now=now, label=actor.label or ""))
        self.settle_schedules("router")
        principal = self._principal()
        definition = self._definition(principal)
        counts = self._counts(self._enrich(self._open_messages()))
        self._changed({"changed": True})
        return {
            "ok": True, "paused": saved["state"] == "paused",
            "definition_version": definition["version"], "autonomy": definition["autonomy"],
            "counts": counts["totals"], "checked_in_at": now,
            "expected_interval_seconds": EXPECTED_INTERVAL_SECONDS,
            "measured_interval_seconds": check_in_interval(saved),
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
            # A due "ask me first" schedule: answer it with start-schedule.
            **({"schedule": {key: item["answer"][key] for key in ("schedule_id", "slot")}}
               if (item.get("answer") or {}).get("kind") == "schedule" else {}),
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

    # --------------------------------------------------------- router: schedules
    def _need_schedules(self) -> Schedules:
        if self.schedules is None:
            raise RuntimeError("schedules are not available on this OC")
        return self.schedules

    def router_schedules(self) -> dict:
        self._router()
        rows = self._need_schedules().list_schedules()["schedules"]
        return {"ok": True, "schedules": [
            {key: row.get(key) for key in ("schedule_id", "name", "what", "when", "mode", "state",
                                          "project", "next_due_at", "last_run")}
            for row in rows]}

    def router_set_schedule(self, action: str, quote: str, schedule_id: str = "",
                            name: str = "", what: str = "", trigger: dict | None = None,
                            timezone: str = "", mode: str = "run", project: str = "",
                            acceptance: list[str] | None = None) -> dict:
        actor, seat = self._router()
        said = text(quote, "quote", 1000, required=True)
        selected = str(action or "").strip().lower()
        schedules = self._need_schedules()
        if selected == "save":
            result = schedules.save_schedule(
                schedule_id=schedule_id, name=name, what=what, trigger=trigger,
                timezone=timezone, mode=mode, project=project, acceptance=acceptance or [])
            note = f"按你的话{'改了' if schedule_id else '建了'}定时「{result['schedule']['name']}」"
        elif selected in {"pause", "resume"}:
            result = schedules.set_state(schedule_id, "paused" if selected == "pause" else "on")
            note = f"按你的话{'暂停' if selected == 'pause' else '恢复'}了一条定时"
        elif selected == "remove":
            result = schedules.remove_schedule(schedule_id)
            note = "按你的话删除了一条定时"
        else:
            raise ValueError("action must be save, pause, resume or remove")
        principal = self._principal()
        self.repository.add_decision(canonical_decision(
            {"outcome": "record", "note": note, "strength": "explicit", "quote": said},
            principal=principal, actor=self._actor_record(actor, seat),
            definition_version=self._definition(principal)["version"], now=self._now(),
        ))
        return result

    def start_schedule(self, schedule_id: str, slot: str, approve: bool = True,
                       quote: str = "") -> dict:
        """Answer a due "ask me first" schedule: the person here, or the router quoting them."""

        actor = self.actor()
        if actor.kind == "agent":
            _actor, _seat = self._router()
            text(quote, "quote", 1000, required=True)
        return self._need_schedules().start_asked(schedule_id, slot, bool(approve))

    # ------------------------------------------------------------ person: schedules
    def list_schedules(self) -> dict:
        self._person()
        schedules = self._need_schedules()
        result = schedules.list_schedules()
        hosting = []
        try:
            hosting = self.leases.dispatch_status().get("machines") or []
        except (PermissionError, KeyError, ValueError):
            pass
        seat = self.repository.seat(self._principal())
        return {**result, "hosting_online": any(row.get("online") for row in hosting),
                "router": seat_health(seat, now=self._now())}

    def get_schedule(self, schedule_id: str) -> dict:
        self._person()
        return self._need_schedules().get_schedule(schedule_id)

    def save_schedule(self, schedule_id: str = "", name: str = "", what: str = "",
                      trigger: dict | None = None, timezone: str = "", mode: str = "run",
                      project: str = "", agent: str = "", machine: str = "",
                      acceptance: list[str] | None = None,
                      expected_revision: int | None = None) -> dict:
        self._person()
        return self._need_schedules().save_schedule(
            schedule_id=schedule_id, name=name, what=what, trigger=trigger, timezone=timezone,
            mode=mode, project=project, agent=agent, machine=machine, acceptance=acceptance,
            expected_revision=expected_revision)

    def set_schedule_state(self, schedule_id: str, state: str) -> dict:
        self._person()
        return self._need_schedules().set_state(schedule_id, state)

    def remove_schedule(self, schedule_id: str) -> dict:
        self._person()
        return self._need_schedules().remove_schedule(schedule_id)

    def run_schedule_now(self, schedule_id: str) -> dict:
        self._person()
        return self._need_schedules().run_now(schedule_id)

    def answer_schedule(self, schedule_id: str, slot: str, approve: bool = True) -> dict:
        self._person()
        return self.start_schedule(schedule_id, slot, approve)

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
