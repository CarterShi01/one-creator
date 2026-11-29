"""Closed HTTP contract mapped directly to Module API operations.

These declarations describe the human-facing protocol. They intentionally
name application facades, not Contexture Tools: Capability and HTTP are two
peer inbound adapters over the same Module APIs.
"""

from __future__ import annotations

from dataclasses import dataclass

from contexture.usage import Subjects


@dataclass(frozen=True, slots=True)
class ApiRoute:
    method: str
    path: str
    channel: str
    operation: str
    status: int = 200
    adapter: str = "kwargs"
    #: Reachable through the public machine gateway. The gateway allowlist is
    #: generated from this flag; see ``public_surface.py``.
    public: bool = False
    #: The body fields a write accepts, when its operation also takes
    #: internal parameters a caller must not set (``None``: every public one).
    accepts: tuple[str, ...] | None = None
    #: The path this route is an older name of: same operation, same answer.
    #: For documentation and checks only; routing treats both alike.
    alias_of: str | None = None

    @property
    def read_only(self) -> bool:
        return self.method == "GET"


HUMAN_ROUTES = (
    ApiRoute("GET", "/v1/actions", "actions_api", "list_actions"),
    ApiRoute("GET", "/v1/plan", "plan_api", "status"),
    ApiRoute("GET", "/v1/system/address", "instance_address_api", "status"),
    ApiRoute("POST", "/v1/system/address", "instance_address_api", "change"),
    ApiRoute("GET", "/v1/system/update", "instance_update_api", "status"),
    ApiRoute("POST", "/v1/system/update", "instance_update_api", "request"),
    ApiRoute("POST", "/v1/work/tasks", "work_api", "create_task", 201, accepts=(
        "title", "project", "description", "dependencies", "assignee", "allocation",
        "execution_mode", "acceptance", "required_capabilities", "brief", "spec",
        "idempotency_key", "unattended", "machine", "agent", "affair_root_id",
    )),
    ApiRoute("POST", "/v1/work/tasks/upgrade-profiles", "work_api", "upgrade_task_profiles"),
    ApiRoute("POST", "/v1/work/context-bindings", "work_api", "set_context_bindings"),
    ApiRoute("POST", "/v1/work/tasks/prepare", "work_api", "prepare_task"),
    ApiRoute("GET", "/v1/work/inputs", "work_api", "read_inputs"),
    ApiRoute("GET", "/v1/work/input-candidates", "work_api", "input_candidates"),
    ApiRoute("POST", "/v1/work/tasks/move", "work_api", "move_task"),
    ApiRoute("POST", "/v1/work/dependencies/add", "work_api", "add_dependency"),
    ApiRoute("POST", "/v1/work/dependencies/remove", "work_api", "remove_dependency"),
    ApiRoute("POST", "/v1/work/tasks/archive", "work_api", "archive_task"),
    # 补充说明 (work.add-note): a note on a Task, read back in its progress timeline.
    ApiRoute("POST", "/v1/work/comments", "work_api", "add_comment", 201),
    ApiRoute("GET", "/v1/work/comments", "work_api", "list_comments"),
    ApiRoute("GET", "/v1/work/lease", "work_lease_api", "task_lease"),
    ApiRoute("POST", "/v1/work/lease/control", "work_lease_api", "control_task"),
    ApiRoute("POST", "/v1/work/session/control", "work_lease_api", "control_session"),
    ApiRoute("POST", "/v1/work/lease/answer", "work_lease_api", "answer_question"),
    ApiRoute("GET", "/v1/work/dispatch", "work_lease_api", "dispatch_status"),
    ApiRoute("POST", "/v1/work/dispatch/pause", "work_lease_api", "set_dispatch_pause"),
    ApiRoute("POST", "/v1/work/machines/remove", "work_lease_api", "forget_machine"),
    # The Agent module: sessions and self-description. The channel keeps its
    # old name (``reconciliation_api``). The /v1/reconciliation/* paths stay
    # as aliases while clients still call them.
    ApiRoute("GET", "/v1/agent/overview", "reconciliation_api", "overview"),
    ApiRoute("GET", "/v1/agent/session", "reconciliation_api", "get"),
    ApiRoute("GET", "/v1/agent/sessions", "reconciliation_api", "list_sessions"),
    ApiRoute("GET", "/v1/agent/self", "agent_self_api", "read"),
    ApiRoute("POST", "/v1/agent/sessions", "reconciliation_api", "request", 201),
    ApiRoute("POST", "/v1/agent/session/decision", "reconciliation_api", "decide"),
    ApiRoute("POST", "/v1/agent/session/resume", "reconciliation_api", "resume"),
    ApiRoute("GET", "/v1/reconciliation/overview", "reconciliation_api", "overview",
             alias_of="/v1/agent/overview"),
    ApiRoute("GET", "/v1/reconciliation/run", "reconciliation_api", "get",
             alias_of="/v1/agent/session"),
    ApiRoute("GET", "/v1/reconciliation/sessions", "reconciliation_api", "list_sessions",
             alias_of="/v1/agent/sessions"),
    ApiRoute("POST", "/v1/reconciliation/request", "reconciliation_api", "request", 201,
             alias_of="/v1/agent/sessions"),
    ApiRoute("POST", "/v1/reconciliation/decision", "reconciliation_api", "decide",
             alias_of="/v1/agent/session/decision"),
    ApiRoute("POST", "/v1/reconciliation/resume", "reconciliation_api", "resume",
             alias_of="/v1/agent/session/resume"),
    ApiRoute("GET", "/v1/project-resources/list", "project_api", "list_resources"),
    ApiRoute("GET", "/v1/project-resources/read", "project_api", "read_resource"),
    ApiRoute("GET", "/v1/project-resources/read-version", "project_api", "read_resource_version"),
    ApiRoute("GET", "/v1/project-resources/candidates", "project_api", "context_candidates"),
    ApiRoute("GET", "/v1/project-resources/metadata", "project_api", "read_resource_metadata"),
    ApiRoute("POST", "/v1/project-resources/metadata", "project_api", "update_resource_metadata",
             accepts=("subject_ref", "ref", "expected_revision", "doc_type", "tags", "provenance")),
    ApiRoute("GET", "/v1/project-resources/recovery", "project_api", "resource_recovery_status"),
    ApiRoute("POST", "/v1/project-resources/repair", "project_api", "repair_resource_mutation"),
    ApiRoute("POST", "/v1/project-resources/layout/preview", "project_api", "preview_resource_layout_migration"),
    ApiRoute("POST", "/v1/project-resources/layout/apply", "project_api", "apply_resource_layout_migration"),
    ApiRoute("GET", "/v1/project-resources/search", "project_api", "search_resources"),
    ApiRoute("POST", "/v1/projects/update", "project_api", "revise_project",
             accepts=("slug", "expected_revision", "types")),
    ApiRoute("POST", "/v1/projects/pause", "project_api", "pause_project"),
    ApiRoute("POST", "/v1/projects/resume", "project_api", "resume_project"),
    ApiRoute("POST", "/v1/projects/archive", "project_api", "archive_project"),
    ApiRoute("POST", "/v1/project-resources/write", "project_api", "write_resource"),
    ApiRoute("POST", "/v1/project-resources/upload", "project_api", "upload_resource"),
    ApiRoute("POST", "/v1/project-resources/append", "project_api", "append_resource", 201),
    ApiRoute("POST", "/v1/project-resources/mkdir", "project_api", "mkdir_resource", 201),
    ApiRoute("POST", "/v1/project-resources/move", "project_api", "move_resource"),
    ApiRoute("POST", "/v1/project-resources/trash", "project_api", "trash_resource"),
    ApiRoute("GET", "/v1/project-knowledge/promotions", "project_api", "list_knowledge_promotions"),
    ApiRoute("GET", "/v1/project-knowledge/promotion", "project_api", "get_knowledge_promotion"),
    ApiRoute("POST", "/v1/project-knowledge/decision", "project_api", "decide_knowledge_promotion"),
    ApiRoute("GET", "/v1/receipts", "audit_api", "list_receipts"),
    ApiRoute("GET", "/v1/information/events", "information_api", "overview"),
    ApiRoute("GET", "/v1/information/connections", "information_api", "connections"),
    ApiRoute("GET", "/v1/information/event", "information_api", "get_event"),
    ApiRoute("POST", "/v1/information/events", "information_api", "ingest", 201),
    ApiRoute("POST", "/v1/information/triage", "information_api", "record_triage"),
    ApiRoute("POST", "/v1/information/deliver", "information_api", "queue_delivery", 201),
    ApiRoute("POST", "/v1/information/delivery-result", "information_api", "record_delivery"),
    ApiRoute("POST", "/v1/team/drafts", "team_api", "create_draft", 201, accepts=(
        "kind", "title", "reason", "name", "target_scope", "body", "effect", "project",
    )),
    ApiRoute("GET", "/v1/team/drafts", "team_api", "list_drafts"),
    ApiRoute("GET", "/v1/team/methods", "team_api", "list_methods"),
    ApiRoute("GET", "/v1/team/method", "team_api", "read_method"),
    ApiRoute("GET", "/v1/team/method-candidates", "team_api", "context_candidates"),
    ApiRoute("GET", "/v1/team/draft", "team_api", "get_draft"),
    ApiRoute("POST", "/v1/team/draft-decision", "team_api", "decide_draft"),
    ApiRoute("GET", "/v1/resident/manifest", "resident_api", "manifest"),
    ApiRoute("GET", "/v1/resident/providers", "resident_api", "list_providers"),
    ApiRoute("GET", "/v1/resident/provider", "resident_api", "get_provider"),
    ApiRoute("GET", "/v1/resident/automations", "resident_api", "list_automations"),
    ApiRoute("GET", "/v1/resident/automation", "resident_api", "get_automation"),
    ApiRoute("GET", "/v1/resident/automation-runs", "resident_api", "list_runs"),
    ApiRoute("GET", "/v1/resident/automation-run", "resident_api", "get_run"),
    ApiRoute("GET", "/v1/resident/automation-run-output", "resident_api", "get_run_output"),
    ApiRoute("GET", "/v1/attention", "automation_api", "attention"),
    ApiRoute("GET", "/v1/automation/overview", "automation_api", "overview"),
    ApiRoute("GET", "/v1/automation/messages", "automation_api", "list_messages"),
    ApiRoute("GET", "/v1/automation/message", "automation_api", "get_message"),
    ApiRoute("POST", "/v1/automation/seen", "automation_api", "mark_seen"),
    ApiRoute("POST", "/v1/automation/seat", "automation_api", "set_seat"),
    ApiRoute("POST", "/v1/automation/seat/state", "automation_api", "set_seat_state"),
    ApiRoute("POST", "/v1/automation/seat/remove", "automation_api", "remove_seat"),
    ApiRoute("GET", "/v1/automation/definition", "automation_api", "get_definition"),
    ApiRoute("GET", "/v1/automation/definitions", "automation_api", "list_definitions"),
    ApiRoute("POST", "/v1/automation/definition", "automation_api", "save_definition", 201),
    ApiRoute("POST", "/v1/automation/definition/restore", "automation_api", "restore_definition", 201),
    ApiRoute("POST", "/v1/automation/work/confirm", "automation_api", "confirm_work"),
    ApiRoute("GET", "/v1/automation/task-origin", "automation_api", "task_origin"),
    ApiRoute("POST", "/v1/automation/seat/intent", "automation_api", "set_seat_intent"),
    ApiRoute("GET", "/v1/automation/schedules", "automation_api", "list_schedules"),
    ApiRoute("GET", "/v1/automation/schedule", "automation_api", "get_schedule"),
    ApiRoute("POST", "/v1/automation/schedule", "automation_api", "save_schedule"),
    ApiRoute("POST", "/v1/automation/schedule/state", "automation_api", "set_schedule_state"),
    ApiRoute("POST", "/v1/automation/schedule/remove", "automation_api", "remove_schedule"),
    ApiRoute("POST", "/v1/automation/schedule/run-now", "automation_api", "run_schedule_now"),
    ApiRoute("POST", "/v1/automation/schedule/answer", "automation_api", "answer_schedule"),
    ApiRoute("GET", "/v1/storage/health", "storage_health_api", "storage_health"),
)


