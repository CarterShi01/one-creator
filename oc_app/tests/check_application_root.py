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
        "project", "team", "work",
        "account", "automation", "agent",
    }
    expected_tools = {
        "project/list-projects", "project/get-project", "project/create-project", "project/update-project", "project/types/resolve", "project/pause-project",
        "project/resume-project", "project/archive-project",
        "project/resource/list", "project/resource/read", "project/resource/write",
        "project/resource/append", "project/resource/search", "project/resource/mkdir",
        "project/resource/move", "project/resource/trash", "project/resource/read-version",
        "project/resource/read-metadata", "project/resource/update-metadata",
        "project/resource/context-candidates", "project/resource/recovery-status",
        "project/resource/repair-mutation", "project/resource/preview-layout-migration",
        "project/resource/apply-layout-migration", "project/resource/propose-knowledge",
        "project/resource/list-knowledge-promotions", "project/resource/get-knowledge-promotion",
        "project/resource/decide-knowledge-promotion",
        "agent/list-session-targets", "agent/list-sessions", "agent/get-session",
        "agent/report-session-scan", "agent/prepare-session-archive",
        "agent/read-self-description", "agent/write-self-description",
        "agent/submit-session", "agent/record-session", "agent/decide-session", "agent/resume-session",
        "work/list-tasks", "work/get-task", "work/ready-tasks", "work/task-graph",
        "work/create-task", "work/update-task", "work/move-task", "work/add-dependency",
        "work/remove-dependency", "work/archive-task", "work/add-comment", "work/list-comments",
        "work/task-lease", "work/control-task",
        "work/answer-task-question", "work/dispatch-status", "work/set-dispatch-pause",
        "work/claim/register-agent", "work/claim/next-task", "work/claim/claim-task",
        "work/claim/report-progress", "work/claim/ask-human", "work/claim/submit-task",
        "work/claim/release-task", "work/claim/check-lease",
        "work/planning/context", "work/planning/validate-plan", "work/planning/commit-plan",
        "work/prepare-task", "work/read-inputs", "work/set-context-bindings",
        "work/task-context/list-context", "work/task-context/read-context",
        "work/task-context/append-notes", "work/task-context/write-result",
        "work/task-context/append-result",
        "work/root-task-execution/root-task-result/project-knowledge/propose-knowledge",
        "work/root-task-execution/root-task-result/project-knowledge/list-knowledge-promotions",
        "work/root-task-execution/root-task-result/project-knowledge/get-knowledge-promotion",
        "account/get-my-account", "account/account-session-epoch", "account/my-projects",
        "account/get-account-permissions", "account/permission-catalog", "account/set-account-permissions",
        "account/list-accounts", "account/invite-identity-account",
        "account/set-account-status", "account/revoke-account-sessions",
        "account/change-operations-index", "account/begin-change-operation",
        "account/apply-change-operation", "account/finish-change-operation",
        "account/resume-change-operation", "account/list-change-operations",
        "account/read-change-operation", "account/diff-change-operation",
        "account/sharing/create-draft", "account/sharing/list-drafts",
        "account/sharing/get-draft", "account/sharing/read-draft-file",
        "account/sharing/edit-draft-file", "account/sharing/update-draft",
        "automation/reports/manifest", "automation/reports/providers/list",
        "automation/reports/providers/get", "automation/reports/providers/report-observation",
        "automation/reports/definitions/list", "automation/reports/definitions/get",
        "automation/reports/definitions/report",
        "automation/reports/runs/list", "automation/reports/runs/get",
        "automation/reports/runs/get-output", "automation/reports/runs/report",
        "automation/sources/list-events", "automation/sources/get-event",
        "automation/sources/ingest-event",
        "automation/sources/triage-event", "automation/sources/queue-delivery",
        "automation/inbox/list-messages", "automation/inbox/get-message",
        "automation/inbox/mark-message-read", "automation/inbox/snooze-message",
        "automation/inbox/acknowledge-message",
        "automation/router/check-in", "automation/router/inbox", "automation/router/decide",
        "automation/router/open-work", "automation/router/status",
        "automation/router/relay-answer", "automation/router/control",
        "automation/router/recall", "automation/router/definition",
        "automation/router/schedules", "automation/router/set-schedule",
        "automation/router/start-schedule",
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
    # Team management is ordinary Tools directly under ``team`` (no ``team/ops`` Role).
    team_management = {
        "team/list-roster", "team/get-role", "team/list-resources", "team/scope-roster",
        "team/list-hands", "team/create-draft", "team/list-drafts", "team/get-draft",
        "team/decide-draft", "team/review-draft-graph", "team/dispatch-draft-graph",
        "team/draft-graph-status",
    }
    assert {ref for ref in team_tools if ref.count("/") == 1} == team_management, team_tools
    assert not any(ref.startswith("team/ops") for ref, _ in compiled.index.walk())


def main() -> int:
    asyncio.run(check())
    print("oc_app application: all peer domain Roles compile through the real root")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
