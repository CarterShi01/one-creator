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
        "project", "project-intent", "reconciliation", "team", "work",
        "account", "resident", "information", "automation", "agent",
    }
    expected_tools = {
        "project/list-projects", "project/get-project", "project/create-project", "project/update-project", "project/types/resolve", "project/pause-project",
        "project/resume-project", "project/archive-project",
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
        "work/task-lease", "work/control-task",
        "work/answer-task-question", "work/dispatch-status", "work/set-dispatch-pause",
        "work/ping-agent",
        "work/claim/register-agent", "work/claim/next-task", "work/claim/claim-task",
        "work/claim/report-progress", "work/claim/ask-human", "work/claim/submit-task",
        "work/claim/release-task", "work/claim/check-lease",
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
        "infrastructure/machines/list", "infrastructure/machines/get",
        "infrastructure/machines/validate",
        "audit/append",
        "account/get-my-account", "account/account-session-epoch", "account/my-projects",
        "account/get-account-permissions", "account/permission-catalog", "account/set-account-permissions",
        "account/list-accounts", "account/invite-identity-account",
        "account/set-account-status", "account/revoke-account-sessions",
        "resident/manifest", "resident/providers/list", "resident/providers/get",
        "resident/providers/report-observation",
        "resident/automations/definitions/list", "resident/automations/definitions/get",
        "resident/automations/definitions/report",
        "resident/automations/runs/list", "resident/automations/runs/get",
        "resident/automations/runs/get-output",
        "resident/automations/runs/report",
        "resident/connections/list", "resident/connections/get",
        "resident/connections/report-observation",
        "information/list-events", "information/get-event",
        "information/ingest-event", "information/enrich-event",
        "information/triage-event", "information/queue-delivery",
        "automation/list-messages", "automation/get-message", "automation/mark-message-read",
        "automation/snooze-message", "automation/acknowledge-message",
        "automation/router/check-in", "automation/router/inbox", "automation/router/decide",
        "automation/router/open-work", "automation/router/status",
        "automation/router/relay-answer", "automation/router/control",
        "automation/router/recall", "automation/router/definition",
        "audit/append",
    }
    assert {factory().name for factory in app.roots} == expected
    assert len(app.roots) == len(expected)
    assert not app.prompt_roots
    assert not app.prompts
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
            assert "oc" not in {card["ref"] for card in discovered["roles"]}
            opened = await api.open("project")
            assert "oc project" not in json.dumps(opened, ensure_ascii=False)
            organize = await api.open_for_person("project/organize")
            assert "project/organize" in organize["instructions"]
            assert {item["ref"] for item in organize["uses"]} >= {
                "project/resource/list", "project/resource/write",
            }
            candidates = await api.inspect(["team/architect", "team/cto"])
            assert [item["node"]["ref"] for item in candidates["items"]] == [
                "team/architect", "team/cto",
            ]
            assert candidates["items"][0]["members"]["skills"]
            rendered_candidates = json.dumps(candidates)
            assert '"instructions":' not in rendered_candidates
            assert "input_schema" not in rendered_candidates
            assert "read_only" not in rendered_candidates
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
    assert roles == expected, roles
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
