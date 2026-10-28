"""Contract checks for the thin Task-to-Omnigent Session relationship."""

from __future__ import annotations

from hands.control.domain import RuntimeSessionUsageView, RuntimeSessionView
from hands.task_sessions import TaskSessionActor, TaskSessionApplication
from oc_app.modules.work.policies import task_execution_descriptor


def session(ref: str, *, agent_ref: str = "agent-1") -> RuntimeSessionView:
    return RuntimeSessionView(
        provider="omnigent", ref=ref, title="Task", status="idle",
        agent_ref=agent_ref, agent_name="worker", harness="codex",
        host_ref="host-1", runner_ref=None, runner_online=None,
        host_online=True, archived=False, parent_ref=None, root_ref=None,
        provider_project_ref=None, pending_elicitations=0,
        created_at=1, updated_at=1, observed_at="2026-08-30T00:00:00Z",
    )


class Work:
    def __init__(self) -> None:
        self.status = "ready"
        self.prepared = 0
        self.dag_role = "task"

    def get_task(self, project, task_id):
        return {
            "id": str(task_id), "ref": f"kanban://{project}/_work/{task_id}",
            "title": "Implement", "description": "Make it work",
            "status": self.status, "dependencies": ["1"], "revision": "7",
            "execution": {"mode": "automatic", "hand": "codex"},
            "context_ref": f"project://{project}/work/tasks/{task_id}/context",
            "dag": {
                "role": self.dag_role,
                "root_id": str(task_id) if self.dag_role == "root" else "9",
                "root_ids": [str(task_id) if self.dag_role == "root" else "9"],
            },
        }

    def task_execution(self, project, task_id):
        return task_execution_descriptor(self.get_task(project, task_id))

    def prepare_context(self, project, task_id):
        self.prepared += 1
        return {
            "task_ref": f"kanban://{project}/_work/{task_id}",
            "context_ref": f"project://{project}/work/tasks/{task_id}/context",
            "inherited_ref": f"project://{project}/work/tasks/{task_id}/context/inherited.md",
            "dependencies": 1, "sources": [],
        }


class Provider:
    name = "omnigent"

    def __init__(self) -> None:
        self.created = 0
        self.last_intent = None
        self.sessions = {"existing": session("existing")}
        self.intent = {}
        self.deliveries = {}
        self.responses = set()
        self.failures = set()
        self.unmarked_state = "absent"

    def find_session_by_intent(self, digest):
        return self.intent.get(digest)

    def create_session(self, intent, digest):
        self.created += 1
        self.last_intent = intent
        value = session(f"created-{self.created}", agent_ref=intent.provider_agent_ref)
        self.sessions[value.ref] = value
        self.intent[digest] = value
        return value

    def ensure_initial_message(self, session_ref, message, delivery_key):
        if delivery_key in self.deliveries:
            return False
        self.deliveries[delivery_key] = (session_ref, message)
        return True

    def ensure_message(self, session_ref, message, delivery_key, *, reconcile_unmarked=False):
        current = self.deliveries.get(delivery_key)
        if current is None:
            self.deliveries[delivery_key] = (session_ref, message)
            return "posted"
        return "pending"

    def message_state(self, session_ref, delivery_key):
        current = self.deliveries.get(delivery_key)
        if current is None:
            return "absent"
        assert current[0] == session_ref
        if delivery_key in self.responses:
            return "responded"
        return "failed" if delivery_key in self.failures else "pending"

    def message_states(self, session_ref, delivery_keys):
        return {key: self.message_state(session_ref, key) for key in delivery_keys}

    def latest_turn_state(self, session_ref):
        return self.unmarked_state

    def get_session(self, ref):
        return self.sessions[ref]

    def get_session_usage(self, ref):
        return RuntimeSessionUsageView(
            provider=self.name, session_ref=ref, input_tokens=10,
            output_tokens=2, total_tokens=12, cache_read_input_tokens=None,
            cache_creation_input_tokens=None, total_cost_usd=0.01,
            reported_models=1, observed_at="2026-08-30T00:00:00Z",
        )

    def list_sessions(self, query):
        return list(self.sessions.values())[:query.limit], None


class Repository:
    def __init__(self) -> None:
        self.rows = {}

    def get(self, binding_id):
        return self.rows.get(binding_id)

    def by_key(self, project, task_id, idempotency_key):
        return next((row for row in self.rows.values()
                     if (row.project, row.task_id, row.idempotency_key)
                     == (project, task_id, idempotency_key)), None)

    def by_session(self, provider, session_ref):
        return next((row for row in self.rows.values()
                     if (row.provider, row.provider_session_ref) == (provider, session_ref)
                     and row.released_at is None), None)

    def list(self, project, task_id, *, include_released=False, limit=100):
        return [row for row in self.rows.values()
                if row.project == project and row.task_id == task_id
                and (include_released or row.released_at is None)][:limit]

    def put(self, binding):
        self.rows[binding.binding_id] = binding

    def release(self, binding, released_at, expected_revision=None):
        assert expected_revision is None or expected_revision == binding.revision
        value = binding.model_copy(update={
            "released_at": released_at, "revision": binding.revision + 1,
        })
        self.rows[value.binding_id] = value
        return value

    def activate(self, binding, *, policy, activated_at, expected_revision=None):
        assert expected_revision is None or expected_revision == binding.revision
        value = binding.model_copy(update={
            "collaboration_state": "active", "collaboration_policy": policy,
            "activated_at": activated_at, "revision": binding.revision + 1,
        })
        self.rows[value.binding_id] = value
        return value


