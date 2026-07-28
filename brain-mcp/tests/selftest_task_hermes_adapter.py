#!/usr/bin/env python3
"""P6 Hermes adapter regression without requiring the vendor checkout."""

import concurrent.futures
import copy
import os
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
REPO = os.path.dirname(BRAIN)
sys.path.insert(0, BRAIN)
sys.path.insert(0, REPO)
import _paths  # noqa: F401,E402
import _repo  # noqa: E402
from hermes_backend import BACKEND_REF, HermesTaskBackend  # noqa: E402
contract_api = _repo.task_api()
import task_policy as policy  # noqa: E402
from task_authorities import AuthoritySnapshot  # noqa: E402
from task_errors import NotAllowed  # noqa: E402
from task_reconcile import reconcile  # noqa: E402
from task_runtime import TaskRuntime, TaskScope  # noqa: E402
from task_store import EXTENSION_URI, TaskStore  # noqa: E402


class FakeKanban:
    def __init__(self):
        self.cards = {}
        self.events = []
        self.create_calls = 0
        self.crash_after_create = False
        self.lookup_error = False
        self.observation_error = False
        self.explicit_create_error = None

    def find_by_created_by(self, marker, board=None, include_archived=True):
        if self.lookup_error:
            raise RuntimeError("lookup unavailable")
        cards = [dict(card) for card in self.cards.values()
                 if card.get("created_by") == marker
                 and (include_archived or card.get("status") != "archived")]
        return {"board": board, "cards": cards, "count": len(cards)}

    def create(self, title, assignee=None, body=None, board=None, created_by=None,
               idempotency_key=None, **kwargs):
        self.create_calls += 1
        if self.explicit_create_error:
            return {"error": self.explicit_create_error}
        existing = next((card for card in self.cards.values()
                         if card.get("idempotency_key") == idempotency_key), None)
        if existing is None:
            card_id = "t_%08d" % len(self.cards)
            existing = {
                "id": card_id, "title": title, "body": body, "assignee": assignee,
                "status": "ready", "priority": 0, "created_by": created_by,
                "run_id": None, "result": None, "idempotency_key": idempotency_key,
            }
            self.cards[card_id] = existing
            self._event(card_id, "created", None)
        if self.crash_after_create:
            self.crash_after_create = False
            raise RuntimeError("response lost after native commit")
        return {"ok": True, "id": existing["id"], "board": board,
                "created_by": created_by}

    def _event(self, card_id, kind, run_id):
        self.events.append({"id": len(self.events) + 1, "card": card_id,
                            "kind": kind, "run_id": run_id, "created_at": len(self.events) + 1})

    def set_status(self, card_id, status, run_id=None, result=None):
        card = self.cards[card_id]
        card["status"] = status
        card["run_id"] = run_id
        card["result"] = result
        self._event(card_id, status, run_id)

    def card_observation(self, card_id, board=None):
        if self.observation_error:
            raise RuntimeError("observation unavailable")
        card = self.cards.get(card_id)
        if card is None:
            return {"error": "missing"}
        events = [event for event in self.events if event["card"] == card_id]
        latest = events[-1] if events else None
        return {"board": board, "card": dict(card),
                "cursor": str(latest["id"]) if latest else None,
                "last_event": latest}

    def legacy_cards(self, board=None, limit=1000):
        active = {"triage", "todo", "scheduled", "ready", "running", "blocked", "review"}
        cards = [dict(card) for card in self.cards.values()
                 if card["status"] in active
                 and not str(card.get("created_by") or "").startswith("oc-task:")]
        return {"board": board, "cards": cards[:limit]}

    def cancel(self, card_id, board=None):
        if card_id not in self.cards:
            return {"ok": False}
        self.set_status(card_id, "archived", run_id=self.cards[card_id].get("run_id"))
        return {"ok": True}


