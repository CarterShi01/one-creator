"""Hermes Kanban adapter for Brain-owned Tasks.

The adapter only calls ``kanban_tools``. That module is the OC anti-corruption
boundary over the pinned Hermes ``kanban_db`` API; this file never imports
``hermes_cli`` or opens the native database directly.
"""

import urllib.parse

from task_errors import Conflict, TaskNotFound
from task_store import EXTENSION_URI, TERMINAL_STATES


BACKEND_REF = "infra://hermes-kanban"
MARKER_PREFIX = "oc-task:"


class HermesAdapterError(RuntimeError):
    pass


class HermesTaskBackend:
    backend_ref = BACKEND_REF

    def __init__(self, kanban=None, board_resolver=None, assignee="cto"):
        self._kanban = kanban
        self._board_resolver = board_resolver or (
            lambda project_ref: project_ref[len("project://"):])
        self.assignee = assignee

    def _facade(self):
        if self._kanban is None:
            import kanban_tools
            self._kanban = kanban_tools
        return self._kanban

    @staticmethod
    def marker(task_id):
        return MARKER_PREFIX + task_id

    @staticmethod
    def native_ref(board, card_id):
        return "kanban://%s/%s" % (
            urllib.parse.quote(str(board), safe="-_.~"),
            urllib.parse.quote(str(card_id), safe="-_.~"),
        )

    @staticmethod
    def _native_parts(native_ref):
        parsed = urllib.parse.urlsplit(native_ref)
        if parsed.scheme != "kanban" or not parsed.netloc or not parsed.path.strip("/"):
            raise HermesAdapterError("invalid Hermes native ref")
        return urllib.parse.unquote(parsed.netloc), urllib.parse.unquote(parsed.path.strip("/"))

    def _board(self, task):
        extension = task["metadata"][EXTENSION_URI]
        return self._board_resolver(extension["projectRef"])

    @staticmethod
    def _body(extension):
        lines = [extension["objective"]]
        criteria = extension.get("successCriteria") or []
        constraints = extension.get("constraints") or []
        if criteria:
            lines.append("\nSuccess criteria:\n" + "\n".join("- " + value for value in criteria))
        if constraints:
            lines.append("\nConstraints:\n" + "\n".join("- " + value for value in constraints))
        return "\n".join(lines)

    def _find(self, marker, board):
        result = self._facade().find_by_created_by(marker, board=board, include_archived=True)
        cards = list(result.get("cards") or [])
        if len(cards) > 1:
            raise HermesAdapterError("multiple Hermes Cards share Task marker %s" % marker)
        return cards[0] if cards else None

    def bind(self, store, task_id):
        task = store.get(task_id)
        extension = task["metadata"][EXTENSION_URI]
        if (extension.get("execution") or {}).get("backendRef") != BACKEND_REF:
            raise HermesAdapterError("Task does not request Hermes backend")
        for dependency_ref in extension.get("dependencyTaskRefs") or []:
            dependency = store.get(dependency_ref[len("task://"):])
            if dependency["status"]["state"] != "TASK_STATE_COMPLETED":
                return {"task": task, "binding": store.get_binding(task_id, BACKEND_REF)}

        def submit(_task, _binding):
            try:
                board = (self._native_parts(_binding["native_ref"])[0]
                         if _binding.get("native_ref") else self._board(task))
            except Exception as error:
                return {"state": "unknown",
                        "error": "Hermes board resolution unavailable: %s"
                                 % type(error).__name__}
            marker = self.marker(task_id)
            try:
                card = self._find(marker, board)
            except Exception as error:
                return {"state": "unknown",
                        "error": "Hermes marker lookup unavailable or ambiguous: %s"
                                 % type(error).__name__}
            if _binding.get("native_ref") is not None:
                if card is None:
                    return {"state": "failed",
                            "error": "bound Hermes Card is missing; replacement is forbidden"}
                recovered_ref = self.native_ref(board, card["id"])
                if recovered_ref != _binding["native_ref"]:
                    return {"state": "failed",
                            "error": "Hermes marker no longer resolves to its immutable Card"}
            if card is None:
                try:
                    result = self._facade().create(
                        extension["title"], assignee=self.assignee,
                        body=self._body(extension), board=board,
                        created_by=marker, idempotency_key=marker)
                    if result.get("error") or not result.get("id"):
                        return {"state": "failed",
                                "error": result.get("error") or "Hermes create returned no id"}
                    card = {"id": result["id"], "status": "ready", "created_by": marker}
                except Exception as error:  # response may be lost after native commit
                    try:
                        card = self._find(marker, board)
                    except Exception:
                        card = None
                    if card is None:
                        return {"state": "unknown",
                                "error": "Hermes create outcome unknown: %s"
                                         % type(error).__name__}
            return {"state": "bound", "nativeRef": self.native_ref(board, card["id"])}

        result = store.submit_binding(task_id, BACKEND_REF, submit)
        if result["binding"]["state"] == "bound":
            return self.sync(store, task_id)
        if result["binding"]["state"] == "detached" and "error" not in result:
            result["error"] = "detached Hermes binding is terminal"
        if result["binding"]["state"] in ("unknown", "failed"):
            result = self._project_binding_degradation(store, task_id, result)
        return result

    @staticmethod
    def _project_binding_degradation(store, task_id, result):
        task = store.get(task_id)
        if task["status"]["state"] in TERMINAL_STATES:
            result["task"] = task
            return result
        binding_state = result["binding"]["state"]
        text = ("Hermes binding outcome is unknown."
                if binding_state == "unknown" else "Hermes binding requires operator attention.")
        status_message = task["status"].get("message") or {}
        dynamic = (status_message.get("metadata") or {}).get(EXTENSION_URI) or {}
        current_text = "".join(
            part.get("text", "") for part in status_message.get("parts") or []
            if isinstance(part, dict))
        if dynamic.get("substate") == "unknown" and current_text == text:
            result["task"] = task
            return result
        message = store.make_status_message(
            task_id, text, "unknown", None, "unknown", {
                "actor": "founder",
                "label": "Inspect Hermes binding",
                "guide": "Check provider health and the durable Task binding before retrying.",
            })
        try:
            result["task"] = store.transition(
                task_id, task["status"]["state"], task["revision"], message,
                actor=BACKEND_REF, kind="backend-binding-degraded")
        except Conflict:
            result["task"] = store.get(task_id)
        return result

    def observe(self, native_ref):
        board, card_id = self._native_parts(native_ref)
        observation = self._facade().card_observation(card_id, board=board)
        if observation.get("error"):
            raise TaskNotFound("Hermes Card not found")
        card = observation["card"]
        evidence = [native_ref]
        run_id = card.get("run_id") or ((observation.get("last_event") or {}).get("run_id"))
        if run_id is not None:
            evidence.append(native_ref + "/runs/" + urllib.parse.quote(str(run_id), safe="-_.~"))
        return {
            "card": card,
            "cursor": observation.get("cursor"),
            "evidenceRefs": evidence,
            "runId": run_id,
        }

    @staticmethod
    def _mapped_status(card, local_state):
        native = card.get("status")
        if native in ("triage", "todo", "ready"):
            state = ("TASK_STATE_WORKING" if local_state in
                     ("TASK_STATE_WORKING", "TASK_STATE_INPUT_REQUIRED",
                      "TASK_STATE_AUTH_REQUIRED")
                     else "TASK_STATE_SUBMITTED")
            return state, "Hermes Card is queued.", "agent", "agent://hermes", "queued", {
                "actor": "agent", "label": "Run queued Card",
                "guide": "Hermes Kanban will dispatch the queued Card."}
        if native == "scheduled":
            return "TASK_STATE_WORKING", "Hermes Card is waiting on its schedule.", \
                "external", "external://scheduler", "waiting-external", {
                    "actor": "external", "label": "Wait for schedule",
                    "guide": "The native schedule controls the next execution attempt."}
        if native in ("running", "review"):
            substate = "waiting-agent" if native == "review" else "unknown"
            return "TASK_STATE_WORKING", "Hermes Card is %s." % native, \
                "agent", "agent://hermes", substate, {
                    "actor": "agent", "label": "Continue Hermes execution",
                    "guide": "Progress is authoritative in Hermes Kanban."}
        if native == "blocked":
            return "TASK_STATE_INPUT_REQUIRED", "Hermes Card requires input.", \
                "principal", "principal://founder", "unknown", {
                    "actor": "founder", "label": "Resolve blocked Card",
                    "guide": "Open the Hermes execution surface and provide the missing decision."}
        if native == "done":
            return "TASK_STATE_COMPLETED", "Hermes Card completed.", "none", None, "unknown", None
        if native == "archived":
            return "TASK_STATE_CANCELED", "Hermes Card was archived.", "none", None, "unknown", None
        return local_state, "Hermes Card state is unknown.", "unknown", None, "unknown", None

    def sync(self, store, task_id):
        for _attempt in range(2):
            task = store.get(task_id)
            binding = store.get_binding(task_id, BACKEND_REF)
            if binding["state"] != "bound" or not binding["native_ref"]:
                return {"task": task, "binding": binding}
            try:
                observation = self.observe(binding["native_ref"])
            except Exception as error:  # native absence differs from transient provider ambiguity
                state = "failed" if isinstance(error, TaskNotFound) else "unknown"
                try:
                    degraded = store.update_binding(
                        task_id, BACKEND_REF, state, binding["revision"])
                except Conflict:
                    degraded = store.get_binding(task_id, BACKEND_REF)
                result = {"task": store.get(task_id), "binding": degraded,
                          "error": "Hermes observation unavailable: %s" % type(error).__name__}
                return self._project_binding_degradation(store, task_id, result)
            if observation.get("cursor") == binding.get("cursor"):
                return {"task": task, "binding": binding}
            state, text, holder_kind, holder_ref, substate, next_action = self._mapped_status(
                observation["card"], task["status"]["state"])
            message = store.make_status_message(
                task_id, text, holder_kind, holder_ref, substate, next_action)
            run_id = observation.get("runId")
            attempt = None
            native_status = observation["card"].get("status")
            if run_id is not None:
                board, _card_id = self._native_parts(binding["native_ref"])
                attempt = {
                    "id": "hermes:%s:%s" % (
                        urllib.parse.quote(str(board), safe="-_.~"),
                        urllib.parse.quote(str(run_id), safe="-_.~")),
                    "executorRef": "agent://hermes",
                    "handRef": "hand://hermes-core",
                    "state": "active" if native_status in ("running", "review") else "closed",
                    "outcome": native_status if native_status not in ("running", "review") else None,
                }
            elif native_status in {
                    "triage", "todo", "ready", "scheduled", "blocked", "done", "archived"}:
                attempt = {"closeActive": True, "outcome": native_status}
            try:
                return store.apply_backend_observation(
                    task_id, BACKEND_REF, task["revision"], binding["revision"],
                    state, message, cursor=observation.get("cursor"),
                    evidence_refs=observation.get("evidenceRefs"), attempt=attempt)
            except Conflict:
                if _attempt:
                    raise
        raise Conflict("Task backend sync did not converge")

    def cancel(self, store, task_id, reason=None, expected_revision=None):
        task = store.get(task_id)
        binding = store.get_binding(task_id, BACKEND_REF)
        revision = task["revision"] if expected_revision is None else expected_revision
        if binding["native_ref"]:
            board, card_id = self._native_parts(binding["native_ref"])
            result = self._facade().cancel(card_id, board=board)
            if not result.get("ok"):
                observation = self.observe(binding["native_ref"])
                if observation["card"].get("status") != "archived":
                    raise HermesAdapterError("Hermes Card cancel did not land")
            if binding["state"] == "bound":
                return self.sync(store, task_id)
        canceled = store.cancel(task_id, BACKEND_REF, reason, revision)
        latest = store.get_binding(task_id, BACKEND_REF)
        if latest["state"] != "detached":
            try:
                store.update_binding(task_id, BACKEND_REF, "detached", latest["revision"])
            except Conflict:
                pass
        return canceled

    def legacy_tasks(self, board, project_ref):
        cards = self._facade().legacy_cards(board=board).get("cards") or []
        return [self._legacy_task(board, project_ref, card) for card in cards]

    @classmethod
    def _legacy_task(cls, board, project_ref, card):
        native_ref = cls.native_ref(board, card["id"])
        state, text, holder_kind, holder_ref, substate, next_action = cls._mapped_status(
            card, "TASK_STATE_SUBMITTED")
        holder = {"kind": holder_kind}
        if holder_ref is not None:
            holder["ref"] = holder_ref
        dynamic = {"holder": holder, "substate": substate}
        if next_action is not None:
            dynamic["nextAction"] = next_action
        legacy_id = "legacy:hermes:%s:%s" % (
            urllib.parse.quote(str(board), safe="-_.~"),
            urllib.parse.quote(str(card["id"]), safe="-_.~"))
        return {
            "id": legacy_id,
            "status": {
                "state": state,
                "message": {
                    "messageId": "legacy-status:" + legacy_id,
                    "taskId": legacy_id,
                    "role": "ROLE_AGENT",
                    "parts": [{"text": text}],
                    "metadata": {EXTENSION_URI: dynamic},
                },
            },
            "metadata": {EXTENSION_URI: {
                "schemaVersion": 1,
                "title": card.get("title") or "Legacy Hermes Card",
                "objective": "Unknown: this legacy Hermes Card did not declare a system-level objective.",
                "projectRef": project_ref,
                "createdByRef": "principal://legacy-hermes",
                "assignedAgentRef": "agent://hermes",
                "coordinatorRef": None,
                "dependencyTaskRefs": [],
                "execution": {
                    "mode": "orchestrated",
                    "backendRef": BACKEND_REF,
                    "nativeRefs": [native_ref],
                    "surfaceRef": "hermes-webui://kanban",
                },
            }},
        }
