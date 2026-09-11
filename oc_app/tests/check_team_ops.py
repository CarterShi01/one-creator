"""Team Ops: reviewed evidence, stage-only provider, governance, and thin routines."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from oc_app.modules.team.adapters import JsonTeamOpsRepository
from oc_app.modules.team.application import TeamActor, TeamApplication, TeamOpsApplication
from oc_app.tests.team_sql_fixture import initialize
from storage import FileStore


class Catalog:
    def skill_body(self, name: str):
        return b"# Research\n\nVerify sources before synthesis.\n" if name == "research" else None


class Drafts:
    def __init__(self): self.value = []
    def rows(self): return list(self.value)
    def save(self, rows): self.value = list(rows)


class Provider:
    name = "skillopt-sleep"

    def __init__(self):
        self.scheduled = 0
        self.unscheduled = 0

    def descriptor(self):
        return {"name": self.name, "status": "ready", "authority_ceiling": "propose",
                "adopt_exposed": False}

    def prepare(self, workspace: Path, *, skill_name: str, body: bytes, description: str = ""):
        target = workspace / "skills" / skill_name / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        return target

    async def run(self, **command):
        assert command["tasks_file"].is_file()
        return {"stage_id": "20260831-030000", "status": "candidate", "accepted": True,
                "gate_action": "accept", "baseline": 0.5, "candidate": 1.0,
                "proposal": "---\nname: research\n---\n\n# Research\n\nCite primary sources.\n"}

    async def history(self, **command): return []

    async def schedule(self, **command):
        self.scheduled += 1
        return {"installed": True, "schedule": "daily 03:17"}

    async def unschedule(self, **command):
        self.unscheduled += 1
        return {"removed": True}


async def check() -> None:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        identity = {"founder": False, "permissions": set()}
        actor = lambda: TeamActor(
            "partner", founder=identity["founder"],
            permissions=frozenset(identity["permissions"]),
        )
        drafts = Drafts()
        team = TeamApplication(
            Catalog(), drafts, actor=actor, clock=lambda: "2026-08-31T03:00:00Z",
            draft_id=lambda: "trd_skillopt",
        )
        provider = Provider()
        app = TeamOpsApplication(
            catalog=Catalog(), team=team,
            repository=JsonTeamOpsRepository(factory=initialize(root / 'team.db').relational,
                exports=FileStore(root / 'team')), provider=provider,
            provider_root=root / "provider", actor=actor,
            clock=lambda: "2026-08-31T03:00:00Z",
            taskset_id=lambda: "tset_research", run_id=lambda: "trun_manual",
            routine_id=lambda: "trt_daily",
        )
        tasks = [
            {"id": "train-1", "intent": "Find the primary source", "split": "train",
             "reference": "A primary source is cited"},
            {"id": "val-1", "intent": "Distinguish claim from inference", "split": "val",
             "reference": "Inference is labelled"},
        ]
        try:
            app.submit_taskset(skill="research", tasks=tasks, reviewed=True)
        except PermissionError:
            pass
        else:
            raise AssertionError("non-founder admitted global Team evidence")

        identity["permissions"].add("team.optimize")
        identity["permissions"].add("team.govern")
        submitted = app.submit_taskset(
            skill="research", tasks=tasks, reviewed=True, note="redacted and checked",
        )
        assert submitted["taskset"]["task_count"] == 2
        run = await app.run_skill_evolution(
            skill="research", taskset_id="tset_research", backend="mock",
        )
        assert run["run"]["status"] == "candidate" and run["run"]["draft_id"] is None
        assert drafts.value == [], "provider acceptance must not decide or apply a Team change"

        promoted = await app.promote_run(run_id="trun_manual")
        assert promoted["draft_id"] == "trd_skillopt"
        assert drafts.value[0]["source"] == "team-construction:skillopt-sleep"
        assert drafts.value[0]["status"] == "pending"

        routine = await app.create_routine(
            name="research-daily", skill="research", taskset_id="tset_research",
            backend="mock", hour=3, minute=17,
        )
        assert routine["routine"]["authority_ceiling"] == "propose"
        assert provider.scheduled == 1
        try:
            await app.create_routine(
                name="research-second", skill="research", taskset_id="tset_research",
            )
        except ValueError:
            pass
        else:
            raise AssertionError("two routines cannot own one provider workspace cron")
        disabled = await app.disable_routine("trt_daily")
        assert disabled["routine"]["status"] == "disabled" and provider.unscheduled == 1
        restored = await app.restore_routine("trt_daily")
        assert restored["routine"]["status"] == "active" and provider.scheduled == 2
        assert app.list_providers()["providers"][0]["adopt_exposed"] is False


def main() -> int:
    asyncio.run(check())
    print("Team Ops: reviewed evidence, stage-only promotion, and provider-owned routine pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
