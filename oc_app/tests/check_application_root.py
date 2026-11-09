"""The exported Contexture application must contain all peer domains."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_application

from oc_app.app import app


async def check() -> None:
    expected = {
        "audit", "infrastructure",
        "project", "project-intent", "reconciliation", "team", "work", "hands",
        "account", "resident", "schedule", "information", "message", "oc",
    }
    expected_tools = {
        "project/list-projects", "project/get-project", "project/create-project", "project/update-project", "project/types/resolve", "project/pause-project",
        "project/resume-project", "project/archive-project",
        "project/issue-project-binding",
        "project/list-project-workspaces", "project/select-project-workspace",
        "project/revoke-project-workspace",
        "project/resource/document-policy", "project/resource/resolve-document",
        "project/resource/update-document-policy",
        "project/resource/list", "project/resource/read", "project/resource/write",
        "project/resource/append", "project/resource/search", "project/resource/ingest-adr",
        "project/resource/list-knowledge-promotions", "project/resource/get-knowledge-promotion",
        "project/resource/decide-knowledge-promotion",
        "project/resource/record-knowledge-receipt",
        "project-intent/get-intent-node", "project-intent/read-intent-graph", "project-intent/query-intent-graph",
        "project-intent/validate-intent-graph", "project-intent/ask-intent-context", "project-intent/dream-intent-graph",
        "project-intent/create-intent-node", "project-intent/patch-intent-node", "project-intent/replace-intent-links",
        "project-intent/accept-intent-node", "project-intent/reject-intent-node", "project-intent/archive-intent-node",
        "project-intent/supersede-intent-node",
        "reconciliation/list-sources", "reconciliation/get-reconciliation",
        "reconciliation/request-reconciliation", "reconciliation/decide-reconciliation",
        "reconciliation/resume-reconciliation", "reconciliation/list-sync-bindings",
        "reconciliation/put-sync-binding", "reconciliation/set-sync-binding-state",
        "work/list-tasks", "work/get-task", "work/ready-tasks", "work/task-graph",
        "work/create-task", "work/update-task", "work/move-task", "work/add-dependency",
        "work/remove-dependency", "work/archive-task", "work/add-comment", "work/list-comments",
        "work/task-attempts", "work/task-lease", "work/control-task",
        "work/answer-task-question", "work/dispatch-status", "work/set-dispatch-pause",
        "work/ping-agent",
        "work/claim/register-agent", "work/claim/next-task", "work/claim/claim-task",
        "work/claim/report-progress", "work/claim/ask-human", "work/claim/submit-task",
        "work/claim/release-task",
        "work/planning/context", "work/planning/validate-plan", "work/planning/commit-plan",
        "work/planning/plan-receipt", "work/planning/task-change-evidence",
        "work/task-execution/list-context", "work/task-execution/read-context",
        "work/task-execution/append-notes",
        "work/task-execution/task-result/read-context",
        "work/task-execution/task-result/write-result",
        "work/task-execution/task-result/append-result",
        "work/root-task-execution/list-context", "work/root-task-execution/read-context",
        "work/root-task-execution/append-notes",
        "work/root-task-execution/root-task-result/task-result/read-context",
        "work/root-task-execution/root-task-result/task-result/write-result",
        "work/root-task-execution/root-task-result/task-result/append-result",
        "work/root-task-execution/root-task-result/project-knowledge/document-policy",
        "work/root-task-execution/root-task-result/project-knowledge/resolve-document",
        "work/root-task-execution/root-task-result/project-knowledge/propose-knowledge",
        "work/root-task-execution/root-task-result/project-knowledge/list-knowledge-promotions",
        "work/root-task-execution/root-task-result/project-knowledge/get-knowledge-promotion",
        "work/root-task-execution/root-task-result/project-knowledge/record-knowledge-receipt",
        "hands/capabilities", "hands/hosts", "hands/host-get", "hands/harnesses",
        "hands/sessions", "hands/session-get",
        "hands/session-progress", "hands/pending-elicitations",
        "hands/send-session-message", "hands/answer-elicitation",
        "hands/interrupt-session", "hands/stop-session",
        "hands/execution-control/list-execution-sites",
        "hands/execution-control/get-execution-site",
        "hands/execution-control/get-execution-progress",
        "hands/execution-control/project-session-options",
        "hands/execution-control/start-project-session",
        "hands/execution-control/send-execution-command",
        "hands/execution-control/answer-execution-question",
        "hands/execution-control/set-execution-collaboration-mode",
        "hands/execution-control/interrupt-execution",
        "hands/execution-control/stop-execution",
        "hands/execution-control/archive-execution",
        "hands/execution-control/take-over-automation",
        "hands/execution-control/return-to-automation",
        "hands/execution-control/retry-execution",
        "hands/task-sessions", "hands/task-session-get", "hands/start-task-session",
        "hands/attach-task-session", "hands/activate-task-session",
        "hands/release-task-session",
        "hands/host-links", "hands/link-host",
        "infrastructure/machines/list", "infrastructure/machines/get",
        "infrastructure/machines/validate",
        "audit/append",
        "account/get-my-account", "account/account-session-epoch", "account/my-projects",
        "account/get-account-permissions", "account/permission-catalog", "account/set-account-permissions",
        "account/list-accounts", "account/invite-identity-account",
        "account/set-account-status", "account/revoke-account-sessions",
        "schedule/list-schedule", "schedule/get-schedule", "schedule/schedule-runs", "schedule/schedule-run-output",
        "schedule/create-schedule", "schedule/update-schedule", "schedule/delete-schedule", "schedule/pause-schedule",
        "schedule/resume-schedule", "schedule/run-schedule-now", "schedule/schedule-status",
        "resident/manifest", "resident/providers/list", "resident/providers/get",
        "resident/providers/report-observation",
        "resident/automations/definitions/list", "resident/automations/definitions/get",
        "resident/automations/definitions/validate", "resident/automations/definitions/create",
        "resident/automations/definitions/update", "resident/automations/definitions/pause",
        "resident/automations/definitions/resume", "resident/automations/definitions/delete",
        "resident/automations/definitions/report",
        "resident/automations/runs/list", "resident/automations/runs/get",
        "resident/automations/runs/get-output", "resident/automations/runs/start",
        "resident/automations/runs/report",
        "resident/connections/list", "resident/connections/get",
        "resident/connections/report-observation",
        "information/list-events", "information/get-event",
        "information/ingest-event", "information/enrich-event",
        "information/triage-event", "information/queue-delivery",
        "message/list-messages", "message/get-message", "message/mark-message-read",
        "message/snooze-message", "message/acknowledge-message",
        "audit/append",
    }
    assert {factory().name for factory in app.roots} == expected
    assert len(app.roots) == len(expected)
    # Commands are Agent-reachable; the person keeps the named Prompt door.
    assert not app.prompt_roots
    assert all(factory().model_may_open for factory in app.prompts)
    with tempfile.TemporaryDirectory(prefix="oc-app-root-") as directory:
        previous = os.environ.get("OC_STORAGE_ROOT")
        previous_authorization = os.environ.get("OC_AUTHORIZATION_ENFORCED")
        os.environ["OC_STORAGE_ROOT"] = directory
        # This is a declaration/compilation contract without an authenticated
        # request. Live Authorization behavior has dedicated composition tests.
        os.environ["OC_AUTHORIZATION_ENFORCED"] = "0"
        try:
            # This contract intentionally compiles against a fresh root.  The
            # read-only calls below still require the explicit SQLite lifecycle
            # to have created the owner schema.
            from oc_app.bootstrap.storage import storage_runtime
            storage_runtime().initialize()
            compiled = compile_application(app)
            api = SystemAPI(compiled.disclosure)
            assert (await api.invoke_read_only("project/list-projects"))["count"] == 0
            discovered = await api.discover()
            assert "oc" in {card["ref"] for card in discovered["roles"]}
            project_command = json.dumps(await api.open("oc/project"), ensure_ascii=False)
            assert "我将按 OC 的 `/project` 命令流程办理这件事" in project_command
            assert "oc project inspect" in project_command
            candidates = await api.inspect(["team/architect", "team/cto"])
            assert [item["node"]["ref"] for item in candidates["items"]] == [
                "team/architect", "team/cto",
            ]
            assert candidates["items"][0]["members"]["skills"]
            rendered_candidates = json.dumps(candidates)
            assert '"instructions":' not in rendered_candidates
            assert "input_schema" not in rendered_candidates
            assert "read_only" not in rendered_candidates
            do_skill = await api.open_for_person("oc/do")
            assert {item["ref"] for item in do_skill["uses"]} == {
                "work/planning/plan-work", "work/planning/context",
                "work/planning/validate-plan", "work/planning/commit-plan",
                "work/task-graph",
            }
        finally:
            if previous is None:
                os.environ.pop("OC_STORAGE_ROOT", None)
            else:
                os.environ["OC_STORAGE_ROOT"] = previous
            if previous_authorization is None:
                os.environ.pop("OC_AUTHORIZATION_ENFORCED", None)
            else:
                os.environ["OC_AUTHORIZATION_ENFORCED"] = previous_authorization
    roles = {node.name for node in compiled.index.roots if getattr(node, "kind", None) == "role"}
    assert roles == expected | {"oc"}, roles
    actual_tools = {ref for ref, node in compiled.index.walk() if getattr(node, "kind", None) == "tool"}
    non_team_tools = {ref for ref in actual_tools if not ref.startswith("team/")}
    assert non_team_tools == expected_tools, {
        "missing": sorted(expected_tools - non_team_tools), "extra": sorted(non_team_tools - expected_tools),
    }
    team_tools = actual_tools - non_team_tools
    team_ops = {
        "team/ops/inspect/get-role", "team/ops/inspect/list-hands",
        "team/ops/inspect/list-resources", "team/ops/inspect/list-roster",
        "team/ops/inspect/scope-roster", "team/ops/govern/create-draft",
        "team/ops/govern/decide-draft", "team/ops/govern/get-draft",
        "team/ops/govern/list-drafts", "team/ops/develop/submit-taskset",
        "team/ops/develop/list-tasksets", "team/ops/develop/run-skill-evolution",
        "team/ops/operate/list-providers", "team/ops/operate/list-runs",
        "team/ops/operate/list-routines",
    }
    assert team_ops <= team_tools, sorted(team_ops - team_tools)
    assert not {ref for ref in team_tools if ref.startswith("team/") and ref.count("/") == 1}, team_tools


def main() -> int:
    asyncio.run(check())
    print("oc_app application: all peer domain Roles compile through the real root")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
