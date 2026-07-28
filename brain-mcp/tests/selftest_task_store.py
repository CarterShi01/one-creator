#!/usr/bin/env python3
"""P3 Task Store regression gate, isolated from real HERMES_HOME."""

import copy
import concurrent.futures
import datetime
import os
import sqlite3
import subprocess
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import task_store as store_module  # noqa: E402
import task_backup  # noqa: E402
from task_errors import Conflict, TaskNotFound, ValidationError  # noqa: E402


URI = store_module.EXTENSION_URI


def _metadata(project_ref="project://one-creator", assigned="agent://dev-codex"):
    return {
        URI: {
            "schemaVersion": 1,
            "title": "Implement the neutral Task Store",
            "objective": "Persist Brain-owned Tasks with deterministic invariants.",
            "projectRef": project_ref,
            "goalRefs": ["goal://task-plane"],
            "successCriteria": ["P3 selftest passes"],
            "constraints": ["Do not write Hermes Kanban"],
            "createdByRef": "principal://founder",
            "assignedAgentRef": assigned,
            "coordinatorRef": None,
            "dependencyTaskRefs": [],
            "execution": {
                "mode": "self",
                "backendRef": None,
                "nativeRefs": [],
            },
        }
    }


def _message(message_id="msg-create-1"):
    return {
        "messageId": message_id,
        "role": "ROLE_USER",
        "parts": [{"text": "Build P3."}],
        "extensions": [URI],
        "referenceTaskIds": [],
    }


def _status(store, task, text="Still working"):
    return store._status_message(
        task["id"], task["contextId"], text, "agent", "agent://dev-codex", "unknown",
        {"actor": "agent", "label": "Continue", "guide": "Keep reporting evidence."})


def _claim(store, task, agent_ref=None, revision=None):
    extension = task["metadata"][URI]
    agent_ref = agent_ref or extension["assignedAgentRef"]
    hand_ref = "hand://hermes-core" if agent_ref == "agent://hermes" else "hand://codex-windows-dev"
    project_slug = extension["projectRef"][len("project://"):]
    return store.claim(
        task["id"], agent_ref, hand_ref, "%s/%s" % (hand_ref, project_slug),
        task["revision"] if revision is None else revision)


class Clock:
    def __init__(self):
        self.current = datetime.datetime(2026, 7, 28, 12, 0, tzinfo=datetime.timezone.utc)

    def __call__(self):
        return self.current.isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def advance(self, seconds):
        self.current += datetime.timedelta(seconds=seconds)


