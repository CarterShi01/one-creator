"""The exported Contexture application must contain all peer domains."""

from __future__ import annotations

import asyncio
import os
import tempfile

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_application

from oc_app.app import app


async def check() -> None:
    expected = {
        "oc", "activity", "architecture", "audit", "desk", "goal", "infra", "memory", "notebook",
        "project", "project-intent", "project-adoption", "team", "workitem", "work-execution", "runtime", "account", "schedule", "conversation",
        "hermes", "distribution", "external", "storage", "runner", "cockpit", "operations",
    }
    expected_tools = {
        "goal/list-areas", "goal/list-goals", "goal/get-area", "goal/get-goal", "goal/upsert-area",
        "goal/upsert-goal", "goal/update-focus", "goal/current-focus", "goal/object-shapes",
        "goal/context/list", "goal/context/read", "goal/context/write", "goal/context/append",
        "project/list-projects", "project/get-project", "project/upsert-project", "project/pause-project",
        "project/resume-project", "project/archive-project", "project/update-project-components",
        "project/issue-project-binding",
        "project/context/list", "project/context/read", "project/context/write", "project/context/append",
        "project-intent/get-intent-node", "project-intent/read-intent-graph", "project-intent/query-intent-graph",
        "project-intent/validate-intent-graph", "project-intent/ask-intent-context", "project-intent/dream-intent-graph",
        "project-intent/create-intent-node", "project-intent/patch-intent-node", "project-intent/replace-intent-links",
        "project-intent/accept-intent-node", "project-intent/reject-intent-node", "project-intent/archive-intent-node",
        "project-intent/supersede-intent-node",
        "project-adoption/start-adoption", "project-adoption/get-adoption-run",
        "project-adoption/stage-adoption-plan", "project-adoption/apply-adoption-plan",
        "project-adoption/finalize-adoption", "project-adoption/abort-adoption",
        "workitem/list-workitems", "workitem/get-workitem", "workitem/create-workitem", "workitem/update-workitem",
        "workitem/append-workitem-ledger", "workitem/acknowledge-workitem-ledger", "workitem/record-workitem-planner",
        "workitem/bind-workitem-runtime", "workitem/accept-workitem", "workitem/cancel-workitem",
        "workitem/context/list", "workitem/context/read", "workitem/context/write", "workitem/context/append",
        "work-execution/parse-pending", "work-execution/card-observation", "work-execution/card-context", "work-execution/board-summary", "work-execution/project-board-summary", "work-execution/check-run",
        "work-execution/renew-run", "work-execution/complete-card", "work-execution/block-card",
        "work-execution/control-complete-card", "work-execution/control-block-card",
        "work-execution/cancel-card", "work-execution/unblock-card", "work-execution/reassign-card", "work-execution/card-subgraph", "work-execution/commit-plan",
        "work-execution/next-work", "work-execution/pending-work", "work-execution/respond-work",
        "work-execution/work-changes", "work-execution/report-work",
        "runtime/capabilities", "runtime/hosts", "runtime/host-get", "runtime/harnesses",
        "runtime/sessions", "runtime/session-get", "runtime/managed-session-get",
        "runtime/bindings", "runtime/bind-session",
        "runtime/release-binding", "runtime/create-managed-session", "runtime/reconcile-intents",
        "runtime/reconcile-bindings",
        "runtime/update-managed-session", "runtime/interrupt-managed-session",
        "runtime/archive-managed-session", "runtime/delete-managed-session",
        "runtime/host-links", "runtime/link-host",
        "runtime/create-orchestration", "runtime/orchestration-get",
        "runtime/orchestration-usage", "runtime/orchestrations",
        "runtime/append-orchestration-step",
        "runtime/close-orchestration",
        "architecture/search", "architecture/inspect",
        "infra/machines/list", "infra/machines/get",
        "infra/host-substrate/status", "infra/connectivity/status", "infra/assurance/validate",
        "operations/deployment/status", "operations/deployment/validate-registry",
        "operations/system-health/status", "operations/telemetry/node-usage",
        "operations/telemetry/collector-status",
        "hermes/scheduling/status", "hermes/resident-runtime/contract",
        "hermes/resident-runtime/status", "hermes/operator-interface/status",
        "runner/status", "storage/status", "storage/durable-workspaces/status",
        "external/gateway/agentgateway/status", "external/gateway/derper/status",
        "external/gateway/happy-server/status", "external/inference/cli-proxy-api/status",
        "external/execution/prefect/status", "external/execution/kanboard/status",
        "external/execution/omnigent/status", "external/tools/lark-mcp/status",
        "external/tools/playwright-mcp/status", "external/tools/chubbyskills/status",
        "external/notebook/silverbullet/status", "external/connectors/langbot/status",
        "external/connectors/rsshub/status", "external/connectors/n8n/status",
        "notebook/list-metadata", "notebook/search", "notebook/read", "notebook/capture",
        "activity/activity-beat", "activity/activity-scan", "activity/activity-dismiss", "activity/activity-query",
        "activity/probe-status",
        "desk/list", "desk/stat", "desk/read", "desk/write", "desk/mkdir", "desk/move", "desk/trash", "desk/restore",
        "memory/read", "memory/append", "memory/ingest-adr", "memory/unit-open", "memory/doc-write",
        "audit/append",
        "account/get-my-account", "account/authenticate-account", "account/account-session-epoch", "account/my-projects",
        "account/list-accounts", "account/invite-account",
        "account/set-account-status", "account/revoke-account-sessions",
        "schedule/list-schedule", "schedule/get-schedule", "schedule/schedule-runs", "schedule/schedule-run-output",
        "schedule/create-schedule", "schedule/update-schedule", "schedule/delete-schedule", "schedule/pause-schedule",
        "schedule/resume-schedule", "schedule/run-schedule-now", "schedule/schedule-status",
        "conversation/create-conversation", "conversation/list-conversations", "conversation/get-conversation",
        "conversation/append-conversation-turn", "conversation/delete-conversation",
        "audit/append",
    }
    assert {factory().name for factory in app.roots} == expected
    assert len(app.roots) == len(expected)
    with tempfile.TemporaryDirectory(prefix="oc-app-root-") as directory:
        previous = os.environ.get("OC_STORAGE_ROOT")
        os.environ["OC_STORAGE_ROOT"] = directory
        try:
            compiled = compile_application(app)
            api = SystemAPI(compiled.disclosure)
            assert (await api.invoke_read_only("goal/list-areas"))["count"] == 0
            assert (await api.invoke_read_only("project/list-projects"))["count"] == 0
        finally:
            if previous is None:
                os.environ.pop("OC_STORAGE_ROOT", None)
            else:
                os.environ["OC_STORAGE_ROOT"] = previous
    roles = {node.name for node in compiled.index.roots if getattr(node, "kind", None) == "role"}
    assert roles == expected, roles
    actual_tools = {ref for ref, node in compiled.index.walk() if getattr(node, "kind", None) == "tool"}
    non_team_tools = {ref for ref in actual_tools if not ref.startswith("team/")}
    assert non_team_tools == expected_tools, {
        "missing": sorted(expected_tools - non_team_tools), "extra": sorted(non_team_tools - expected_tools),
    }
    team_tools = actual_tools - non_team_tools
    team_ops = {f"team/ops/{name}" for name in (
        "create-draft", "decide-draft", "get-draft", "get-role", "get-squad", "list-drafts",
        "list-hands", "list-resources", "list-roster", "scope-roster", "set-squad",
        "collector-status",
    )}
    assert team_ops <= team_tools, sorted(team_ops - team_tools)
    assert not {ref for ref in team_tools if ref.startswith("team/") and ref.count("/") == 1}, team_tools


def main() -> int:
    asyncio.run(check())
    print("oc_app application: all peer domain Roles compile through the real root")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
