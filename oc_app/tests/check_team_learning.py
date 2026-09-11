"""Behavior contract for scheduled Session learning and recommendation triage."""

import asyncio
from pathlib import Path
import tempfile

from oc_app.modules.team.adapters.learning_filesystem import LearningRepository
from oc_app.modules.team.application.learning import TeamLearning
from oc_app.modules.team.application.service import TeamActor
from oc_app.tests.team_sql_fixture import initialize


class Sessions:
    async def list_sessions(self):
        return {"sessions": {"data": [{"id": "oc_cockpit_alpha", "title": "Research"}]}}

    async def get_session(self, session_id):
        assert session_id == "oc_cockpit_alpha"
        return {"session": {"session": {"messages": [
            {"role": "user", "content": "Every paper review repeats source verification."},
            {"role": "assistant", "content": "I checked the publisher and repository separately."},
        ]}}}


class Scheduler:
    def __init__(self): self.controls = []
    def descriptor(self):
        return {"name": "hermes-team-ops", "status": "configured", "resident": False}
    def create_learning_schedule(self, **command):
        assert command["schedule"] == "15 3 * * 2"
        assert "collect-learning-evidence" in command["prompt"]
        return {"id": "abc123def456", "next_run_at": "2026-09-08T03:15:00Z"}
    def control_learning_schedule(self, job_id, action):
        self.controls.append((job_id, action))
        return {"id": job_id, "next_run_at": None if action == "pause" else "later"}


class Constructions:
    def __init__(self): self.commands = []
    async def start_acquisition(self, **command):
        self.commands.append(command)
        return {"task": {"task_id": "ta_" + "a" * 24}}


async def rejected(call, error=ValueError):
    try:
        value = call()
        if asyncio.iscoroutine(value): await value
    except error:
        return
    raise AssertionError("operation should have been rejected")


async def check():
    with tempfile.TemporaryDirectory() as temp:
        permissions = {"team.optimize"}
        actor = lambda: TeamActor("founder", permissions=frozenset(permissions))
        scheduler, constructions = Scheduler(), Constructions()
        app = TeamLearning(repository=LearningRepository(factory=initialize(Path(temp) / 'team.db').relational), sessions=Sessions(),
            scheduler=scheduler, constructions=constructions, actor=actor,
            clock=lambda: "2026-09-05T00:00:00Z")
        created = app.create_task(title="Session pattern learning", objective="Find repeated capability gaps",
            cadence="weekly", hour=3, minute=15, weekday=2,
            authorization="Founder authorizes ongoing analysis of owned Cockpit sessions.")
        task_id = created["task"]["task_id"]
        assert created["task"]["provider_job_id"] == "abc123def456"
        assert created["task"]["timezone"] == "Asia/Shanghai"
        batch = await app.collect_evidence(task_id)
        assert batch["batch"]["status"] == "ready" and len(batch["evidence"]) == 1
        retried = await app.collect_evidence(task_id)
        assert retried["resumed"] is True
        assert retried["batch"]["batch_id"] == batch["batch"]["batch_id"]
        assert retried["evidence"] == batch["evidence"]
        submitted = app.submit_recommendations(task_id=task_id,
            batch_id=batch["batch"]["batch_id"], recommendations=[{
                "title": "Add paper-source verification Skill",
                "rationale": "oc_cockpit_alpha repeats the same verification steps.",
                "target_ref": "role:researcher",
            }])
        recommendation_id = submitted["recommendation_ids"][0]
        repeated = await app.collect_evidence(task_id)
        assert repeated["batch"]["status"] == "skipped" and not repeated["evidence"]
        await rejected(lambda: app.decide_recommendation(recommendation_id=recommendation_id,
            action="build", reason="Useful repeated pattern"), PermissionError)
        permissions.add("team.govern")
        decision = await app.decide_recommendation(recommendation_id=recommendation_id,
            action="build", reason="Useful repeated pattern")
        assert decision["recommendation"]["status"] == "building"
        assert constructions.commands[0]["target_role"] == "researcher"
        assert constructions.commands[0]["request_key"] == "learning:" + recommendation_id
        paused = app.control_task(task_id=task_id, action="pause")
        assert paused["task"]["status"] == "paused"
        await rejected(lambda: app.collect_evidence(task_id))
        assert app.overview()["scheduler"]["resident"] is False


if __name__ == "__main__":
    asyncio.run(check())
    print("Team background learning: schedule, bounded evidence, dedupe, triage and isolation pass")