def check() -> None:
    work, provider, repository = Work(), Provider(), Repository()
    actor = TaskSessionActor(
        "alice", allowed_projects=("demo",),
        permissions=frozenset({"runtime.workbench"}),
    )
    app = TaskSessionApplication(
        work, provider, repository, actor=lambda: actor,
        clock=lambda: "2026-08-30T00:00:00Z",
        session_owner=lambda current, live: current.principal_id == "alice",
    )
    started = app.start("demo", "2", "start-2", provider_agent_ref="agent-1")
    binding_id = started["binding"]["binding_id"]
    assert started["deduped"] is False and provider.created == 1
    assert started["context"]["dependencies"] == 1 and work.prepared == 1
    assert "Context: project://demo/work/tasks/2/context" in provider.last_intent.initial_message
    assert "ref `work/task-execution`" in provider.last_intent.initial_message
    assert len(provider.deliveries) == 1
    repeated = app.start("demo", "2", "start-2")
    assert repeated["deduped"] is True and provider.created == 1
    assert len(provider.deliveries) == 1
    assert app.list("demo", "2")["count"] == 1
    joined = app.get(binding_id)
    assert joined["session"]["ref"] == "created-1"
    assert joined["usage"]["total_tokens"] == 12
    assert app.release(binding_id)["binding"]["released_at"] is not None
    assert app.list("demo", "2")["count"] == 0

    attached = app.attach("demo", "2", "existing", "attach")
    assert attached["binding"]["provider_session_ref"] == "existing"
    assert attached["binding"]["collaboration_state"] == "pending"
    activated = app.activate(
        attached["binding"]["binding_id"],
        expected_revision=attached["binding"]["revision"],
    )
    assert activated["binding"]["collaboration_state"] == "active"
    assert activated["binding"]["collaboration_policy"] == {
        "policy_id": "oc.hands.task-session-collaboration", "version": 2,
        "task_ref": "kanban://demo/_work/2", "task_revision": "7",
        "context_ref": "project://demo/work/tasks/2/context",
        "inherited_ref": "project://demo/work/tasks/2/context/inherited.md",
        "execution_ref": "work/task-execution",
        "publication_ref": "work/task-execution/task-result",
        "execution": {
            "schema_version": "oc.task-execution-descriptor/1",
            "policy_id": "oc.work.task-collaboration", "version": 2,
            "task_ref": "kanban://demo/_work/2", "task_revision": "7",
            "context_ref": "project://demo/work/tasks/2/context",
            "dag_role": "task", "root_task_id": "9",
            "execution_ref": "work/task-execution",
            "publication_ref": "work/task-execution/task-result",
        },
        "automatic": False,
    }
    assert app.activate(attached["binding"]["binding_id"])["deduped"] is True

    custom_provider, custom_repository = Provider(), Repository()
    custom_app = TaskSessionApplication(
        work, custom_provider, custom_repository, actor=lambda: actor,
        clock=lambda: "2026-08-30T00:00:00Z",
    )
    custom_app.start("demo", "2", "custom", provider_agent_ref="agent-1",
                     initial_message="Focus on the API contract.")
    assert "ref `work/task-execution`" in custom_provider.last_intent.initial_message
    assert "unattended automatic execution turn" not in custom_provider.last_intent.initial_message
    assert custom_provider.last_intent.initial_message.endswith("Focus on the API contract.")

    automatic_provider, automatic_repository = Provider(), Repository()
    automatic_app = TaskSessionApplication(
        work, automatic_provider, automatic_repository, actor=lambda: actor,
        clock=lambda: "2026-08-30T00:00:00Z",
    )
    automatic_app.start(
        "demo", "2", "automatic", provider_agent_ref="agent-1", origin="automation",
    )
    assert "unattended automatic execution turn" in automatic_provider.last_intent.initial_message
    assert "Task lifecycle completion is platform-owned" in automatic_provider.last_intent.initial_message
    assert "do not call move-task" in automatic_provider.last_intent.initial_message
    assert (
        "do not stop after announcing or describing the next step"
        in automatic_provider.last_intent.initial_message
    )
    automatic_binding = next(iter(automatic_repository.rows.values()))
    assert automatic_binding.collaboration_state == "active"
    assert automatic_binding.collaboration_policy["automatic"] is True
    initial = automatic_app.automatic_delivery_state(automatic_binding.binding_id)
    assert initial["kind"] == "initial" and initial["state"] == "pending"
    continued = automatic_app.continue_automatic(
        automatic_binding.binding_id, "Continue the Task.", "b" * 64,
    )
    assert continued["delivery_state"] == "posted"
    assert automatic_app.continue_automatic(
        automatic_binding.binding_id, "Continue the Task.", "b" * 64,
    )["delivery_state"] == "pending"
    continuation = automatic_app.automatic_delivery_state(
        automatic_binding.binding_id, continuation_keys=("b" * 64,),
    )
    assert continuation["kind"] == "continuation" and continuation["state"] == "pending"
    automatic_provider.failures.add("b" * 64)
    assert automatic_app.automatic_delivery_state(
        automatic_binding.binding_id, continuation_keys=("b" * 64,),
    )["state"] == "failed"
    automatic_provider.failures.clear()
    automatic_provider.responses.add("b" * 64)
    assert automatic_app.automatic_delivery_state(
        automatic_binding.binding_id, continuation_keys=("b" * 64,),
    )["state"] == "responded"
    automatic_provider.deliveries.clear()
    automatic_provider.responses.clear()
    automatic_provider.unmarked_state = "responded"
    transcript = automatic_app.automatic_delivery_state(automatic_binding.binding_id)
    assert transcript["kind"] == "transcript" and transcript["state"] == "responded"

    root_provider, root_repository = Provider(), Repository()
    work.dag_role = "root"
    root_app = TaskSessionApplication(
        work, root_provider, root_repository, actor=lambda: actor,
        clock=lambda: "2026-08-30T00:00:00Z",
    )
    root_app.start("demo", "2", "root", provider_agent_ref="agent-1")
    assert "ref `work/root-task-execution`" in root_provider.last_intent.initial_message
    root_binding = next(iter(root_repository.rows.values()))
    assert root_binding.collaboration_policy["publication_ref"] == (
        "work/root-task-execution/root-task-result"
    )
    assert root_binding.collaboration_policy["execution"]["project_publication_ref"] == (
        "work/root-task-execution/root-task-result/project-knowledge"
    )
    work.dag_role = "task"

    empty_provider, empty_repository = Provider(), Repository()
    empty_app = TaskSessionApplication(
        work, empty_provider, empty_repository,
        actor=lambda: TaskSessionActor(
            "founder", founder=True, allowed_projects=("demo",),
            permissions=frozenset({"runtime.workbench"}),
        ),
        clock=lambda: "2026-08-30T00:00:00Z",
        workspace_resolver=lambda project: {
            "project": project, "machine_ref": "machine://beijing",
            "workspace": "/srv/demo", "revision": 2,
        },
        host_resolver=lambda machine: "host-1" if machine == "machine://beijing" else "",
    )
    empty = empty_app.create_manual(
        "demo", "2", "manual-empty", provider_agent_ref="agent-1",
    )
    assert empty_provider.last_intent.initial_message is None
    assert empty_provider.last_intent.workspace == "/srv/demo"
    assert empty_provider.last_intent.provider_host_ref == "host-1"
    assert empty["binding"]["origin"] == "manual_created"
    assert empty["binding"]["collaboration_state"] == "pending"
    assert empty_provider.last_intent.labels["oc.origin"] == "manual"

    member_manual = app.create_manual(
        "demo", "2", "member-create", provider_agent_ref="agent-1",
        provider_host_ref="host-1", workspace="/srv/demo",
    )
    assert member_manual["binding"]["created_by"] == "alice"

    revoked_app = TaskSessionApplication(
        work, Provider(), Repository(),
        actor=lambda: TaskSessionActor("alice", permissions=frozenset()),
    )
    try:
        revoked_app.list("demo", "2")
    except PermissionError as error:
        assert "permission_required:runtime.workbench" in str(error)
    else:
        raise AssertionError("revoked caller used the runtime workbench")

    foreign = TaskSessionApplication(
        work, provider, Repository(), actor=lambda: actor,
        session_owner=lambda current, live: False,
    )
    try:
        foreign.attach("demo", "2", "existing", "foreign-attach")
    except PermissionError as error:
        assert "current principal" in str(error)
    else:
        raise AssertionError("a foreign unbound Session was attached")
    assert foreign.candidates("demo", "2")["sessions"] == []

    candidates = app.candidates("demo", "2")
    assert candidates["sessions"][0]["ref"] == "existing"
    assert candidates["sessions"][0]["selectable"] is False

    work.status = "done"
    try:
        app.start("demo", "2", "terminal")
    except ValueError as error:
        assert "terminal" in str(error)
    else:
        raise AssertionError("a terminal Task started a Session")

    try:
        app.list("shared-project", "2")
    except PermissionError as error:
        assert "authorized Project scope" in str(error)
    else:
        raise AssertionError("Task Session allowed a non-member Project")


def main() -> int:
    check()
    print("Task Sessions: start, recover, attach, live join, release and authorization pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
