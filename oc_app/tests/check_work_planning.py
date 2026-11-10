"""Planning previews and commits directly into the authoritative Task DAG."""

from __future__ import annotations

import asyncio
import sqlite3
import tempfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts


from oc_app.capabilities.work import WorkRole
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.tests.content_fixture import content_fixture
from oc_app.modules.work.adapters import ObjectDbPlanReceiptRepository
from oc_app.tests.check_work import MemoryStore


class IdempotentMemoryStore(MemoryStore):
    def __init__(self) -> None:
        super().__init__()
        self.idempotency: dict[tuple[str | None, str], str] = {}

    def create_task(self, *, project, title, description, dependencies, metadata):
        key = str(metadata.get("oc_idempotency_key") or "")
        if key and (project, key) in self.idempotency:
            task_id = self.idempotency[(project, key)]
            return {"ok": True, "deduped": True, "task": self.get_task(task_id)}
        result = super().create_task(
            project=project, title=title, description=description,
            dependencies=dependencies, metadata=metadata,
        )
        if key:
            self.idempotency[(project, key)] = result["task"]["id"]
        return result


class Team:
    profiles = {
        "architect": {
            "name": "architect", "hand": "codex", "project": "*",
            "division": "engineering", "description": "Architecture decisions",
            "skills": ["architecture"], "mcp": [], "plugins": [],
        },
        "builder": {
            "name": "builder", "hand": "codex", "project": "demo",
            "division": "engineering", "description": "Implementation",
            "skills": ["coding"], "mcp": [], "plugins": [],
        },
        "qa": {
            "name": "qa", "hand": "claude-code", "project": "demo",
            "division": "engineering", "description": "Verification",
            "skills": ["testing"], "mcp": [], "plugins": [],
        },
        "other-project": {
            "name": "other-project", "hand": "codex", "project": "secret",
            "division": "engineering", "description": "Not applicable",
            "skills": [], "mcp": [], "plugins": [],
        },
    }

    def list_roster(self) -> dict:
        return {"roles": [deepcopy(row) for row in self.profiles.values()]}

    def resolve_assignment(self, project: str | None, assignee: str) -> dict:
        profile = self.profiles.get(assignee)
        if profile is None:
            raise ValueError(f"Task assignee {assignee!r} is not a declared Team Profile")
        if profile["project"] not in {"*", project}:
            raise ValueError(f"Team Profile {assignee!r} does not apply to Project {project!r}")
        return {"profile": deepcopy(profile)}


