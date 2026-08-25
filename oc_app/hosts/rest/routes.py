"""The explicit Cockpit REST surface published by OC App.

This is deliberately a closed mapping into Contexture Tools.  It is not an
automatic HTTP mirror of every agent capability.  Host-only projections such
as the Cockpit snapshot are composed separately because they aggregate reads
rather than represent a business command.
"""

from contexture.web import Route


HUMAN_ROUTES = (
    Route("POST", "/v1/board/complete", "work-execution/control-complete-card"),
    Route("POST", "/v1/board/block", "work-execution/control-block-card"),
    Route("POST", "/v1/board/cancel", "work-execution/cancel-card"),
    Route("POST", "/v1/board/unblock", "work-execution/unblock-card"),
    Route("POST", "/v1/board/reassign", "work-execution/reassign-card"),
    Route("POST", "/v1/board/respond", "work-execution/respond-work"),
    Route("POST", "/v1/workitems", "workitem/create-workitem", status=201),
    Route("POST", "/v1/projects", "project/upsert-project", status=201),
    Route("POST", "/v1/goals", "goal/upsert-goal", status=201),
    Route("POST", "/v1/areas", "goal/upsert-area", status=201),
    Route("POST", "/v1/receipts", "audit/append", status=201),
    Route("POST", "/v1/notebook/captures", "notebook/capture", status=201),
    Route("GET", "/v1/memory/read", "memory/read"),
    Route("POST", "/v1/memory/append", "memory/append", status=201),
    Route("POST", "/v1/team/drafts", "team/ops/create-draft", status=201),
    Route("GET", "/v1/team/drafts", "team/ops/list-drafts"),
    Route("GET", "/v1/team/draft", "team/ops/get-draft"),
    Route("POST", "/v1/team/draft-decision", "team/ops/decide-draft"),
    Route("GET", "/v1/conversations", "conversation/list-conversations"),
    Route("POST", "/v1/conversations", "conversation/create-conversation", status=201),
    Route("GET", "/v1/conversation", "conversation/get-conversation"),
    Route("POST", "/v1/conversation/turn", "conversation/append-conversation-turn"),
    Route("POST", "/v1/conversation/delete", "conversation/delete-conversation"),
    Route("GET", "/v1/schedule/list", "schedule/list-schedule"),
    Route("GET", "/v1/schedule/get", "schedule/get-schedule"),
    Route("GET", "/v1/schedule/runs", "schedule/schedule-runs"),
    Route("GET", "/v1/schedule/output", "schedule/schedule-run-output"),
    Route("POST", "/v1/schedule/create", "schedule/create-schedule", status=201),
    Route("POST", "/v1/schedule/update", "schedule/update-schedule"),
    Route("POST", "/v1/schedule/delete", "schedule/delete-schedule"),
    Route("POST", "/v1/schedule/pause", "schedule/pause-schedule"),
    Route("POST", "/v1/schedule/resume", "schedule/resume-schedule"),
    Route("POST", "/v1/schedule/run", "schedule/run-schedule-now"),
    Route("GET", "/v1/desk/list", "desk/list"),
    Route("GET", "/v1/desk/stat", "desk/stat"),
    Route("GET", "/v1/desk/read", "desk/read"),
    Route("POST", "/v1/desk/write", "desk/write"),
    Route("POST", "/v1/desk/mkdir", "desk/mkdir"),
    Route("POST", "/v1/desk/move", "desk/move"),
    Route("POST", "/v1/desk/trash", "desk/trash"),
    Route("POST", "/v1/desk/restore", "desk/restore"),
    Route("GET", "/v1/notebook/read", "notebook/read"),
    Route("GET", "/v1/project-intent/read", "project-intent/get-intent-node"),
    Route("POST", "/v1/activity/dismiss", "activity/activity-dismiss"),
)


__all__ = ["HUMAN_ROUTES"]
