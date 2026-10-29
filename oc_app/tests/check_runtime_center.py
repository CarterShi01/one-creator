"""Runtime Center composes bounded sources and degrades independently."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from threading import Barrier
from unittest.mock import patch

from automation import (
    AutomationAttemptBinding, AutomationControlActor, AutomationControlApplication,
    AutomationRunner, PrefectRuntimeProbe, ProjectAutomationPolicy,
    RuntimeCenterApplication,
)
from automation.control.runtime_center import _harness_capability_refs
from hands.control.domain import (
    RuntimeAgentView, RuntimeCapabilities, RuntimeHarnessView, RuntimeHostLink,
    RuntimeHostView, RuntimeProviderUnauthorized, RuntimeProviderUnavailable,
    RuntimeSessionView,
)
from hands.task_sessions.domain import TaskSessionBinding


NOW = "2026-08-31T00:00:00Z"


class Team:
    @staticmethod
    def hand_descriptors():
        return (SimpleNamespace(name="pi", harnesses=("pi",)),)

    @staticmethod
    def resolve_assignment(project, assignee):
        return {"profile": {"name": assignee, "hand": "pi",
                            "compatible_harnesses": ["pi"]}}

    @staticmethod
    def list_roster():
        return {"roles": [{"name": "pi-operator", "hand": "pi",
                           "project": "*", "description": "Pi operator"}]}

    @staticmethod
    def list_hands():
        return {"hands": [{"name": "pi", "display": "Pi", "harnesses": ["pi"]}]}


class ControlRepository:
    def runners(self):
        return [AutomationRunner(
            runner_ref="beijing-pi", name="Beijing Pi",
            machine_ref="machine://beijing", hand="pi", agent_ref="agent://pi",
            status="enabled", max_concurrency=2, revision=1, created_by="founder",
            updated_by="founder", created_at=NOW, updated_at=NOW,
        )]

    def runner(self, runner_ref):
        return next((row for row in self.runners() if row.runner_ref == runner_ref), None)

    def policies(self):
        return [ProjectAutomationPolicy(
            project="demo", enabled=True, max_concurrency=2,
            default_runner_ref="beijing-pi",
            revision=1, created_by="founder", updated_by="founder",
            created_at=NOW, updated_at=NOW,
        )]

    def policy(self, project):
        return next((row for row in self.policies() if row.project == project), None)


class ProjectWorkspaces:
    def list_workspaces(self):
        return {"count": 1, "workspaces": [{
            "project": "demo", "machine_ref": "machine://beijing",
            "workspace": "/srv/demo", "verification": "confirmed",
            "root_fingerprint": "a" * 64, "revision": 1,
        }]}

    def resolve_confirmed(self, project):
        assert project == "demo"
        return SimpleNamespace(workspace_ref="workspace://demo")

    def get_workspace(self, project):
        assert project == "demo"
        return {"project": project, "configured": True,
                "workspace": self.list_workspaces()["workspaces"][0]}

    def list_workspace_instances(self, *, machine_ref=None, project=None,
                                 cursor=None, limit=50):
        rows = [{
            "workspace_ref": "workspace://demo", "machine_ref": "machine://beijing",
            "workspace": "/srv/demo", "project": "demo", "verification": "bound",
            "lifecycle_state": "active", "availability": "available", "eligible": True,
        }, {
            "workspace_ref": "workspace://alternate", "machine_ref": "machine://beijing",
            "workspace": "/srv/demo-alternate", "project": "demo", "verification": "bound",
            "lifecycle_state": "active", "availability": "available", "eligible": True,
        }]
        return {"count": len(rows), "workspaces": rows, "next_cursor": None}

    def workspace_for_root(self, machine_ref, root_fingerprint):
        if machine_ref == "machine://beijing" and root_fingerprint == "f" * 64:
            return {"workspace_ref": "workspace://" + "a" * 32,
                    "workspace": "/srv/demo", "project": "demo"}
        return None


class HostLinks:
    def host_links(self, owner_ref):
        return [RuntimeHostLink(
            owner_ref=owner_ref, provider_host_ref="host-bj",
            machine_ref="machine://beijing", paired_by=owner_ref,
            created_at=NOW,
        )]

    def host_links_for_machine(self, provider, machine_ref):
        return [RuntimeHostLink(
            owner_ref="principal://founder", provider_host_ref="host-bj",
            machine_ref=machine_ref, paired_by="principal://founder",
            created_at=NOW,
        )]


class SessionRepository:
    def _rows(self):
        return self.active()

    def active(self, projects=None, *, limit=200):
        return [TaskSessionBinding(
            binding_id="tsb_00000000000000000000000000000001",
            project="demo", task_id="2", provider_session_ref="session-1",
            provider_agent_ref="pi", idempotency_key="automatic:1",
            created_by="automation://prefect", created_at=NOW,
            origin="automation", runner_ref="beijing-pi", runner_revision=1,
        )]

    def by_session(self, provider, session_ref):
        return next((row for row in self._rows()
                     if row.provider == provider
                     and row.provider_session_ref == session_ref), None)

    def get(self, binding_id):
        return next((row for row in self._rows() if row.binding_id == binding_id), None)

    def list(self, project, task_id, *, include_released=False, limit=100):
        return [row for row in self._rows()
                if row.project == project and row.task_id == task_id]


class AttemptRepository:
    def _rows(self):
        return self.recent()

    def recent(self, projects=None, *, limit=100):
        return [AutomationAttemptBinding(
            attempt_id="pat_00000000000000000000000000000001",
            project="demo", task_id="2", task_revision="7",
            prefect_flow_run_ref="flow-1",
            task_session_binding_id="tsb_00000000000000000000000000000001",
            idempotency_key="attempt-1", runner_ref="beijing-pi", runner_revision=1,
            project_workspace_revision=1, resolved_machine_ref="machine://beijing",
            resolved_workspace_digest="b" * 64, resolved_agent_ref="pi",
            resolved_hand="pi", resolved_host_ref="host-bj",
            created_at=NOW, updated_at=NOW,
        )]

    def get(self, attempt_id):
        return next((row for row in self._rows() if row.attempt_id == attempt_id), None)

    def list(self, project, task_id, *, limit=100):
        return [row for row in self._rows()
                if row.project == project and row.task_id == task_id]


class Provider:
    name = "omnigent"

    def capabilities(self):
        return RuntimeCapabilities("omnigent", "available", NOW)

    def list_agents(self):
        return [RuntimeAgentView("omnigent", "pi", "Pi HY3", "pi", NOW)]

    def list_hosts(self):
        return [RuntimeHostView(
            "omnigent", "host-bj", "Beijing", "online", True, None, ("pi",), NOW,
            harness_readiness={"pi": True},
        )]

    def get_host(self, ref):
        row = self.list_hosts()[0]
        if row.ref != ref:
            raise KeyError(ref)
        return row

    def list_harnesses(self):
        return [RuntimeHarnessView(
            "omnigent", "pi", "Pi", None, "native", "native", "native",
            "oauth", True, False, NOW,
        )]

    def list_sessions(self, query):
        return ([RuntimeSessionView(
            "omnigent", "session-1", "Implement", "running", "pi", "Pi HY3",
            "pi", "host-bj", "runner-1", True, True, False, None, None, None,
            0, 1, 2, NOW,
        ), RuntimeSessionView(
            provider="omnigent", ref="session-manual", title=None, status="idle",
            # The real bounded Omnigent list omits these Agent-derived fields.
            agent_ref="pi", agent_name=None, harness=None,
            host_ref="host-bj", runner_ref=None, runner_online=None,
            host_online=True, archived=False, parent_ref=None, root_ref=None,
            provider_project_ref=None, pending_elicitations=0,
            created_at=2, updated_at=3, observed_at=NOW,
            workspace_fingerprint="f" * 64,
        )], None)

    def get_session(self, ref):
        return next(row for row in self.list_sessions(None)[0] if row.ref == ref)


class UnavailableProvider(Provider):
    def capabilities(self): raise RuntimeProviderUnavailable("offline")
    def list_agents(self): raise RuntimeProviderUnavailable("offline")
    def list_hosts(self): raise RuntimeProviderUnavailable("offline")
    def list_harnesses(self): raise RuntimeProviderUnavailable("offline")
    def list_sessions(self, query): raise RuntimeProviderUnavailable("offline")


class PartialProvider(Provider):
    def list_sessions(self, query):
        raise RuntimeProviderUnauthorized("least-privilege token")


class ConcurrentProvider(Provider):
    """Every provider read must have started before any one can finish."""

    def __init__(self):
        self.started = Barrier(5, timeout=2)

    def _together(self):
        self.started.wait()

    def capabilities(self): self._together(); return super().capabilities()
    def list_agents(self): self._together(); return super().list_agents()
    def list_hosts(self): self._together(); return super().list_hosts()
    def list_harnesses(self): self._together(); return super().list_harnesses()
    def list_sessions(self, query): self._together(); return super().list_sessions(query)


class ProjectSessionProvider(Provider):
    def __init__(self):
        self.created = 0
        self.by_digest = {}
        self.created_intents = []

    def find_session_by_intent(self, intent_digest):
        return self.by_digest.get(intent_digest)

    def create_session(self, intent, intent_digest):
        self.created += 1
        self.created_intents.append(intent)
        row = replace(
            Provider().list_sessions(None)[0][1], ref=f"project-session-{self.created}",
            title=intent.title, agent_ref=intent.provider_agent_ref,
            host_ref=intent.provider_host_ref,
            workspace_fingerprint=RuntimeSessionView.fingerprint_workspace(intent.workspace),
        )
        self.by_digest[intent_digest] = row
        return row


class CodexProjectSessionProvider(ProjectSessionProvider):
    def list_agents(self):
        return [RuntimeAgentView(
            "omnigent", "codex", "Codex", "codex-native", NOW,
        )]

    def list_hosts(self):
        return [replace(
            super().list_hosts()[0],
            configured_harnesses=("codex-native",),
            harness_readiness={"codex-native": True},
        )]


def application(provider=Provider(), prefect=None, *, session_repository=None,
                attempt_repository=None):
    control = AutomationControlApplication(
        ControlRepository(), actor=lambda: AutomationControlActor(
            "founder", founder=True,
            allowed_projects=("demo",),
            permissions=frozenset({"automation.manage", "runtime.workbench"}),
        ),
        project_exists=lambda project: project == "demo", team=Team(),
        project_workspaces=ProjectWorkspaces(), machine_exists=lambda ref: True,
        clock=lambda: NOW,
    )
    return RuntimeCenterApplication(
        control, ProjectWorkspaces(), HostLinks(), provider,
        session_repository or SessionRepository(),
        attempt_repository or AttemptRepository(),
        prefect_probe=prefect or (lambda: {
            "availability": "available", "observed_at": NOW,
            "deployments": [], "last_scan": None,
        }), clock=lambda: NOW,
        task_getter=lambda project, task_id: {
            "project": project, "id": task_id, "status": "running", "revision": "7",
        },
        progress_getter=lambda ref, **query: {
            "session_ref": ref, "items": [], "next_cursor": None,
        },
        questions_getter=lambda ref: {"session_ref": ref, "elicitations": []},
    )


def check() -> None:
    assert _harness_capability_refs("codex-native") == ("codex-native", "codex")
    assert _harness_capability_refs("native-codex") == ("native-codex", "codex")
    assert _harness_capability_refs("claude-sdk") == ("claude-sdk",)
    prefect_barrier = Barrier(3, timeout=2)
    prefect_paths: list[str] = []
    prefect_probe = PrefectRuntimeProbe(
        "http://prefect.test/api", timeout=2, clock=lambda: NOW,
    )

    def prefect_request(path, body=None):
        prefect_paths.append(path)
        prefect_barrier.wait()
        if path == "/health":
            return True
        if path == "/deployments/filter":
            return [{"id": "deployment-1", "name": "execute-task", "paused": False}]
        return [{"id": "run-1", "state": {"type": "COMPLETED"}}]

    prefect_probe._request = prefect_request
    prefect_result = prefect_probe()
    assert prefect_result["availability"] == "available"
    assert set(prefect_paths) == {
        "/health", "/deployments/filter", "/flow_runs/filter",
    }
    assert prefect_result["last_scan"]["state"] == "completed"

    page = application().runtime_center()
    assert page["partial"] is False
    assert page["summary"]["available_runners"] == 1
    assert page["summary"]["confirmed_workspaces"] == 1
    assert page["summary"]["running_sessions"] == 1
    assert page["projects"][0]["workspace"]["machine_ref"] == "machine://beijing"
    assert page["sessions"][0]["binding"]["task_id"] == "2"
    assert page["sessions"][0]["attempt"]["runner_ref"] == "beijing-pi"
    assert page["sessions"][0]["machine_ref"] == "machine://beijing"
    assert page["sessions"][0]["machine_name"] == "Beijing"
    assert page["sessions"][0]["context"] == {
        "kind": "task", "project": "demo", "task_id": "2", "origin": "automation",
    }
    assert page["sessions"][1]["machine_ref"] == "machine://beijing"
    assert page["sessions"][1]["agent_name"] == "Pi HY3"
    assert page["sessions"][1]["harness"] == "pi"
    assert page["sessions"][1]["binding"] is None
    assert page["sessions"][1]["context"] == {
        "kind": "project", "project": "demo", "task_id": None, "origin": "manual",
    }
    assert page["sessions"][1]["category"] == "resumable"
    assert page["sessions"][1]["workspace_name"] == "demo"

    no_projects = application()
    no_projects.control.actor = lambda: AutomationControlActor(
        "principal://tenant-admin", founder=True, allowed_projects=(),
        permissions=frozenset({"automation.manage", "runtime.workbench"}),
    )
    empty = no_projects.runtime_center()
    assert empty["sessions"] == [] and empty["attempts"] == []
    try:
        no_projects.get_execution_site("session://omnigent/session-1")
    except PermissionError:
        pass
    else:
        raise AssertionError("tenant admin without Project membership read an execution site")

    sites = application().list_execution_sites(project="demo")
    assert sites["schema_version"] == "oc.execution-sites/1"
    assert [site["kind"] for site in sites["sites"]] == [
        "task_automatic", "project_manual",
    ]
    scoped = application().runtime_center(project_filter="demo")
    assert [row["project"] for row in scoped["projects"]] == ["demo"]
    assert sites["sites"][0]["control"]["supported_actions"] == [
        "inspect", "progress", "takeover", "stop",
    ]
    assert application()._supported_actions(
        {"status": "running", "pending_elicitations": 1,
         "runtime_capabilities": {"interrupt": True}},
        {"control_mode": "automation_control", "outcome": "blocked"},
        "waiting_human",
    ) == ("inspect", "progress", "answer", "takeover", "stop")
    assert application()._supported_actions(
        {"status": "running", "pending_elicitations": 0},
        {"control_mode": "human_control", "outcome": "blocked"},
        "failed",
    ) == ("inspect", "progress", "stop")
    assert application()._supported_actions(
        {"status": "stopped", "pending_elicitations": 0},
        {"control_mode": "human_control", "outcome": "blocked"},
        "failed",
    ) == ("inspect", "progress", "retry", "archive")
    assert application()._supported_actions(
        {"status": "idle", "pending_elicitations": 0, "harness": "codex-native"},
        None, "resumable",
    ) == ("inspect", "progress", "set_mode", "send", "stop", "archive")
    automatic_site = application().get_execution_site(
        "session://omnigent/session-1",
    )
    assert automatic_site["kind"] == "task_automatic"
    assert automatic_site["context"]["task_ref"] == "kanban://demo/_work/2"
    assert automatic_site["context"]["task_revision"] == "7"
    assert automatic_site["control"]["mode"] == "automation_control"
    manual_site = application().get_execution_site(
        "session://omnigent/session-manual",
    )
    assert manual_site["kind"] == "project_manual"
    assert manual_site["context"]["project_ref"] == "project://demo"
    progress = application().get_execution_progress(
        "session://omnigent/session-1", limit=10,
    )
    assert progress["site"]["site_ref"] == "session://omnigent/session-1"
    assert progress["progress"]["session_ref"] == "session-1"
    partial_progress_app = application()
    partial_progress_app.questions_getter = lambda ref: (_ for _ in ()).throw(
        RuntimeProviderUnavailable("offline")
    )
    partial_progress = partial_progress_app.get_execution_progress(
        "session://omnigent/session-1",
    )
    assert partial_progress["partial"] is True
    assert partial_progress["progress"]["session_ref"] == "session-1"
    assert partial_progress["questions"]["availability"] == "unavailable"

    work_partial_app = application()
    work_partial_app.task_getter = lambda project, task_id: (_ for _ in ()).throw(
        RuntimeError("Kanboard down")
    )
    work_partial = work_partial_app.get_execution_site(
        "session://omnigent/session-1",
    )
    assert work_partial["sources"]["work"]["availability"] == "unavailable"
    assert work_partial["context"]["task_revision"] is None
    degraded = application(UnavailableProvider()).runtime_center()
    assert degraded["partial"] is True
    assert degraded["sources"]["omnigent"]["availability"] == "unavailable"
    assert degraded["projects"][0]["project"] == "demo"

    partial = application(PartialProvider()).runtime_center()
    assert partial["partial"] is True
    assert partial["sources"]["omnigent"]["availability"] == "partial"
    assert partial["sources"]["omnigent"]["resources"]["sessions"] == "unauthorized"
    assert partial["resources"]["agents"][0]["ref"] == "pi"
    assert partial["resources"]["hosts"][0]["ref"] == "host-bj"
    assert partial["sessions"] == []

    concurrent = application(ConcurrentProvider()).runtime_center()
    assert concurrent["sources"]["omnigent"]["availability"] == "available"

    # Retry history remains inspectable without making an old failed Session
    # look like current work after a newer Attempt has completed the Task.
    current_binding = SessionRepository().active()[0].model_copy(update={
        "binding_id": "tsb_00000000000000000000000000000002",
        "provider_session_ref": "session-current",
    })
    old_binding = SessionRepository().active()[0].model_copy(update={
        "binding_id": "tsb_00000000000000000000000000000003",
        "provider_session_ref": "session-old",
    })
    current_attempt = AttemptRepository().recent()[0].model_copy(update={
        "attempt_id": "pat_00000000000000000000000000000002",
        "task_session_binding_id": current_binding.binding_id,
        "outcome": "succeeded", "created_at": "2026-08-31T00:02:00Z",
    })
    old_attempt = AttemptRepository().recent()[0].model_copy(update={
        "attempt_id": "pat_00000000000000000000000000000003",
        "task_session_binding_id": old_binding.binding_id,
        "outcome": "blocked", "outcome_reason": "old failure",
        "created_at": "2026-08-31T00:01:00Z",
    })

    class HistorySessions:
        def active(self, projects=None, *, limit=200):
            return [current_binding, old_binding]

    class HistoryAttempts:
        def recent(self, projects=None, *, limit=100):
            return [current_attempt, old_attempt]

    class HistoryProvider(Provider):
        def list_sessions(self, query):
            base = Provider().list_sessions(query)[0][0]
            return ([
                # Business success remains final even if the Provider later
                # reports a terminal transport status for the old Session.
                replace(base, ref="session-current", status="failed", updated_at=4),
                replace(base, ref="session-old", status="failed", updated_at=3),
            ], None)

    history = application(
        HistoryProvider(), session_repository=HistorySessions(),
        attempt_repository=HistoryAttempts(),
    ).runtime_center()
    assert [row["category"] for row in history["sessions"]] == [
        "completed", "completed",
    ]
    assert history["sessions"][1]["attempt"]["outcome"] == "blocked"
    assert history["summary"]["failed"] == 0
    assert [row["attempt_id"] for row in history["attempts"]] == [
        current_attempt.attempt_id,
    ]

    class CurrentOnlyProvider(HistoryProvider):
        def list_sessions(self, query):
            sessions, cursor = super().list_sessions(query)
            return ([sessions[0]], cursor)

    paged_history = application(
        CurrentOnlyProvider(), session_repository=HistorySessions(),
        attempt_repository=HistoryAttempts(),
    ).runtime_center()
    assert paged_history["summary"]["failed"] == 0
    assert [row["attempt_id"] for row in paged_history["attempts"]] == [
        current_attempt.attempt_id,
    ]

    member = application()
    member.control.actor = lambda: AutomationControlActor(
        "principal://member", founder=False, allowed_projects=("demo",),
        permissions=frozenset({"automation.manage", "runtime.workbench"}),
    )
    assert member.probe_runner("beijing-pi")["ready"]
    readiness = member.project_automation_readiness("demo")
    assert readiness["schema_version"] == "oc.project-automation-readiness/1"
    assert readiness["ready"] is True
    assert readiness["policy"]["workspace"]["machine_ref"] == "machine://beijing"
    assert readiness["runner"]["availability"] == "ready"

    observer = application()
    observer.control.actor = lambda: AutomationControlActor(
        "principal://member", founder=False, allowed_projects=("demo",),
        permissions=frozenset({"runtime.workbench"}),
    )
    observed = observer.list_execution_sites(project="demo")
    assert observed["sites"][0]["kind"] == "task_automatic"

    project_provider = ProjectSessionProvider()
    project_runtime = application(project_provider)
    started = project_runtime.start_project_session(
        "demo", "workspace://alternate", "pi", "founder-start-1",
    )
    assert started["schema_version"] == "oc.project-session-start/1"
    assert started["context"] == {
        "kind": "project", "project": "demo", "task_id": None,
        "workspace_ref": "workspace://alternate", "machine_ref": "machine://beijing",
        "agent_ref": "pi", "model_override": None,
    }
    assert started["session"]["ref"] == "project-session-1"
    assert started["site_ref"] == "session://omnigent/project-session-1"
    assert started["session"]["title"] is None
    assert started["deduped"] is False
    assert project_provider.created_intents[0].title is None
    assert project_provider.created_intents[0].labels["oc.project"] == "demo"
    retried = project_runtime.start_project_session(
        "demo", "workspace://alternate", "pi", "founder-start-1",
    )
    assert retried["session"]["ref"] == "project-session-1"
    assert retried["site_ref"] == "session://omnigent/project-session-1"
    assert retried["deduped"] is True
    assert project_provider.created == 1

    codex_provider = CodexProjectSessionProvider()
    with patch.dict("os.environ", {
        "OC_CODEX_PROJECT_SESSION_MODEL": "gpt-5.6-sol",
    }):
        codex_started = application(codex_provider).start_project_session(
            "demo", "workspace://alternate", "codex", "mobile-codex-1",
        )
    assert codex_provider.created_intents[0].model_override == "gpt-5.6-sol"
    assert codex_started["context"]["model_override"] == "gpt-5.6-sol"

    stale_runtime = application(ProjectSessionProvider())
    stale_runtime.project_workspaces.list_workspace_instances = lambda **query: {
        "count": 1, "next_cursor": None, "workspaces": [{
            "workspace_ref": "workspace://demo", "machine_ref": "machine://beijing",
            "workspace": "/srv/demo", "project": "demo", "verification": "bound",
            "lifecycle_state": "active", "availability": "stale", "eligible": False,
        }],
    }
    try:
        stale_runtime.start_project_session(
            "demo", "workspace://demo", "pi", "stale-1",
        )
    except PermissionError as error:
        assert "recently observed" in str(error)
    else:
        raise AssertionError("stale Workspace started a new Project Session")

    archived_runtime = application(ProjectSessionProvider())
    archived_runtime.project_allows_new_sessions = lambda project: False
    try:
        archived_runtime.start_project_session(
            "demo", "workspace://demo", "pi", "archived-1",
        )
    except PermissionError as error:
        assert "archived" in str(error)
    else:
        raise AssertionError("archived Project started a new Session")


def main() -> int:
    check()
    print("Runtime Center: Workspace/Runner joins and partial failure pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
