"""Contract checks for the thin Task-to-Omnigent Session relationship."""

from __future__ import annotations

from hands.control.domain import RuntimeSessionUsageView, RuntimeSessionView
from hands.task_sessions import TaskSessionActor, TaskSessionApplication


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

    def get_task(self, project, task_id):
        return {
            "id": str(task_id), "ref": f"kanban://{project}/_work/{task_id}",
            "title": "Implement", "description": "Make it work",
            "status": self.status, "dependencies": ["1"], "revision": "7",
            "execution": {"mode": "automatic", "hand": "codex"},
        }


class Provider:
    name = "omnigent"

    def __init__(self) -> None:
        self.created = 0
        self.last_intent = None
        self.sessions = {"existing": session("existing")}
        self.intent = {}

    def find_session_by_intent(self, digest):
        return self.intent.get(digest)

    def create_session(self, intent, digest):
        self.created += 1
        self.last_intent = intent
        value = session(f"created-{self.created}", agent_ref=intent.provider_agent_ref)
        self.sessions[value.ref] = value
        self.intent[digest] = value
        return value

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


def check() -> None:
    work, provider, repository = Work(), Provider(), Repository()
    actor = TaskSessionActor("alice", allowed_projects=("demo",))
    app = TaskSessionApplication(
        work, provider, repository, actor=lambda: actor,
        clock=lambda: "2026-08-30T00:00:00Z",
    )
    started = app.start("demo", "2", "start-2", provider_agent_ref="agent-1")
    binding_id = started["binding"]["binding_id"]
    assert started["deduped"] is False and provider.created == 1
    assert "Context: kanban://demo/_work/2/context" in provider.last_intent.initial_message
    assert "Open the `work/context` Role" in provider.last_intent.initial_message
    repeated = app.start("demo", "2", "start-2")
    assert repeated["deduped"] is True and provider.created == 1
    assert app.list("demo", "2")["count"] == 1
    joined = app.get(binding_id)
    assert joined["session"]["ref"] == "created-1"
    assert joined["usage"]["total_tokens"] == 12
    assert app.release(binding_id)["binding"]["released_at"] is not None
    assert app.list("demo", "2")["count"] == 0

    try:
        app.attach("demo", "2", "existing", "attach")
    except PermissionError:
        pass
    else:
        raise AssertionError("a member adopted an arbitrary provider Session")

    founder_app = TaskSessionApplication(
        work, provider, repository,
        actor=lambda: TaskSessionActor("founder", founder=True),
        clock=lambda: "2026-08-30T00:00:00Z",
    )
    attached = founder_app.attach("demo", "2", "existing", "attach")
    assert attached["binding"]["provider_session_ref"] == "existing"

    custom_provider, custom_repository = Provider(), Repository()
    custom_app = TaskSessionApplication(
        work, custom_provider, custom_repository, actor=lambda: actor,
        clock=lambda: "2026-08-30T00:00:00Z",
    )
    custom_app.start("demo", "2", "custom", provider_agent_ref="agent-1",
                     initial_message="Focus on the API contract.")
    assert "Open the `work/context` Role" in custom_provider.last_intent.initial_message
    assert custom_provider.last_intent.initial_message.endswith("Focus on the API contract.")

    empty_provider, empty_repository = Provider(), Repository()
    empty_app = TaskSessionApplication(
        work, empty_provider, empty_repository,
        actor=lambda: TaskSessionActor("founder", founder=True),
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
    assert empty_provider.last_intent.labels["oc.origin"] == "manual"

    try:
        app.create_manual("demo", "2", "member-create", provider_agent_ref="agent-1")
    except PermissionError as error:
        assert "delegated" in str(error)
    else:
        raise AssertionError("a member created a workload-owned manual Session")

    candidates = founder_app.candidates("demo", "2")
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
        app.list("secret", "2")
    except PermissionError:
        pass
    else:
        raise AssertionError("Task Session Project authorization was bypassed")


def main() -> int:
    check()
    print("Task Sessions: start, recover, attach, live join, release and authorization pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
