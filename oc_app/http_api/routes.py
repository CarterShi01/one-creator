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

    @property
    def read_only(self) -> bool:
        return self.method == "GET"


HUMAN_ROUTES = (
    ApiRoute("POST", "/v1/work/tasks", "work_api", "create_task", 201),
    ApiRoute("POST", "/v1/work/tasks/update", "work_api", "update_task"),
    ApiRoute("POST", "/v1/work/tasks/move", "work_api", "move_task"),
    ApiRoute("POST", "/v1/work/dependencies/add", "work_api", "add_dependency"),
    ApiRoute("POST", "/v1/work/dependencies/remove", "work_api", "remove_dependency"),
    ApiRoute("POST", "/v1/work/tasks/archive", "work_api", "archive_task"),
    ApiRoute("POST", "/v1/work/comments", "work_api", "add_comment", 201),
    ApiRoute("GET", "/v1/work/attempts", "automation_api", "attempts"),
    ApiRoute("GET", "/v1/hands/task-sessions", "task_sessions_api", "list"),
    ApiRoute("GET", "/v1/hands/task-session", "task_sessions_api", "get"),
    ApiRoute("POST", "/v1/hands/task-sessions/start", "task_sessions_api", "start", 201),
    ApiRoute("POST", "/v1/hands/task-sessions/attach", "task_sessions_api", "attach", 201),
    ApiRoute("POST", "/v1/hands/task-sessions/release", "task_sessions_api", "release"),
    ApiRoute("POST", "/v1/board/complete", "execution_api", "control_complete_card"),
    ApiRoute("POST", "/v1/board/block", "execution_api", "control_block_card"),
    ApiRoute("POST", "/v1/board/cancel", "execution_api", "cancel_card"),
    ApiRoute("POST", "/v1/board/unblock", "execution_api", "unblock_card"),
    ApiRoute("POST", "/v1/board/reassign", "work_plan_api", "reassign_card"),
    ApiRoute("POST", "/v1/board/respond", "execution_api", "respond_work"),
    ApiRoute("POST", "/v1/workitems", "workitem_api", "create_workitem", 201),
    # Human control closes the business loop at WorkItem authority.  Card
    # mutations above remain execution controls; these routes deliberately do
    # not translate acceptance into "complete the last card".
    ApiRoute("POST", "/v1/workitems/update", "workitem_api", "update_workitem"),
    ApiRoute("POST", "/v1/workitems/accept", "workitem_api", "accept_workitem"),
    ApiRoute("POST", "/v1/workitems/cancel", "workitem_api", "cancel_workitem"),
    ApiRoute("POST", "/v1/workitems/request-revision", "workitem_api", "request_revision"),
    ApiRoute("POST", "/v1/workitems/ledger/acknowledge", "workitem_api", "acknowledge_ledger"),
    ApiRoute("POST", "/v1/projects", "project_api", "upsert_project", 201),
    ApiRoute("GET", "/v1/project-binding", "project_api", "get_binding_manifest"),
    ApiRoute("POST", "/v1/project-binding/receipt", "project_api", "record_binding_receipt"),
    ApiRoute("POST", "/v1/goals", "goal_api", "upsert_goal", 201),
    ApiRoute("POST", "/v1/areas", "goal_api", "upsert_area", 201),
    ApiRoute("POST", "/v1/receipts", "audit_api", "append", 201, "payload"),
    ApiRoute("GET", "/v1/receipts", "audit_api", "list_receipts"),
    ApiRoute("POST", "/v1/notebook/captures", "notebook_api", "capture", 201),
    ApiRoute("GET", "/v1/memory/read", "memory_api", "read"),
    ApiRoute("GET", "/v1/memory/list", "memory_api", "list_metadata"),
    ApiRoute("POST", "/v1/memory/append", "memory_api", "append", 201),
    ApiRoute("POST", "/v1/team/drafts", "team_api", "create_draft", 201),
    ApiRoute("GET", "/v1/team/drafts", "team_api", "list_drafts"),
    ApiRoute("GET", "/v1/team/draft", "team_api", "get_draft"),
    ApiRoute("POST", "/v1/team/draft-decision", "team_api", "decide_draft"),
    ApiRoute("GET", "/v1/conversations", "conversation_api", "list"),
    ApiRoute("POST", "/v1/conversations", "conversation_api", "create", 201),
    ApiRoute("GET", "/v1/conversation", "conversation_api", "get"),
    ApiRoute("POST", "/v1/conversation/turn", "conversation_api", "append_turn"),
    ApiRoute("POST", "/v1/conversation/delete", "conversation_api", "delete"),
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
    ApiRoute("GET", "/v1/desk/list", "workspace_api", "list_desk"),
    ApiRoute("GET", "/v1/desk/stat", "workspace_api", "stat_desk"),
    ApiRoute("GET", "/v1/desk/read", "workspace_api", "read_desk", 200, "desk_read"),
    ApiRoute("POST", "/v1/desk/write", "workspace_api", "write_desk", 200, "desk_write"),
    ApiRoute("POST", "/v1/desk/mkdir", "workspace_api", "mkdir_desk"),
    ApiRoute("POST", "/v1/desk/move", "workspace_api", "move_desk"),
    ApiRoute("POST", "/v1/desk/trash", "workspace_api", "trash_desk"),
    ApiRoute("POST", "/v1/desk/restore", "workspace_api", "restore_desk"),
    ApiRoute("GET", "/v1/storage/health", "workspace_api", "storage_health"),
    ApiRoute("GET", "/v1/notebook/read", "notebook_api", "read"),
    ApiRoute("GET", "/v1/notebook/list", "notebook_api", "list_metadata"),
    ApiRoute("GET", "/v1/project-intent/read", "project_intent_api", "get_node"),
    ApiRoute("GET", "/v1/project-intent/graph", "project_intent_api", "read_graph"),
    ApiRoute("GET", "/v1/activity/query", "activity_api", "query"),
    ApiRoute("GET", "/v1/infrastructure/machines/validate", "infrastructure_api", "validate"),
    ApiRoute("GET", "/v1/operations/catalog", "operations_api", "catalog"),
    ApiRoute("GET", "/v1/operations/validate", "operations_api", "validate"),
    ApiRoute("POST", "/v1/activity/dismiss", "activity_api", "dismiss"),
)

# Host pairing is cluster lifecycle management, so OC Client may call this
# narrow surface with its client-device credential. It is intentionally not
# part of the general human route set and exposes no Session/terminal/file
# operation. HandsApplication still requires founder scope and validates the
# Provider Host plus the declared OC Machine before writing the link.
HANDS_CONTROL_ROUTES = (
    ApiRoute("POST", "/v1/hands/host-links", "hands_api", "link_host"),
)

__all__ = ["ApiRoute", "HANDS_CONTROL_ROUTES", "HUMAN_ROUTES"]