async def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-work-plan-") as directory,
          content_fixture(directory) as content):
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "object.db").initialize()
        store = IdempotentMemoryStore()
        application = WorkApplication(
            store,
            actor=lambda: WorkActor("alice", allowed_projects=("demo",)),
            project_lookup=lambda slug: {"slug": slug},
            context_storage=content.tasks,
            team=Team(),
            plan_receipts=ObjectDbPlanReceiptRepository(Path(directory) / "object.db"),
            clock=lambda: "2026-09-08T00:00:00Z",
        )

        compiled = compile_parts(
            name="work-planning-test", roots=(WorkRole,),
            channels=SimpleNamespace(
                work_api=application,
            ),
        )
        api = SystemAPI(compiled.disclosure)
        planning = await api.open("work/planning")
        assert {row["ref"] for row in planning["skills"]} == {
            "work/planning/plan-work", "work/planning/frame-outcome",
            "work/planning/compose-team", "work/planning/design-task-dag",
            "work/planning/critique-plan",
        }
        assert {row["ref"] for row in planning["tools"]} == {
            "work/planning/context", "work/planning/validate-plan",
            "work/planning/commit-plan", "work/planning/plan-receipt",
            "work/planning/task-change-evidence",
        }

        context = await api.invoke_read_only("work/planning/context", {
            "project": "demo",
        })
        assert {row["name"] for row in context["team"]["profiles"]} == {
            "architect", "builder", "qa",
        }
        assert all(set(row) == {"name", "description", "role_ref"}
                   for row in context["team"]["profiles"])
        assert context["team"]["discovery_contract"]["forbidden"] == [
            "contexture_open", "contexture_invoke",
        ]
        assert context["existing_work"]["count"] == 0

        invalid = application.validate_plan(project="demo", tasks=[
            {
                "key": "a", "title": "", "outcome": "A",
                "acceptance": [], "depends_on": ["b"],
                "execution_mode": "automatic",
            },
            {
                "key": "b", "title": "B", "outcome": "B",
                "acceptance": ["B is complete"], "depends_on": ["a"],
                "execution_mode": "manual",
                "allocation": {
                    "state": "assigned",
                    "assignments": [{"profile_ref": "team/missing",
                                     "responsibility": "Own B",
                                     "participation": "lead"}],
                    "alternatives": [], "rationale": "B needs an owner.",
                    "capability_gaps": [],
                },
            },
        ], root_key="b", advisors=["other-project"])
        assert not invalid["valid"]
        assert invalid["plan_digest"] is None
        messages = "\n".join(item["message"] for item in invalid["problems"])
        assert "title is required" in messages
        assert "acceptance criterion" in messages
        assert "dependency cycle" in messages
        assert "not a declared Team Profile" in messages
        assert "does not apply" in messages

        split = application.validate_plan(project="demo", tasks=[
            {"key": "source", "title": "Source", "outcome": "Source exists",
             "acceptance": ["Source accepted"], "depends_on": []},
            {"key": "left", "title": "Left", "outcome": "Left exists",
             "acceptance": ["Left accepted"], "depends_on": ["source"]},
            {"key": "right", "title": "Right", "outcome": "Right exists",
             "acceptance": ["Right accepted"], "depends_on": ["source"]},
        ], root_key="left")
        assert not split["valid"]
        assert "left, right" in "\n".join(
            item["message"] for item in split["problems"]
        )

        tasks = [
            {
                "key": "build", "title": "Build the change",
                "outcome": "The requested behavior is implemented.",
                "acceptance": ["Focused checks pass"],
                "required_capabilities": ["coding"],
                "depends_on": ["research"],
                "allocation": {
                    "state": "assigned",
                    "assignments": [
                        {"profile_ref": "team/builder", "responsibility": "Implement",
                         "participation": "lead"},
                        {"profile_ref": "team/qa", "responsibility": "Review evidence",
                         "participation": "reviewer"},
                    ],
                    "alternatives": ["team/architect"],
                    "rationale": "Builder owns implementation and QA reviews it.",
                    "capability_gaps": [],
                },
                "execution_mode": "automatic",
            },
            {
                "key": "research", "title": "Resolve the unknown",
                "outcome": "The implementation constraint is documented.",
                "acceptance": ["A concrete recommendation exists"],
                "required_capabilities": ["domain-research"],
                "depends_on": [], "execution_mode": "manual",
                "allocation": {
                    "state": "unresolved", "assignments": [],
                    "alternatives": ["team/architect"],
                    "rationale": "No declared Profile owns domain research.",
                    "capability_gaps": ["domain-research"],
                },
                "brief": "Record evidence, not only the conclusion.",
            },
            {
                "key": "verify", "title": "Verify the outcome",
                "outcome": "The behavior is independently verified.",
                "acceptance": ["Regression coverage passes"],
                "required_capabilities": ["testing"],
                "depends_on": ["build"],
                "allocation": {
                    "state": "assigned",
                    "assignments": [{"profile_ref": "team/qa",
                                     "responsibility": "Verify",
                                     "participation": "lead"}],
                    "alternatives": [], "rationale": "QA owns verification.",
                    "capability_gaps": [],
                },
                "execution_mode": "automatic",
            },
        ]
        preview = application.validate_plan(project="project://demo", tasks=tasks, root_key="verify", advisors=["architect"],
            inspection={
                "candidate_refs": ["team/architect", "team/builder", "team/qa"],
                "inspected_refs": [
                    "team/architect", "team/architect/architecture",
                    "team/builder", "team/qa",
                ],
            },
        )
        assert preview["valid"], preview["problems"]
        assert preview["summary"] == {
            "root_key": "verify", "tasks": 3, "edges": 2,
            "automatic": 2, "manual": 1,
        }
        assert preview["team"]["execution_profiles"] == ["builder", "qa"]
        assert preview["team"]["hands"] == ["claude-code", "codex"]
        assert preview["team"]["capability_gaps"] == [{
            "task": "research", "capability_gaps": ["domain-research"],
        }]
        assert preview["schema"] == "oc.task-plan/3"

        invalid_inspection = application.validate_plan(project="demo", tasks=tasks, root_key="verify",
            inspection={
                "candidate_refs": ["team/other-project"],
                "inspected_refs": ["team/builder/coding"],
            },
        )
        assert not invalid_inspection["valid"]
        inspection_messages = "\n".join(
            item["message"] for item in invalid_inspection["problems"]
        )
        assert "does not apply" in inspection_messages
        assert "candidate Role or one of its descendants" in inspection_messages

        invalid_automatic = application.validate_plan(project="demo", tasks=[{
            "key": "only", "title": "Ambiguous owners", "outcome": "Done",
            "acceptance": ["Done"], "depends_on": [],
            "execution_mode": "automatic",
            "allocation": {
                "state": "assigned",
                "assignments": [
                    {"profile_ref": "team/builder", "responsibility": "Build",
                     "participation": "lead"},
                    {"profile_ref": "team/qa", "responsibility": "Also lead",
                     "participation": "lead"},
                ],
                "alternatives": [], "rationale": "Ambiguous by design.",
                "capability_gaps": [],
            },
        }], root_key="only")
        assert not invalid_automatic["valid"]
        assert "exactly one lead" in str(invalid_automatic["problems"])

        no_team = application.validate_plan(project="demo", tasks=[{
            "key": "only", "title": "System action", "outcome": "Done",
            "acceptance": ["Done"], "depends_on": [],
            "execution_mode": "automatic",
            "allocation": {
                "state": "no_team_required", "assignments": [],
                "alternatives": [], "rationale": "Handled by the Project default slot.",
                "capability_gaps": [],
            },
        }], root_key="only")
        assert no_team["valid"]
        assert no_team["tasks"][0]["dispatchable"] is False
        assert no_team["tasks"][0]["requires_default_execution"] is True

        manual_multi = application.validate_plan(project="demo", tasks=[{
            "key": "only", "title": "Joint review", "outcome": "Reviewed",
            "acceptance": ["Reviewed"], "depends_on": [],
            "execution_mode": "manual",
            "allocation": {
                "state": "assigned",
                "assignments": [
                    {"profile_ref": "team/architect", "responsibility": "Architecture",
                     "participation": "lead"},
                    {"profile_ref": "team/qa", "responsibility": "Quality",
                     "participation": "reviewer"},
                ],
                "alternatives": [], "rationale": "Two perspectives are required.",
                "capability_gaps": [],
            },
        }], root_key="only")
        assert manual_multi["valid"]
        assert manual_multi["tasks"][0]["assignee"] is None
        assert manual_multi["tasks"][0]["hand"] is None

        try:
            application.commit_plan(project="demo", tasks=tasks, advisors=["architect"], plan_digest="stale",
                root_key="verify", inspection=preview["inspection"],
            )
        except ValueError as error:
            assert "plan_digest" in str(error)
        else:
            raise AssertionError("commit accepted a plan different from the preview")
        assert store.next_id == 1

        committed = application.commit_plan(project="demo", tasks=tasks, advisors=["architect"],
            root_key="verify",
            plan_digest=preview["plan_digest"],
            inspection=preview["inspection"],
        )
        assert [row["key"] for row in committed["tasks"]] == [
            "research", "build", "verify",
        ]
        ids = committed["task_ids"]
        assert store.rows[ids["build"]]["dependencies"] == [ids["research"]]
        assert store.rows[ids["verify"]]["dependencies"] == [ids["build"]]
        assert store.rows[ids["build"]]["execution"]["hand"] == "codex"
        assert store.rows[ids["verify"]]["execution"]["hand"] == "claude-code"
        assert committed["root_id"] == ids["verify"]
        assert committed["graph"]["root_id"] == ids["verify"]
        assert committed["schema"] == "oc.task-plan-commit/3"
        assert committed["receipt"]["ref"].startswith("work-plan://plan:")
        with sqlite3.connect(Path(directory) / "object.db") as connection:
            stored = connection.execute(
                "SELECT COUNT(*) FROM work_plan_commit_receipt"
            ).fetchone()[0]
        assert stored == 1
        assert all(
            store.rows[ids[key]]["execution"]["materials_committed"]
            for key in ("build", "verify")
        )
        brief = application.read_context(
            f"work://task/{ids['research']}", ref="brief.md",
        )["content"]
        assert "## Acceptance" in brief
        assert "Record evidence" in brief
        spec = application.read_context(
            f"work://task/{ids['verify']}", ref="spec.md",
        )["content"]
        assert "# Affair specification" in spec
        assert "## Success criteria" in spec

        try:
            application.write_context(
                f"work://task/{ids['research']}", ref="brief.md",
                body="Execution has refined this brief.\n",
            )
        except PermissionError as error:
            assert "managed by the Task workflow" in str(error)
        else:
            raise AssertionError("execution replaced the fixed Task brief")

        repeated = application.commit_plan(project="demo", tasks=tasks, advisors=["architect"],
            root_key="verify",
            plan_digest=preview["plan_digest"],
            inspection=preview["inspection"],
        )
        assert repeated["task_ids"] == ids
        assert repeated["receipt"]["deduped"] is True
        assert all(row["deduped"] for row in repeated["tasks"])
        assert store.next_id == 4
        assert application.read_context(
            f"work://task/{ids['research']}", ref="brief.md",
        )["content"] == brief

        receipt = application.plan_receipt(preview["plan_digest"], project="demo")
        assert receipt["inspection"] == preview["inspection"]
        assert receipt["root_task_ref"].endswith("/" + ids["verify"])
        assert receipt["tasks"][0]["allocation"]["state"] in {
            "assigned", "unresolved",
        }

        unresolved = application.create_task(
            "Await a specialist", project="demo", execution_mode="automatic",
            allocation={
                "state": "unresolved", "assignments": [], "alternatives": [],
                "rationale": "No current Profile has the capability.",
                "capability_gaps": ["specialist-capability"],
            },
        )["task"]
        assert unresolved["execution"]["dispatchable"] is False
        assert unresolved["id"] not in {
            row["id"] for row in application.ready_tasks(project="demo")["tasks"]
        }

        before = application.get_task(ids["research"])
        updated = application.update_task(
            ids["research"], project="demo", expected_revision=before["revision"],
            allocation={
                "state": "assigned",
                "assignments": [{"profile_ref": "team/architect",
                                 "responsibility": "Research constraints",
                                 "participation": "lead"}],
                "alternatives": [], "rationale": "Architect now owns research.",
                "capability_gaps": [],
            },
        )
        assert updated["task"]["allocation"]["state"] == "assigned"
        changes = application.task_change_evidence(ids["research"])
        assert changes["events"][0]["kind"] == "allocation_changed"
        assert changes["project"] == "demo"

        # ADR 0156: a plan may have no Project; only Profiles for every Project apply.
        unscoped_context = application.planning_context()
        assert unscoped_context["project"] is None
        assert {row["name"] for row in unscoped_context["team"]["profiles"]} == {"architect"}
        assert unscoped_context["existing_work"]["project"] == "none"
        assert "context_closure" not in unscoped_context
        loose_tasks = [{
            "key": "note", "title": "Draft the launch note", "outcome": "A note exists",
            "acceptance": ["The note is reviewed"], "depends_on": [],
            "execution_mode": "manual",
            "allocation": {
                "state": "assigned",
                "assignments": [{"profile_ref": "team/architect",
                                 "responsibility": "Write it", "participation": "lead"}],
                "alternatives": [], "rationale": "The architect writes it.",
                "capability_gaps": [],
            },
        }]
        rejected = application.validate_plan(tasks=[{
            **loose_tasks[0], "allocation": {
                **loose_tasks[0]["allocation"],
                "assignments": [{"profile_ref": "team/builder",
                                 "responsibility": "Write it", "participation": "lead"}],
            },
        }], root_key="note")
        assert not rejected["valid"]
        assert "does not apply" in "\n".join(row["message"] for row in rejected["problems"])
        loose_preview = application.validate_plan(tasks=loose_tasks, root_key="note")
        assert loose_preview["valid"], loose_preview["problems"]
        assert loose_preview["project"] is None
        loose_commit = application.commit_plan(
            tasks=loose_tasks, root_key="note", plan_digest=loose_preview["plan_digest"],
        )
        loose_id = loose_commit["root_id"]
        assert application.get_task(loose_id, project="none")["project"] is None
        loose_receipt = application.plan_receipt(loose_preview["plan_digest"], project="none")
        assert loose_receipt["root_task_ref"] == f"work://task/{loose_id}"
        assert loose_receipt["receipt_id"] == f"plan:{loose_preview['plan_digest']}"
        try:
            application.plan_receipt(loose_preview["plan_digest"], project="demo")
        except KeyError:
            pass
        else:
            raise AssertionError("a plan receipt matched another Project")
        assert "Project: none" in application.read_context(
            f"work://task/{loose_id}", ref="spec.md",
        )["content"]


def main() -> int:
    asyncio.run(check())
    print("Work planning: context, validation, bound preview, DAG commit, Context, and retry pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