def main():
    root = tempfile.mkdtemp(prefix="oc-task-store-")
    path = os.path.join(root, "tasks.db")
    store = store_module.TaskStore(path)

    created = store.create("founder", _message(), _metadata())
    assert created["id"].startswith("task_")
    assert created["contextId"].startswith("ctx_")
    assert created["status"]["state"] == "TASK_STATE_SUBMITTED"
    assert created["revision"] == 1
    assert created["history"][0]["messageId"] == "msg-create-1"
    assert created["history"][0]["extensions"] == [URI]

    replay = store.create("founder", _message(), _metadata())
    assert replay["id"] == created["id"]
    assert store.get(created["id"])["id"] == created["id"]

    concurrent_message = _message("msg-concurrent-create")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        concurrent_tasks = list(executor.map(
            lambda _: store.create("founder", concurrent_message, _metadata()), range(4)))
    assert len({task["id"] for task in concurrent_tasks}) == 1
    other_principal = store.create("agent-worker", concurrent_message, _metadata())
    assert other_principal["id"] != concurrent_tasks[0]["id"]

    changed = _metadata()
    changed[URI]["objective"] = "Different content"
    try:
        store.create("founder", _message(), changed)
        raise AssertionError("different replay must conflict")
    except Conflict:
        pass

    bad = copy.deepcopy(_message("bad-task-id"))
    bad["taskId"] = "client-chosen"
    try:
        store.create("founder", bad, _metadata())
        raise AssertionError("client taskId must be rejected")
    except ValidationError:
        pass

    connection = store._connect()
    try:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM task_events WHERE task_id=?", (created["id"],)
        ).fetchone()[0] == 1
        assert connection.execute("PRAGMA user_version").fetchone()[0] == store_module.SCHEMA_VERSION
    finally:
        connection.close()

    migration_path = os.path.join(root, "migration-v1.db")
    migration = sqlite3.connect(migration_path)
    try:
        migration.execute(
            "CREATE TABLE task_messages(message_id TEXT NOT NULL,principal TEXT NOT NULL,"
            "task_id TEXT NOT NULL,context_id TEXT NOT NULL,role TEXT NOT NULL,parts TEXT NOT NULL,"
            "metadata TEXT,request_hash TEXT NOT NULL,created_at TEXT NOT NULL,"
            "PRIMARY KEY(principal,message_id))")
        migration.execute("PRAGMA user_version=1")
        migration.commit()
    finally:
        migration.close()
    migrated = store_module.TaskStore(migration_path)
    migrated_connection = migrated._connect()
    try:
        columns = {row[1] for row in migrated_connection.execute("PRAGMA table_info(task_messages)")}
        assert {"extensions", "reference_task_ids"} <= columns
        assert migrated_connection.execute("PRAGMA user_version").fetchone()[0] == 3
    finally:
        migrated_connection.close()

    migration_v2_path = os.path.join(root, "migration-v2.db")
    migration_v2 = sqlite3.connect(migration_v2_path)
    try:
        migration_v2.execute(
            "CREATE TABLE task_attempts(id TEXT PRIMARY KEY,task_id TEXT NOT NULL,"
            "executor_ref TEXT NOT NULL,state TEXT NOT NULL,lease_hash TEXT NOT NULL,"
            "revision INTEGER NOT NULL,started_at TEXT NOT NULL,heartbeat_at TEXT NOT NULL,"
            "ended_at TEXT,outcome TEXT)")
        migration_v2.execute("PRAGMA user_version=2")
        migration_v2.commit()
    finally:
        migration_v2.close()
    migrated_v2 = store_module.TaskStore(migration_v2_path)
    migrated_v2_connection = migrated_v2._connect()
    try:
        attempt_columns = {
            row[1] for row in migrated_v2_connection.execute("PRAGMA table_info(task_attempts)")}
        assert "hand_ref" in attempt_columns
        assert migrated_v2_connection.execute("PRAGMA user_version").fetchone()[0] == 3
    finally:
        migrated_v2_connection.close()

    lifecycle = store.create("founder", _message("msg-lifecycle"), _metadata())
    competing_messages = [
        store._status_message(
            lifecycle["id"], lifecycle["contextId"], "Competing update %d" % index,
            "agent", "agent://dev-codex", "unknown",
            {"actor": "agent", "label": "Continue", "guide": "CAS probe"})
        for index in range(2)
    ]
    def competing_transition(message):
        try:
            store.transition(
                lifecycle["id"], "TASK_STATE_WORKING", 1, message, actor="cas-probe")
            return "won"
        except Conflict:
            return "conflict"

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(competing_transition, competing_messages))
    assert sorted(outcomes) == ["conflict", "won"]
    lifecycle = store.get(lifecycle["id"])
    assert lifecycle["revision"] == 2
    store.cancel(lifecycle["id"], "cas-probe", expected_revision=2)

    lifecycle = store.create("founder", _message("msg-lifecycle-execute"), _metadata())
    claimed = _claim(store, lifecycle)
    assert claimed["task"]["status"]["state"] == "TASK_STATE_WORKING"
    assert claimed["revision"] == 2 and claimed["attemptRevision"] == 1
    assert "leaseToken" in claimed

    heartbeat = store.heartbeat(
        lifecycle["id"], claimed["attemptId"], claimed["leaseToken"],
        claimed["revision"], claimed["attemptRevision"])
    assert heartbeat["attemptRevision"] == 2 and heartbeat["revision"] == 2

    reported = store.report(
        lifecycle["id"], claimed["attemptId"], claimed["leaseToken"], 2, 2,
        "TASK_STATE_WORKING", _status(store, lifecycle))
    assert reported["revision"] == 3 and reported["attemptRevision"] == 3

    artifact = {
        "artifactId": "artifact-1",
        "name": "P3 evidence",
        "parts": [{"url": "repo://one-creator/brain-mcp/native/task/task_store.py"}],
    }
    added = store.add_artifact(
        lifecycle["id"], claimed["attemptId"], claimed["leaseToken"], 3, 3, artifact)
    assert added["revision"] == 4 and added["attemptRevision"] == 4
    assert added["task"]["artifacts"] == [artifact]
    try:
        store.add_artifact(
            lifecycle["id"], claimed["attemptId"], claimed["leaseToken"], 3, 3, artifact)
        raise AssertionError("stale Task revision must conflict")
    except Conflict:
        pass

    completed = store.complete(
        lifecycle["id"], claimed["attemptId"], claimed["leaseToken"], 4, 4)
    assert completed["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    assert completed["task"]["revision"] == 5
    try:
        store.complete(lifecycle["id"], claimed["attemptId"], claimed["leaseToken"], 5, 5)
        raise AssertionError("late completion must conflict")
    except Conflict:
        pass
    try:
        store.transition(
            lifecycle["id"], "TASK_STATE_WORKING", 5,
            store._status_message(lifecycle["id"], lifecycle["contextId"], "Restart", "unknown", None,
                                  "unknown", None))
        raise AssertionError("terminal Task must never restart")
    except Conflict:
        pass

    events = store.events(lifecycle["id"])
    assert [event["seq"] for event in events] == sorted(event["seq"] for event in events)
    assert not any(claimed["leaseToken"] in str(event) for event in events)
    connection = store._connect()
    try:
        attempt = connection.execute(
            "SELECT lease_hash,state,outcome FROM task_attempts WHERE id=?", (claimed["attemptId"],)
        ).fetchone()
        assert attempt["lease_hash"] != claimed["leaseToken"]
        assert attempt["state"] == "closed" and attempt["outcome"] == "TASK_STATE_COMPLETED"
    finally:
        connection.close()

    dependency = store.create("founder", _message("msg-dep"), _metadata())
    child_metadata = _metadata()
    child_metadata[URI]["dependencyTaskRefs"] = ["task://" + dependency["id"]]
    child_metadata[URI]["execution"]["mode"] = "orchestrated"
    child = store.create("founder", _message("msg-child"), child_metadata)
    child_status = child["status"]["message"]["metadata"][URI]
    assert child_status["substate"] == "waiting-dependency"
    try:
        _claim(store, child)
        raise AssertionError("waiting dependency must block claim")
    except Conflict:
        pass
    dependency_claim = _claim(store, dependency)
    store.complete(
        dependency["id"], dependency_claim["attemptId"], dependency_claim["leaseToken"], 2, 1)
    child = store.get(child["id"])
    assert child["status"]["state"] == "TASK_STATE_SUBMITTED"
    assert child["status"]["message"]["metadata"][URI]["substate"] == "queued"
    _claim(store, child)

    failed_dependency = store.create("founder", _message("msg-failed-dep"), _metadata())
    failed_child_metadata = _metadata()
    failed_child_metadata[URI]["dependencyTaskRefs"] = ["task://" + failed_dependency["id"]]
    failed_child_metadata[URI]["execution"]["mode"] = "orchestrated"
    failed_child = store.create("founder", _message("msg-failed-child"), failed_child_metadata)
    failed_claim = _claim(store, failed_dependency)
    store.complete(
        failed_dependency["id"], failed_claim["attemptId"], failed_claim["leaseToken"], 2, 1,
        state="TASK_STATE_FAILED")
    failed_child = store.get(failed_child["id"])
    assert failed_child["status"]["state"] == "TASK_STATE_INPUT_REQUIRED"
    assert failed_child["status"]["message"]["metadata"][URI]["substate"] == "dependency-failed"

    cross_project = _metadata("project://other")
    cross_project[URI]["dependencyTaskRefs"] = ["task://" + dependency["id"]]
    cross_project[URI]["execution"]["mode"] = "orchestrated"
    try:
        store.create("founder", _message("msg-cross-project"), cross_project)
        raise AssertionError("cross-project dependency must be rejected")
    except ValidationError:
        pass

    backend_metadata = _metadata(assigned="agent://hermes")
    backend_metadata[URI]["execution"].update({
        "mode": "orchestrated",
        "backendRef": "infra://hermes-kanban",
        "surfaceRef": "hermes-webui://kanban",
    })
    backend_task = store.create("founder", _message("msg-backend"), backend_metadata)
    binding = store.get_binding(backend_task["id"], "infra://hermes-kanban")
    assert binding["state"] == "pending" and binding["revision"] == 1
    try:
        _claim(store, backend_task, "agent://hermes")
        raise AssertionError("backend Task cannot work before binding is bound")
    except Conflict:
        pass
    bound = store.update_binding(
        backend_task["id"], "infra://hermes-kanban", "bound", 1,
        native_ref="kanban://one-creator/42", cursor="1")
    assert bound["state"] == "bound" and bound["revision"] == 2
    backend_claim = _claim(store, backend_task, "agent://hermes")
    assert backend_claim["task"]["status"]["state"] == "TASK_STATE_WORKING"
    try:
        store.update_binding(backend_task["id"], "infra://hermes-kanban", "bound", 1,
                             native_ref="kanban://one-creator/43")
        raise AssertionError("stale binding revision must conflict")
    except Conflict:
        pass
    try:
        store.update_binding(backend_task["id"], "infra://hermes-kanban", "bound", 2,
                             native_ref="kanban://one-creator/changed")
        raise AssertionError("bound native identity must be immutable")
    except Conflict:
        pass

    second_backend = store.create("founder", _message("msg-backend-2"), backend_metadata)
    try:
        store.update_binding(
            second_backend["id"], "infra://hermes-kanban", "bound", 1,
            native_ref="kanban://one-creator/42")
        raise AssertionError("one native identity cannot bind two Tasks")
    except Conflict:
        pass

    failed_binding = store.create("founder", _message("msg-backend-3"), backend_metadata)
    failed = store.update_binding(
        failed_binding["id"], "infra://hermes-kanban", "failed", 1)
    assert failed["state"] == "failed"
    pending_again = store.update_binding(
        failed_binding["id"], "infra://hermes-kanban", "pending", 2)
    assert pending_again["state"] == "pending"
    detached = store.update_binding(
        failed_binding["id"], "infra://hermes-kanban", "detached", 3)
    assert detached["state"] == "detached"
    try:
        store.update_binding(
            failed_binding["id"], "infra://hermes-kanban", "pending", 4)
        raise AssertionError("detached binding must be terminal")
    except Conflict:
        pass

    context_id = "ctx-shared-parallel"
    store.create("founder", _message("msg-parallel-1"), _metadata(), context_id=context_id)
    store.create("founder", _message("msg-parallel-2"), _metadata(), context_id=context_id)
    page1 = store.list(context_id=context_id, page_size=1)
    page2 = store.list(context_id=context_id, page_size=1, page_token=page1["nextPageToken"])
    assert len(page1["tasks"]) == len(page2["tasks"]) == 1
    assert page1["tasks"][0]["id"] != page2["tasks"][0]["id"]

    clock = Clock()
    expiring = store_module.TaskStore(os.path.join(root, "expiry.db"), clock=clock)
    expiring_task = expiring.create("founder", _message("msg-expiry"), _metadata())
    expiring_claim = _claim(expiring, expiring_task)
    clock.advance(store_module.ATTEMPT_LEASE_TTL_SEC + 1)
    try:
        expiring.heartbeat(
            expiring_task["id"], expiring_claim["attemptId"], expiring_claim["leaseToken"], 2, 1)
        raise AssertionError("expired lease heartbeat must conflict")
    except Conflict:
        pass
    reclaimed = expiring.reclaim_expired()
    assert reclaimed["count"] == 1
    stalled = expiring.get(expiring_task["id"])
    assert stalled["status"]["state"] == "TASK_STATE_WORKING"
    assert stalled["status"]["message"]["metadata"][URI]["substate"] == "stalled"
    replacement = _claim(expiring, stalled)
    assert replacement["attemptId"] != expiring_claim["attemptId"]
    try:
        expiring.complete(
            stalled["id"], expiring_claim["attemptId"], expiring_claim["leaseToken"],
            replacement["revision"], 2)
        raise AssertionError("closed expired attempt must conflict")
    except Conflict:
        pass

    backup_path = os.path.join(root, "backups", "tasks.db")
    assert task_backup.backup_database(path, backup_path) == backup_path
    assert task_backup.doctor(backup_path)["ok"] is True
    direct_doctor = subprocess.run(
        [sys.executable, os.path.join(BRAIN, "native", "task", "task_backup.py"),
         "--doctor", "--database", backup_path],
        capture_output=True, text=True,
    )
    assert direct_doctor.returncode == 0 and "PASS" in direct_doctor.stdout
    restored_path = os.path.join(root, "restored", "tasks.db")
    task_backup.restore_database(backup_path, restored_path)
    restored = store_module.TaskStore(restored_path)
    assert restored.get(lifecycle["id"], include_artifacts=True)["artifacts"] == [artifact]
    corrupt_path = os.path.join(root, "corrupt.db")
    with open(corrupt_path, "wb") as stream:
        stream.write(b"not sqlite")
    assert task_backup.doctor(corrupt_path)["ok"] is False

    cycle_path = os.path.join(root, "cycle.db")
    cycle_store = store_module.TaskStore(cycle_path)
    cycle_a = cycle_store.create("founder", _message("msg-cycle-a"), _metadata())
    cycle_b = cycle_store.create("founder", _message("msg-cycle-b"), _metadata())
    connection = cycle_store._connect()
    try:
        connection.execute(
            "INSERT INTO task_dependencies(task_id,depends_on_task_id) VALUES(?,?)",
            (cycle_a["id"], cycle_b["id"]),
        )
        connection.execute(
            "INSERT INTO task_dependencies(task_id,depends_on_task_id) VALUES(?,?)",
            (cycle_b["id"], cycle_a["id"]),
        )
        connection.commit()
    finally:
        connection.close()
    assert task_backup.doctor(cycle_path)["ok"] is False

    print("PASS neutral Task Store lifecycle/CAS/dependencies/leases/bindings/backup")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
