"""Closed HTTP contract mapped directly to Module API operations.

These declarations describe the human-facing protocol. They intentionally
name application facades, not Contexture Tools: Capability and HTTP are two
peer inbound adapters over the same Module APIs.
"""

from __future__ import annotations

from dataclasses import dataclass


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

    @property
    def read_only(self) -> bool:
        return self.method == "GET"


HUMAN_ROUTES = (
    ApiRoute("GET", "/v1/plan", "plan_api", "status"),
    ApiRoute("GET", "/v1/system/external-tools", "external_tools_api", "overview"),
    ApiRoute("GET", "/v1/hands/onboarding", "hands_api", "onboarding"),
    ApiRoute("POST", "/v1/work/tasks", "work_api", "create_task", 201),
    ApiRoute("POST", "/v1/work/tasks/update", "work_api", "update_task"),
    ApiRoute("POST", "/v1/work/tasks/move", "work_api", "move_task"),
    ApiRoute("POST", "/v1/work/dependencies/add", "work_api", "add_dependency"),
    ApiRoute("POST", "/v1/work/dependencies/remove", "work_api", "remove_dependency"),
    ApiRoute("POST", "/v1/work/tasks/archive", "work_api", "archive_task"),
    ApiRoute("POST", "/v1/work/comments", "work_api", "add_comment", 201),
    ApiRoute("GET", "/v1/work/comments", "work_api", "list_comments"),
    ApiRoute("GET", "/v1/work/attempts", "automation_api", "attempts"),
    ApiRoute("GET", "/v1/runtime-center", "runtime_center_api", "runtime_center"),
    ApiRoute("GET", "/v1/reconciliation/overview", "reconciliation_api", "overview"),
    ApiRoute("GET", "/v1/reconciliation/run", "reconciliation_api", "get"),
    ApiRoute("POST", "/v1/reconciliation/request", "reconciliation_api", "request", 201),
    ApiRoute("POST", "/v1/reconciliation/decision", "reconciliation_api", "decide"),
    ApiRoute("POST", "/v1/reconciliation/resume", "reconciliation_api", "resume"),
    ApiRoute("GET", "/v1/reconciliation/bindings", "reconciliation_api", "list_bindings"),
    ApiRoute("POST", "/v1/reconciliation/binding", "reconciliation_api", "put_binding"),
    ApiRoute("POST", "/v1/reconciliation/binding/state", "reconciliation_api", "set_binding_state"),
    ApiRoute("POST", "/v1/reconciliation/binding/trigger", "reconciliation_api", "trigger_binding", 201),
    ApiRoute("POST", "/v1/runtime-session/start", "runtime_center_api", "start_project_session", 201),
    ApiRoute("POST", "/v1/runtime-session/archive", "runtime_center_api", "set_session_archived"),
    ApiRoute("POST", "/v1/runtime-workspace/revoke", "runtime_center_api", "revoke_project_workspace"),
    ApiRoute("GET", "/v1/automation/runner/probe", "runtime_center_api", "probe_runner"),
    ApiRoute("GET", "/v1/automation/project/readiness", "runtime_center_api", "project_automation_readiness"),
    ApiRoute("GET", "/v1/work/task-execution", "task_execution_api", "task_execution"),
    ApiRoute("GET", "/v1/work/execution-progress", "task_execution_api", "execution_progress"),
    ApiRoute("GET", "/v1/work/execution-questions", "task_execution_api", "pending_questions"),
    ApiRoute("POST", "/v1/work/execution-command", "task_execution_api", "send_execution_command"),
    ApiRoute("POST", "/v1/work/execution-question", "task_execution_api", "answer_execution_question"),
    ApiRoute("POST", "/v1/work/execution-stop", "task_execution_api", "stop_execution"),
    ApiRoute("POST", "/v1/work/attempts/takeover", "automation_api", "request_takeover"),
    ApiRoute("POST", "/v1/work/attempts/return", "automation_api", "return_control"),
    ApiRoute("GET", "/v1/automation/runners", "automation_control_api", "list_runners"),
    ApiRoute("GET", "/v1/automation/runner", "automation_control_api", "get_runner"),
    ApiRoute("POST", "/v1/automation/runners", "automation_control_api", "create_runner", 201),
    ApiRoute("POST", "/v1/automation/runners/update", "automation_control_api", "update_runner"),
    ApiRoute("POST", "/v1/automation/runners/drain", "automation_control_api", "drain_runner"),
    ApiRoute("GET", "/v1/automation/projects", "automation_control_api", "list_project_policies"),
    ApiRoute("GET", "/v1/automation/project", "automation_control_api", "get_project_policy"),
    ApiRoute("POST", "/v1/automation/project", "automation_control_api", "set_project_policy"),
    ApiRoute("GET", "/v1/project-workspaces", "project_workspace_api", "list_workspaces"),
    ApiRoute("GET", "/v1/workspaces", "project_workspace_api", "list_workspace_instances"),
    ApiRoute("GET", "/v1/project-workspace", "project_workspace_api", "get_workspace"),
    ApiRoute("POST", "/v1/project-workspace", "project_workspace_api", "set_workspace"),
    ApiRoute("POST", "/v1/project-workspace/select", "project_workspace_api", "select_workspace"),
    ApiRoute("POST", "/v1/project-workspace/confirm", "project_workspace_api", "confirm_workspace"),
    ApiRoute("GET", "/v1/hands/agents", "hands_api", "agents"),
    ApiRoute("GET", "/v1/hands/task-sessions", "task_sessions_api", "list"),
    ApiRoute("GET", "/v1/hands/task-session", "task_sessions_api", "get"),
    ApiRoute("GET", "/v1/hands/task-session-candidates", "task_sessions_api", "candidates"),
    ApiRoute("POST", "/v1/hands/task-sessions/start", "task_sessions_api", "create_manual", 201),
    ApiRoute("POST", "/v1/hands/task-sessions/attach", "task_sessions_api", "attach", 201),
    ApiRoute("POST", "/v1/hands/task-sessions/activate", "task_sessions_api", "activate"),
    ApiRoute("POST", "/v1/hands/task-sessions/release", "task_sessions_api", "release"),
    ApiRoute("GET", "/v1/project-documents/policy", "project_api", "get_document_policy"),
    ApiRoute("POST", "/v1/project-documents/policy", "project_api", "replace_document_policy"),
    ApiRoute("GET", "/v1/project-documents/target", "project_api", "resolve_document_target"),
    ApiRoute("GET", "/v1/project-context/list", "project_api", "list_context"),
    ApiRoute("GET", "/v1/project-context/read", "project_api", "read_context"),
    ApiRoute("GET", "/v1/project-resources/list", "project_api", "list_resources"),
    ApiRoute("GET", "/v1/project-resources/read", "project_api", "read_resource"),
    ApiRoute("GET", "/v1/project-resources/search", "project_api", "search_resources"),
    ApiRoute("POST", "/v1/projects", "project_api", "upsert_project", 201),
    ApiRoute("POST", "/v1/project-resources/write", "project_api", "write_resource"),
    ApiRoute("POST", "/v1/project-resources/upload", "project_api", "upload_resource"),
    ApiRoute("POST", "/v1/project-resources/append", "project_api", "append_resource", 201),
    ApiRoute("POST", "/v1/project-resources/mkdir", "project_api", "mkdir_resource", 201),
    ApiRoute("POST", "/v1/project-resources/move", "project_api", "move_resource"),
    ApiRoute("POST", "/v1/project-resources/trash", "project_api", "trash_resource"),
    ApiRoute("POST", "/v1/project-resources/restore", "project_api", "restore_resource"),
    ApiRoute("POST", "/v1/project-resources/ingest-adr", "project_api", "ingest_resource_adr", 201),
    ApiRoute("GET", "/v1/project-knowledge/promotions", "project_api", "list_knowledge_promotions"),
    ApiRoute("GET", "/v1/project-knowledge/promotion", "project_api", "get_knowledge_promotion"),
    ApiRoute("POST", "/v1/project-knowledge/promotions", "project_api", "propose_knowledge", 201),
    ApiRoute("POST", "/v1/project-knowledge/decision", "project_api", "decide_knowledge_promotion"),
    ApiRoute("POST", "/v1/project-knowledge/receipt", "project_api", "record_knowledge_promotion_receipt"),
    # The installed OC Client fetches the manifest and returns the receipt.
    ApiRoute("GET", "/v1/project-binding", "project_api", "get_binding_manifest", public=True),
    ApiRoute("POST", "/v1/project-binding/receipt", "project_api", "record_binding_receipt",
             public=True),
    ApiRoute("POST", "/v1/receipts", "audit_api", "append", 201, "payload"),
    ApiRoute("GET", "/v1/receipts", "audit_api", "list_receipts"),
    ApiRoute("GET", "/v1/information/events", "information_api", "overview"),
    ApiRoute("GET", "/v1/information/connections", "information_api", "connections"),
    ApiRoute("GET", "/v1/information/event", "information_api", "get_event"),
    ApiRoute("POST", "/v1/information/events", "information_api", "ingest", 201),
    ApiRoute("POST", "/v1/information/process", "information_api", "process", 201),
    ApiRoute("POST", "/v1/information/enrich", "information_api", "enrich"),
    ApiRoute("POST", "/v1/information/triage", "information_api", "record_triage"),
    ApiRoute("POST", "/v1/information/deliver", "information_api", "queue_delivery", 201),
    ApiRoute("POST", "/v1/information/delivery-result", "information_api", "record_delivery"),
    ApiRoute("POST", "/v1/notebook/captures", "notebook_api", "capture", 201),
    ApiRoute("POST", "/v1/team/drafts", "team_api", "create_draft", 201),
    ApiRoute("GET", "/v1/team/drafts", "team_api", "list_drafts"),
    ApiRoute("GET", "/v1/team/draft", "team_api", "get_draft"),
    ApiRoute("POST", "/v1/team/draft-decision", "team_api", "decide_draft"),
    ApiRoute("GET", "/v1/team/ops/providers", "team_ops_api", "list_providers"),
    ApiRoute("GET", "/v1/team/ops/assistant/status", "team_ops_api", "team_assistant_status"),
    ApiRoute("GET", "/v1/team/ops/assistant/session", "team_ops_api", "get_team_assistant_session"),
    ApiRoute("POST", "/v1/team/ops/assistant/turn", "team_ops_api", "start_team_assistant_turn", 201),
    ApiRoute("GET", "/v1/team/ops/assistant/run", "team_ops_api", "get_team_assistant_run"),
    ApiRoute("POST", "/v1/team/ops/assistant/control", "team_ops_api", "control_team_assistant"),
    ApiRoute("GET", "/v1/team/ops/acquisition-sources", "team_ops_api", "acquisition_sources"),
    ApiRoute("GET", "/v1/team/ops/acquisitions", "team_ops_api", "list_acquisitions"),
    ApiRoute("GET", "/v1/team/ops/acquisition", "team_ops_api", "get_acquisition"),
    ApiRoute("POST", "/v1/team/ops/acquisitions", "team_ops_api", "create_acquisition", 201),
    ApiRoute("POST", "/v1/team/ops/acquisitions/start", "team_ops_api", "start_acquisition", 201),
    ApiRoute("POST", "/v1/team/ops/acquisition/control", "team_ops_api", "control_acquisition"),
    ApiRoute("POST", "/v1/team/ops/acquisition/refine", "team_ops_api", "refine_capability_construction"),
    ApiRoute("POST", "/v1/team/ops/acquisition/search", "team_ops_api", "search_capabilities"),
    ApiRoute("POST", "/v1/team/ops/acquisition/import", "team_ops_api", "import_capability"),
    ApiRoute("POST", "/v1/team/ops/acquisition/stage", "team_ops_api", "stage_capability"),
    ApiRoute("POST", "/v1/team/ops/acquisition/check", "team_ops_api", "check_capability"),
    ApiRoute("POST", "/v1/team/ops/acquisition/change", "team_ops_api", "prepare_capability_change", 201),
    ApiRoute("POST", "/v1/team/ops/acquisition/target-validation", "team_ops_api", "record_target_validation", 201),
    ApiRoute("POST", "/v1/team/ops/acquisition/submit", "team_ops_api", "submit_capability_change", 201),
    ApiRoute("POST", "/v1/team/ops/acquisition/close", "team_ops_api", "close_capability_construction"),
    ApiRoute("POST", "/v1/team/ops/acquisition/promote", "team_ops_api", "promote_capability"),
    ApiRoute("GET", "/v1/team/ops/overview", "team_ops_api", "overview"),
    ApiRoute("POST", "/v1/team/ops/tasksets", "team_ops_api", "submit_taskset", 201),
    ApiRoute("GET", "/v1/team/ops/tasksets", "team_ops_api", "list_tasksets"),
    ApiRoute("POST", "/v1/team/ops/runs", "team_ops_api", "run_skill_evolution", 201),
    ApiRoute("GET", "/v1/team/ops/runs", "team_ops_api", "list_runs"),
    ApiRoute("GET", "/v1/team/ops/run", "team_ops_api", "get_run"),
    ApiRoute("POST", "/v1/team/ops/run/promote", "team_ops_api", "promote_run"),
    ApiRoute("GET", "/v1/team/ops/routines", "team_ops_api", "list_routines"),
    ApiRoute("POST", "/v1/team/ops/routines", "team_ops_api", "create_routine", 201),
    ApiRoute("POST", "/v1/team/ops/routine/disable", "team_ops_api", "disable_routine"),
    ApiRoute("POST", "/v1/team/ops/routine/restore", "team_ops_api", "restore_routine"),
    ApiRoute("POST", "/v1/team/ops/routine/run", "team_ops_api", "run_routine_now"),
    ApiRoute("GET", "/v1/resident/manifest", "resident_api", "manifest"),
    ApiRoute("GET", "/v1/resident/providers", "resident_api", "list_providers"),
    ApiRoute("GET", "/v1/resident/provider", "resident_api", "get_provider"),
    ApiRoute("GET", "/v1/resident/automations", "resident_api", "list_automations"),
    ApiRoute("GET", "/v1/resident/automation", "resident_api", "get_automation"),
    ApiRoute("POST", "/v1/resident/automations/validate", "resident_api", "validate_automation", adapter="payload"),
    ApiRoute("POST", "/v1/resident/automations", "resident_api", "create_automation", 201, "payload"),
    ApiRoute("POST", "/v1/resident/automation/update", "resident_api", "update_automation"),
    ApiRoute("POST", "/v1/resident/automation/delete", "resident_api", "delete_automation"),
    ApiRoute("POST", "/v1/resident/automation/pause", "resident_api", "pause_automation"),
    ApiRoute("POST", "/v1/resident/automation/resume", "resident_api", "resume_automation"),
    ApiRoute("GET", "/v1/resident/automation-runs", "resident_api", "list_runs"),
    ApiRoute("GET", "/v1/resident/automation-run", "resident_api", "get_run"),
    ApiRoute("GET", "/v1/resident/automation-run-output", "resident_api", "get_run_output"),
    ApiRoute("POST", "/v1/resident/automation-run/start", "resident_api", "start_run"),
    ApiRoute("GET", "/v1/resident/connections", "resident_api", "list_connections"),
    ApiRoute("GET", "/v1/resident/connection", "resident_api", "get_connection"),
    ApiRoute("GET", "/v1/schedule/list", "schedule_api", "list_schedules"),
    ApiRoute("GET", "/v1/schedule/get", "schedule_api", "get_schedule"),
    ApiRoute("GET", "/v1/schedule/runs", "schedule_api", "schedule_runs"),
    ApiRoute("GET", "/v1/schedule/output", "schedule_api", "schedule_run_output"),
    ApiRoute("POST", "/v1/schedule/create", "schedule_api", "create_schedule", 201),
    ApiRoute("POST", "/v1/schedule/update", "schedule_api", "update_schedule"),
    ApiRoute("POST", "/v1/schedule/delete", "schedule_api", "delete_schedule"),
    ApiRoute("POST", "/v1/schedule/pause", "schedule_api", "pause_schedule"),
    ApiRoute("POST", "/v1/schedule/resume", "schedule_api", "resume_schedule"),
    ApiRoute("POST", "/v1/schedule/run", "schedule_api", "run_schedule_now"),
    ApiRoute("GET", "/v1/storage/health", "storage_health_api", "storage_health"),
    ApiRoute("GET", "/v1/notebook/read", "notebook_api", "read"),
    ApiRoute("GET", "/v1/notebook/list", "notebook_api", "list_metadata"),
    ApiRoute("GET", "/v1/project-intent/read", "project_intent_api", "get_node"),
    ApiRoute("GET", "/v1/project-intent/graph", "project_intent_api", "read_graph"),
    ApiRoute("GET", "/v1/infrastructure/machines/validate", "infrastructure_api", "validate"),
    ApiRoute("GET", "/v1/operations/catalog", "operations_api", "catalog"),
    ApiRoute("GET", "/v1/operations/status", "operations_api", "status"),
    ApiRoute("GET", "/v1/operations/resident-status", "operations_api", "resident_status"),
    ApiRoute("GET", "/v1/operations/validate", "operations_api", "validate"),
)

# Host pairing is cluster lifecycle management, so OC Client may call this
# narrow surface with its client-device credential. It is intentionally not
# part of the general human route set and exposes no Session/terminal/file
# operation. The Client credential carries only ``runtime.infrastructure`` on
# this non-MCP surface; HandsApplication validates the Provider Host plus the
# declared OC Machine before writing the link.
HANDS_CONTROL_ROUTES = (
    ApiRoute("GET", "/v1/hands/agent-adapters", "hands_api", "agent_adapters", public=True),
    ApiRoute("POST", "/v1/hands/host-links", "hands_api", "link_host", public=True),
    ApiRoute("POST", "/v1/workspaces/observe", "project_workspace_api", "observe_workspace",
             public=True),
)

__all__ = ["ApiRoute", "HANDS_CONTROL_ROUTES", "HUMAN_ROUTES"]
