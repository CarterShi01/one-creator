"""Planning previews and commits directly into the authoritative Task DAG."""

from __future__ import annotations

import asyncio
import tempfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from storage.api import StorageCatalog

from oc_app.capabilities.work import WorkRole
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.modules.memory.adapters import TaskContextStorage
from oc_app.tests.check_work import MemoryStore


class IdempotentMemoryStore(MemoryStore):
    def __init__(self) -> None:
        super().__init__()
        self.idempotency: dict[tuple[str, str], str] = {}

    def create_task(self, project, *, title, description, dependencies, metadata):
        key = str(metadata.get("oc_idempotency_key") or "")
        if key and (project, key) in self.idempotency:
            task_id = self.idempotency[(project, key)]
            return {"ok": True, "deduped": True,
                    "task": deepcopy(self.rows[project][task_id])}
        result = super().create_task(
            project, title=title, description=description,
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

    def resolve_assignment(self, project: str, assignee: str) -> dict:
        profile = self.profiles.get(assignee)
        if profile is None:
            raise ValueError(f"Task assignee {assignee!r} is not a declared Team Profile")
        if profile["project"] not in {"*", project}:
            raise ValueError(f"Team Profile {assignee!r} does not apply to Project {project!r}")
        return {"profile": deepcopy(profile)}


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-work-plan-") as directory:
        store = IdempotentMemoryStore()
        application = WorkApplication(
            store,
            actor=lambda: WorkActor("alice", allowed_projects=("demo",)),
            project_lookup=lambda slug: {"slug": slug},
            context_storage=TaskContextStorage(StorageCatalog(
                storage_root=Path(directory),
            )),
            team=Team(),
        )

        compiled = compile_parts(
            name="work-planning-test", roots=(WorkRole,),
            channels=SimpleNamespace(
                work_api=application,
                automation_api=SimpleNamespace(attempts=lambda *_args, **_kwargs: {}),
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
            "work/planning/commit-plan",
        }

        context = await api.invoke_read_only("work/planning/context", {
            "project": "demo",
        })
        assert {row["name"] for row in context["team"]["profiles"]} == {
            "architect", "builder", "qa",
        }
        assert context["existing_work"]["count"] == 0

        invalid = application.validate_plan("demo", [
            {
                "key": "a", "title": "", "outcome": "A",
                "acceptance": [], "depends_on": ["b"],
                "execution_mode": "automatic",
            },
            {
                "key": "b", "title": "B", "outcome": "B",
                "acceptance": ["B is complete"], "depends_on": ["a"],
                "execution_mode": "manual", "assignee": "missing",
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

        split = application.validate_plan("demo", [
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
                "depends_on": ["research"], "assignee": "builder",
                "execution_mode": "automatic",
            },
            {
                "key": "research", "title": "Resolve the unknown",
                "outcome": "The implementation constraint is documented.",
                "acceptance": ["A concrete recommendation exists"],
                "required_capabilities": ["domain-research"],
                "depends_on": [], "execution_mode": "manual",
                "brief": "Record evidence, not only the conclusion.",
            },
            {
                "key": "verify", "title": "Verify the outcome",
                "outcome": "The behavior is independently verified.",
                "acceptance": ["Regression coverage passes"],
                "required_capabilities": ["testing"],
                "depends_on": ["build"], "assignee": "qa",
                "execution_mode": "automatic",
            },
        ]
        preview = application.validate_plan(
            "project://demo", tasks, root_key="verify", advisors=["architect"],
        )
        assert preview["valid"], preview["problems"]
        assert preview["summary"] == {
            "root_key": "verify", "tasks": 3, "edges": 2,
            "automatic": 2, "manual": 1,
        }
        assert preview["team"]["execution_profiles"] == ["builder", "qa"]
        assert preview["team"]["hands"] == ["claude-code", "codex"]
        assert preview["team"]["capability_gaps"] == [{
            "task": "research", "required_capabilities": ["domain-research"],
        }]

        try:
            application.commit_plan(
                "demo", tasks, advisors=["architect"], plan_digest="stale",
                root_key="verify",
            )
        except ValueError as error:
            assert "plan_digest" in str(error)
        else:
            raise AssertionError("commit accepted a plan different from the preview")
        assert store.next_id == 1

        committed = application.commit_plan(
            "demo", tasks, advisors=["architect"],
            root_key="verify",
            plan_digest=preview["plan_digest"],
        )
        assert [row["key"] for row in committed["tasks"]] == [
            "research", "build", "verify",
        ]
        ids = committed["task_ids"]
        assert store.rows["demo"][ids["build"]]["dependencies"] == [ids["research"]]
        assert store.rows["demo"][ids["verify"]]["dependencies"] == [ids["build"]]
        assert store.rows["demo"][ids["build"]]["execution"]["hand"] == "codex"
        assert store.rows["demo"][ids["verify"]]["execution"]["hand"] == "claude-code"
        assert committed["root_id"] == ids["verify"]
        assert committed["graph"]["root_id"] == ids["verify"]
        assert all(
            store.rows["demo"][ids[key]]["execution"]["materials_committed"]
            for key in ("build", "verify")
        )
        brief = application.read_context(
            f"kanban://demo/_work/{ids['research']}", ref="brief.md",
        )["content"]
        assert "## Acceptance" in brief
        assert "Record evidence" in brief
        spec = application.read_context(
            f"kanban://demo/_work/{ids['verify']}", ref="spec.md",
        )["content"]
        assert "# Affair specification" in spec
        assert "## Success criteria" in spec

        try:
            application.write_context(
                f"kanban://demo/_work/{ids['research']}", ref="brief.md",
                body="Execution has refined this brief.\n",
            )
        except PermissionError as error:
            assert "managed by the Task workflow" in str(error)
        else:
            raise AssertionError("execution replaced the fixed Task brief")

        repeated = application.commit_plan(
            "demo", tasks, advisors=["architect"],
            root_key="verify",
            plan_digest=preview["plan_digest"],
        )
        assert repeated["task_ids"] == ids
        assert all(row["deduped"] for row in repeated["tasks"])
        assert store.next_id == 4
        assert application.read_context(
            f"kanban://demo/_work/{ids['research']}", ref="brief.md",
        )["content"] == brief


def main() -> int:
    asyncio.run(check())
    print("Work planning: context, validation, bound preview, DAG commit, Context, and retry pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