def _metadata(title="Hermes adapter Task"):
    return {EXTENSION_URI: {
        "schemaVersion": 1,
        "title": title,
        "objective": "Execute through the Hermes Kanban backend.",
        "projectRef": "project://one-creator",
        "goalRefs": [],
        "successCriteria": ["Native Card completes"],
        "constraints": ["Use one recoverable binding"],
        "createdByRef": "principal://founder",
        "assignedAgentRef": "agent://hermes",
        "coordinatorRef": "agent://hermes",
        "dependencyTaskRefs": [],
        "execution": {
            "mode": "orchestrated",
            "backendRef": BACKEND_REF,
            "nativeRefs": [],
            "surfaceRef": "hermes-webui://kanban",
        },
    }}


def _message(message_id):
    return {"messageId": message_id, "role": "ROLE_USER",
            "parts": [{"text": "Execute with Hermes."}]}


def _direct_metadata(title="Direct dependency"):
    metadata = _metadata(title)
    extension = metadata[EXTENSION_URI]
    extension["assignedAgentRef"] = "agent://dev-codex"
    extension["coordinatorRef"] = None
    extension["execution"] = {
        "mode": "self", "backendRef": None, "nativeRefs": [],
    }
    return metadata


def _new_store(root, name):
    return TaskStore(os.path.join(root, name + ".db"))