# -- usage (Contexture ADR 026) --------------------------------------------------------
#: Which business objects a human write touches, for the usage ledger. Reads are
#: not listed: a person opening an object is reported by the client itself
#: (``POST /v1/usage/views``), and a list read is not a use of every item in it.
_PROJECT_RESOURCE = Subjects(lambda arguments, _result: [arguments.get("subject_ref")]
                             if str(arguments.get("subject_ref") or "").startswith("project://") else [])
_PROJECT = Subjects.template("project://{slug}")
_TASK = Subjects.template("work://task/{task_id}")
ROUTE_SUBJECTS: dict[tuple[str, str], Subjects] = {
    **{("POST", f"/v1/project-resources/{name}"): _PROJECT_RESOURCE
       for name in ("write", "upload", "append", "mkdir", "move", "trash")},
    **{("POST", f"/v1/projects/{name}"): _PROJECT for name in ("update", "pause", "resume", "archive")},
    ("POST", "/v1/work/tasks"): Subjects.template("project://{project}"),
    **{("POST", path): _TASK for path in (
        "/v1/work/tasks/move", "/v1/work/tasks/archive", "/v1/work/tasks/upgrade-profiles", "/v1/work/comments",
        "/v1/work/dependencies/add", "/v1/work/dependencies/remove", "/v1/work/lease/control", "/v1/work/lease/answer")},
    ("POST", "/v1/team/drafts"): Subjects.template("team://role/{name}"),
}

__all__ = ["HUMAN_ROUTES", "ROUTE_SUBJECTS", "ApiRoute"]