def main():
    root = tempfile.mkdtemp(prefix="oc-task-p6-")
    fake = FakeKanban()
    fake.crash_after_create = True
    store = _new_store(root, "recover")
    task = store.create("founder", _message("p6-recover"), _metadata())
    assert task["status"]["message"]["metadata"][EXTENSION_URI]["substate"] == "waiting-backend"
    adapter = HermesTaskBackend(fake, board_resolver=lambda _ref: "one-creator")

    bound = adapter.bind(store, task["id"])
    assert bound["binding"]["state"] == "bound"
    assert fake.create_calls == 1 and len(fake.cards) == 1
    card = next(iter(fake.cards.values()))
    assert card["created_by"] == "oc-task:" + task["id"]
    assert bound["task"]["status"]["state"] == "TASK_STATE_SUBMITTED"
    assert bound["task"]["status"]["message"]["metadata"][EXTENSION_URI]["substate"] == "queued"

    fake.set_status(card["id"], "running", run_id=7)
    running = adapter.sync(store, task["id"])
    assert running["task"]["status"]["state"] == "TASK_STATE_WORKING"
    attempts = store.attempts(task["id"])
    assert len(attempts) == 1
    assert attempts[0]["id"] == "hermes:one-creator:7" and attempts[0]["state"] == "active"

    fake.set_status(card["id"], "ready")
    reclaimed = adapter.sync(store, task["id"])
    assert reclaimed["task"]["status"]["state"] == "TASK_STATE_WORKING"
    assert reclaimed["task"]["status"]["message"]["metadata"][EXTENSION_URI][
        "substate"] == "queued"
    attempts = store.attempts(task["id"])
    assert attempts[0]["state"] == "closed" and attempts[0]["outcome"] == "ready"

    fake.set_status(card["id"], "running", run_id=8)
    adapter.sync(store, task["id"])
    fake.set_status(card["id"], "done", run_id=8, result="done")
    completed = adapter.sync(store, task["id"])
    assert completed["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    attempts = store.attempts(task["id"])
    assert len(attempts) == 2
    assert attempts[1]["id"] == "hermes:one-creator:8"
    assert attempts[1]["state"] == "closed" and attempts[1]["outcome"] == "done"
    events = store.events(task["id"])
    observed = [event for event in events if event["kind"] == "backend-observed"]
    assert observed and observed[-1]["payload"]["evidenceRefs"][0].startswith("kanban://")
    assert not any("lease" in str(event).lower() for event in observed)

    # Hermes run IDs are board-local; TaskAttempt IDs must remain Store-global.
    second_board_task = store.create(
        "founder", _message("p6-second-board"), _metadata("Second board run"))
    second_board_adapter = HermesTaskBackend(
        fake, board_resolver=lambda _ref: "second-board")
    second_board_adapter.bind(store, second_board_task["id"])
    second_card = next(card for card in fake.cards.values()
                       if card["created_by"] == "oc-task:" + second_board_task["id"])
    fake.set_status(second_card["id"], "running", run_id=7)
    second_board_adapter.sync(store, second_board_task["id"])
    second_attempts = store.attempts(second_board_task["id"])
    assert second_attempts[0]["id"] == "hermes:second-board:7"

    # Syncing the same terminal native state updates only cursor/evidence; Task terminal remains immutable.
    terminal_revision = completed["task"]["revision"]
    repeated = adapter.sync(store, task["id"])
    assert repeated["task"]["revision"] == terminal_revision

    # A provider outage degrades binding truth; recovery reuses immutable native identity.
    outage_fake = FakeKanban()
    outage_store = _new_store(root, "observation-outage")
    outage_task = outage_store.create(
        "founder", _message("p6-observation-outage"), _metadata("Observation outage"))
    outage_adapter = HermesTaskBackend(
        outage_fake, board_resolver=lambda _ref: "one-creator")
    outage_adapter.bind(outage_store, outage_task["id"])
    outage_fake.observation_error = True
    degraded = outage_adapter.sync(outage_store, outage_task["id"])
    assert degraded["binding"]["state"] == "unknown" and outage_fake.create_calls == 1
    assert degraded["task"]["status"]["message"]["metadata"][EXTENSION_URI][
        "substate"] == "unknown"
    outage_fake.observation_error = False
    recovered = outage_adapter.bind(outage_store, outage_task["id"])
    assert recovered["binding"]["state"] == "bound" and outage_fake.create_calls == 1
    outage_fake.observation_error = True
    outage_adapter.sync(outage_store, outage_task["id"])
    remapped_adapter = HermesTaskBackend(
        outage_fake, board_resolver=lambda _ref: "renamed-board")
    outage_fake.observation_error = False
    remapped = remapped_adapter.bind(outage_store, outage_task["id"])
    assert remapped["binding"]["state"] == "bound"
    assert remapped["binding"]["native_ref"].startswith("kanban://one-creator/")
    assert outage_fake.create_calls == 1

    # Once native identity exists, disappearance fails closed and never creates a replacement.
    missing_fake = FakeKanban()
    missing_store = _new_store(root, "missing-native")
    missing_task = missing_store.create(
        "founder", _message("p6-missing-native"), _metadata("Missing native Card"))
    missing_adapter = HermesTaskBackend(
        missing_fake, board_resolver=lambda _ref: "one-creator")
    missing_adapter.bind(missing_store, missing_task["id"])
    missing_fake.cards.clear()
    missing = missing_adapter.sync(missing_store, missing_task["id"])
    assert missing["binding"]["state"] == "failed"
    assert missing["task"]["status"]["message"]["metadata"][EXTENSION_URI][
        "holder"]["kind"] == "unknown"
    missing_revision = missing["task"]["revision"]
    retried_missing = missing_adapter.bind(missing_store, missing_task["id"])
    assert retried_missing["binding"]["state"] == "failed"
    assert retried_missing["task"]["revision"] == missing_revision
    assert missing_fake.create_calls == 1 and not missing_fake.cards

    # Lookup outage: no blind create, binding becomes unknown.
    lookup_fake = FakeKanban()
    lookup_fake.lookup_error = True
    lookup_store = _new_store(root, "lookup")
    lookup_task = lookup_store.create("founder", _message("p6-lookup"), _metadata("Lookup outage"))
    lookup_result = HermesTaskBackend(
        lookup_fake, board_resolver=lambda _ref: "one-creator").bind(lookup_store, lookup_task["id"])
    assert lookup_result["binding"]["state"] == "unknown"
    assert lookup_result["task"]["status"]["message"]["metadata"][EXTENSION_URI][
        "nextAction"]["actor"] == "founder"
    assert lookup_fake.create_calls == 0 and not lookup_fake.cards

    # Explicit native rejection may be retried through failed -> pending -> bound.
    retry_fake = FakeKanban()
    retry_fake.explicit_create_error = "native create rejected"
    retry_store = _new_store(root, "retry")
    retry_task = retry_store.create(
        "founder", _message("p6-retry"), _metadata("Retry native rejection"))
    retry_adapter = HermesTaskBackend(
        retry_fake, board_resolver=lambda _ref: "one-creator")
    rejected = retry_adapter.bind(retry_store, retry_task["id"])
    assert rejected["binding"]["state"] == "failed"
    retry_fake.explicit_create_error = None
    retried = retry_adapter.bind(retry_store, retry_task["id"])
    assert retried["binding"]["state"] == "bound" and retry_fake.create_calls == 2

    # Ambiguous marker: fail closed and never create a third Card.
    duplicate_fake = FakeKanban()
    duplicate_store = _new_store(root, "duplicate")
    duplicate_task = duplicate_store.create(
        "founder", _message("p6-duplicate"), _metadata("Duplicate marker"))
    marker = "oc-task:" + duplicate_task["id"]
    for index in range(2):
        duplicate_fake.cards["dup%d" % index] = {
            "id": "dup%d" % index, "title": "dup", "body": None, "assignee": "cto",
            "status": "ready", "priority": 0, "created_by": marker,
            "run_id": None, "result": None, "idempotency_key": marker,
        }
    duplicate_result = HermesTaskBackend(
        duplicate_fake, board_resolver=lambda _ref: "one-creator").bind(
            duplicate_store, duplicate_task["id"])
    assert duplicate_result["binding"]["state"] == "unknown"
    assert duplicate_fake.create_calls == 0 and len(duplicate_fake.cards) == 2

    # Two Brain writers serialize marker lookup/create through Task Store.
    concurrent_fake = FakeKanban()
    concurrent_store = _new_store(root, "concurrent")
    concurrent_task = concurrent_store.create(
        "founder", _message("p6-concurrent"), _metadata("Concurrent binding"))
    concurrent_adapter = HermesTaskBackend(
        concurrent_fake, board_resolver=lambda _ref: "one-creator")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        bindings = list(executor.map(
            lambda _index: concurrent_adapter.bind(concurrent_store, concurrent_task["id"]),
            range(2)))
    assert concurrent_fake.create_calls == 1 and len(concurrent_fake.cards) == 1
    assert all(result["binding"]["state"] == "bound" for result in bindings)

    # Brain dependencies gate native queue admission; reconcile can bind after completion.
    dependency_fake = FakeKanban()
    dependency_store = _new_store(root, "dependency")
    parent = dependency_store.create(
        "founder", _message("p6-parent"), _direct_metadata())
    child_metadata = copy.deepcopy(_metadata("Dependent Hermes Task"))
    child_metadata[EXTENSION_URI]["dependencyTaskRefs"] = ["task://" + parent["id"]]
    child = dependency_store.create(
        "founder", _message("p6-child"), child_metadata)
    dependency_adapter = HermesTaskBackend(
        dependency_fake, board_resolver=lambda _ref: "one-creator")
    waiting = dependency_adapter.bind(dependency_store, child["id"])
    assert waiting["binding"]["state"] == "pending" and dependency_fake.create_calls == 0
    parent_message = dependency_store.make_status_message(
        parent["id"], "Dependency completed.", "none", None, "unknown", None)
    dependency_store.transition(
        parent["id"], "TASK_STATE_COMPLETED", parent["revision"], parent_message)
    ready_to_bind = dependency_store.get(child["id"])
    assert ready_to_bind["status"]["message"]["metadata"][EXTENSION_URI][
        "substate"] == "waiting-backend"
    released = dependency_adapter.bind(dependency_store, child["id"])
    assert released["binding"]["state"] == "bound" and dependency_fake.create_calls == 1

    resolver_store = _new_store(root, "resolver")
    resolver_task = resolver_store.create(
        "founder", _message("p6-resolver"), _metadata("Missing board mapping"))
    resolver_result = HermesTaskBackend(
        FakeKanban(), board_resolver=lambda _ref: (_ for _ in ()).throw(
            RuntimeError("mapping unavailable"))).bind(resolver_store, resolver_task["id"])
    assert resolver_result["binding"]["state"] == "unknown"

    # Housekeeping cannot submit without opt-in; detached Tasks are healthy skips.
    reconcile_fake = FakeKanban()
    reconcile_store = _new_store(root, "reconcile")
    reconcile_task = reconcile_store.create(
        "founder", _message("p6-reconcile"), _metadata("Reconcile gate"))
    reconcile_adapter = HermesTaskBackend(
        reconcile_fake, board_resolver=lambda _ref: "one-creator")
    disabled = reconcile(
        reconcile_store, AuthoritySnapshot(), reconcile_adapter, enabled_backend_refs=[],
        receipt_sync=lambda **_kwargs: {"scanned": 0, "appended": 0, "deduped": 0})
    assert disabled["enabled"] is False and reconcile_fake.create_calls == 0
    enabled = reconcile(
        reconcile_store, AuthoritySnapshot(), reconcile_adapter,
        enabled_backend_refs=[BACKEND_REF],
        receipt_sync=lambda **_kwargs: {"scanned": 0, "appended": 0, "deduped": 0})
    assert enabled["ok"] and enabled["synced"] == 1 and reconcile_fake.create_calls == 1
    detached_task = reconcile_store.create(
        "founder", _message("p6-reconcile-detached"), _metadata("Detached skip"))
    reconcile_store.cancel(detached_task["id"], "principal://founder")
    detached_binding = reconcile_store.get_binding(detached_task["id"], BACKEND_REF)
    reconcile_store.update_binding(
        detached_task["id"], BACKEND_REF, "detached", detached_binding["revision"])
    classified = reconcile(
        reconcile_store, AuthoritySnapshot(), reconcile_adapter,
        enabled_backend_refs=[BACKEND_REF],
        receipt_sync=lambda **_kwargs: {"scanned": 0, "appended": 0, "deduped": 0})
    assert classified["ok"] and classified["skipped"] == 1
    assert reconcile_store.get(reconcile_task["id"])["id"] == reconcile_task["id"]

    # Legacy projection excludes OC-managed cards and keeps unknown objective explicit.
    fake.cards["legacy1"] = {
        "id": "legacy1", "title": "Old Card", "body": None, "assignee": "dev",
        "status": "blocked", "priority": 0, "created_by": "human",
        "run_id": None, "result": None, "idempotency_key": None,
    }
    legacy = adapter.legacy_tasks("one-creator", "project://one-creator")
    assert len(legacy) == 1 and legacy[0]["id"].startswith("legacy:hermes:")
    assert "Unknown:" in legacy[0]["metadata"][EXTENSION_URI]["objective"]
    assert contract_api.validate_task_document(legacy[0]) == []

    # Runtime integration: policy-gated send binds automatically; backend Tasks cannot direct-claim.
    runtime_fake = FakeKanban()
    runtime_store = _new_store(root, "runtime")
    authority = AuthoritySnapshot()
    founder_scope = TaskScope(
        principal="founder", role="cockpit", effective_agent_ref=None,
        capabilities=frozenset({policy.DELEGATE, policy.ORCHESTRATE}),
        visible_project_refs=frozenset({"project://one-creator"}),
        writable_project_refs=frozenset({"project://one-creator"}),
        delegate_agent_refs=frozenset(authority.agents),
        coordinator_agent_refs=frozenset({"agent://hermes"}),
        allowed_backend_refs=frozenset({BACKEND_REF}),
        allowed_surface_refs=frozenset(authority.surfaces), cockpit=True)
    runtime_adapter = HermesTaskBackend(
        runtime_fake, board_resolver=lambda _ref: "one-creator")
    runtime = TaskRuntime(
        founder_scope, runtime_store, authority,
        backend_adapters={BACKEND_REF: runtime_adapter})
    pending_metadata = _metadata("Read must not submit")
    pending_task = runtime_store.create(
        "founder", _message("p6-read-only"), pending_metadata)
    read_only_scope = TaskScope(
        principal="hermes", role="hermes", effective_agent_ref="agent://hermes",
        capabilities=frozenset({policy.CREATE_SELF, policy.DELEGATE, policy.ORCHESTRATE}),
        visible_project_refs=frozenset({"project://one-creator"}),
        writable_project_refs=frozenset({"project://one-creator"}),
        delegate_agent_refs=frozenset(authority.agents),
        coordinator_agent_refs=frozenset({"agent://hermes"}),
        allowed_backend_refs=frozenset(),
        allowed_surface_refs=frozenset(authority.surfaces), cockpit=False)
    read_only_runtime = TaskRuntime(
        read_only_scope, runtime_store, authority,
        backend_adapters={BACKEND_REF: runtime_adapter})
    before_read = runtime_fake.create_calls
    assert read_only_runtime.get(pending_task["id"])["id"] == pending_task["id"]
    assert runtime_fake.create_calls == before_read
    try:
        read_only_runtime.cancel(pending_task["id"])
        raise AssertionError("disabled backend scope must not cancel native work")
    except NotAllowed:
        pass
    cancel_pending = runtime_store.create(
        "founder", _message("p6-cancel-pending"), _metadata("Cancel before submission"))
    before_pending_cancel = runtime_fake.create_calls
    canceled_pending = runtime.cancel(cancel_pending["id"])
    assert canceled_pending["task"]["status"]["state"] == "TASK_STATE_CANCELED"
    assert runtime_fake.create_calls == before_pending_cancel
    assert runtime_store.get_binding(
        cancel_pending["id"], BACKEND_REF)["state"] == "detached"
    runtime_task = runtime.send(
        _message("p6-runtime"),
        {"tracking": "required", "executionMode": "orchestrated",
         "targetAgentRef": "agent://hermes"},
        _metadata("Runtime-bound Hermes Task")[EXTENSION_URI],
    )["task"]
    assert runtime_store.get_binding(runtime_task["id"], BACKEND_REF)["state"] == "bound"
    runtime_revision = runtime_task["revision"]
    assert runtime.get(runtime_task["id"])["revision"] == runtime_revision

    hermes_scope = TaskScope(
        principal="hermes", role="hermes", effective_agent_ref="agent://hermes",
        capabilities=frozenset({policy.CREATE_SELF, policy.DELEGATE, policy.ORCHESTRATE}),
        visible_project_refs=frozenset({"project://one-creator"}),
        writable_project_refs=frozenset({"project://one-creator"}),
        delegate_agent_refs=frozenset(authority.agents),
        coordinator_agent_refs=frozenset({"agent://hermes"}),
        allowed_backend_refs=frozenset({BACKEND_REF}),
        allowed_surface_refs=frozenset(authority.surfaces), cockpit=False,
        effective_hand_ref="hand://hermes-core")
    hermes_runtime = TaskRuntime(
        hermes_scope, runtime_store, authority,
        backend_adapters={BACKEND_REF: runtime_adapter})
    try:
        hermes_runtime.claim(
            runtime_task["id"], "hand://hermes-core", runtime_task["revision"])
        raise AssertionError("backend Task must not create a direct TaskAttempt")
    except NotAllowed:
        pass
    canceled = runtime.cancel(runtime_task["id"], expected_revision=runtime_task["revision"])
    assert canceled["task"]["status"]["state"] == "TASK_STATE_CANCELED"
    assert "binding" not in canceled

    # Cancel through an unknown binding still archives the authoritative native Card first.
    cancel_fake = FakeKanban()
    cancel_store = _new_store(root, "cancel-unknown")
    cancel_task = cancel_store.create(
        "founder", _message("p6-cancel-unknown"), _metadata("Cancel unknown binding"))
    cancel_adapter = HermesTaskBackend(
        cancel_fake, board_resolver=lambda _ref: "one-creator")
    cancel_adapter.bind(cancel_store, cancel_task["id"])
    cancel_fake.observation_error = True
    cancel_adapter.sync(cancel_store, cancel_task["id"])
    cancel_fake.observation_error = False
    canceled_unknown = cancel_adapter.cancel(
        cancel_store, cancel_task["id"], expected_revision=cancel_store.get(cancel_task["id"])["revision"])
    cancel_card = next(iter(cancel_fake.cards.values()))
    assert cancel_card["status"] == "archived"
    assert canceled_unknown["task"]["status"]["state"] == "TASK_STATE_CANCELED"

    print("PASS P6 Hermes binding recovery/status/attempt/legacy projection")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
