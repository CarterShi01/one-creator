"""Behavior contract for broad Team capability construction and open-tool checks."""

import asyncio
import base64
from pathlib import Path
import tempfile
from unittest.mock import patch

import yaml

from oc_app.capabilities.team.ops import TeamOps
from oc_app.capabilities.team.role import Team
from oc_app.modules.team.adapters.acquisition_filesystem import AcquisitionRepository
from oc_app.modules.team.application.acquisition import TeamAcquisition
from oc_app.modules.team.application.ops_service import TeamOpsApplication
from oc_app.modules.team.application.service import TeamActor, TeamApplication
from oc_app.modules.team.providers.capability_checks import CapabilityCheckers
from oc_app.modules.team.providers.capability_registry import (
    CapabilityCheckerAdapter, CapabilityCheckerRegistry,
)
from oc_app.modules.team.providers.discovery import DiscoverySources
from oc_app.modules.team.providers.discovery import (
    DiscoverySourceAdapter, DiscoverySourceRegistry,
)
from oc_app.modules.team.providers.discovery.public_http import public_url, read_public


class Catalog:
    def profiles(self): return ()


class Drafts:
    def __init__(self): self.value = []
    def rows(self): return self.value
    def save(self, rows): self.value = rows


class Sources:
    fetches = 0
    unsafe = False
    def descriptors(self): return [{"id": "curated", "search": True, "status": "ready"},
                                    {"id": "broken", "search": True, "status": "ready"}]
    async def search(self, source, query, kind):
        if source == "broken": raise RuntimeError("source unavailable")
        return [{"source": "curated", "locator": "package", "kind": "skill", "name": "Paper tracking",
                 "description": "Track papers", "url": "https://example.org/SKILL.md", "metadata": {}}]
    async def resolve(self, item):
        self.fetches += 1
        path = "../outside" if self.unsafe else "SKILL.md"
        return {"files": {path: base64.b64encode(b"---\nname: paper\ndescription: Track papers\n---\nUse primary sources.").decode()}, "revision": "abc123"}


class Checkers:
    def descriptors(self): return [{"id": "scanner", "status": "ready"}]
    def run(self, candidate):
        assert candidate["digest"]
        return [{"provider": "scanner", "status": "passed", "summary": "no high findings"}]


class Collaborator:
    def __init__(self): self.calls = 0
    def start_turn(self, **command):
        self.calls += 1
        return {"run_id": "run_" + "9" * 32, "status": "queued",
                "metadata": {"team_task_id": command["task_id"]}}


async def rejected(call, error=ValueError):
    try:
        value = call()
        if asyncio.iscoroutine(value): await value
    except error:
        return
    raise AssertionError("operation should have been rejected")


async def check():
    team = Team()
    operations = [role for role in team.children if role.name == "ops"]
    assert len(operations) == 1 and isinstance(operations[0], TeamOps)
    assert not any(role.name in {"team-manager", "team-builder"} for role in team.children)
    discover = next(role for role in operations[0].children if role.name == "discover")
    develop = next(role for role in operations[0].children if role.name == "develop")
    assert "search-capabilities" in {tool.name for tool in discover.tools}
    assert "check-capability" in {tool.name for tool in develop.tools}
    assert {"prepare-capability-change", "record-target-validation", "submit-capability-change"} <= {
        tool.name for tool in develop.tools}
    assert "start-capability-trial" not in {tool.name for tool in develop.tools}

    with tempfile.TemporaryDirectory() as temp:
        permissions = set()
        actor = lambda: TeamActor("founder", permissions=frozenset(permissions))
        drafts, sources = Drafts(), Sources()
        team_api = TeamApplication(Catalog(), drafts, actor=actor, clock=lambda: "2026-09-05T00:00:00Z")
        repository = AcquisitionRepository(Path(temp))
        def app(): return TeamAcquisition(repository=repository, sources=sources, checkers=Checkers(),
                    team=team_api, actor=actor, clock=lambda: "2026-09-05T00:00:00Z",
                    target_receipts=lambda ref: {"ref": ref, "status": "idle",
                        "agent_ref": "claude-code", "host_ref": "local"})
        service = app()
        await rejected(lambda: service.create_acquisition(brief="Need papers"), PermissionError)
        permissions.add("team.optimize")
        created = service.create_acquisition(brief="Need papers", goal="introduce",
            title="Add paper tracking", request_key="request-1")
        ident = created["task"]["task_id"]
        assert created["task"]["stage"] == "inspect" and created["created"] is True
        duplicate = service.create_acquisition(brief="Need papers", request_key="request-1")
        assert duplicate["task"]["task_id"] == ident and duplicate["created"] is False
        bound = service.bind_assistant_run(task_id=ident, run_id="run_" + "1" * 32, status="queued")
        assert bound["task"]["assistant"]["active_run_id"] == "run_" + "1" * 32
        await rejected(lambda: service.create_acquisition(brief="Need papers", goal="unknown"))
        result = await service.search_capabilities(task_id=ident, query="papers", sources=["curated", "broken"])
        candidate = result["task"]["candidates"][0]
        cid = candidate["candidate_id"]
        assert result["task"]["searches"][0]["sources"][1]["status"] == "failed"
        assert app().get_acquisition(ident)["task"]["candidates"][0]["candidate_id"] == cid
        await service.search_capabilities(task_id=ident, query="papers", sources=["curated"])
        assert len(service.get_acquisition(ident)["task"]["candidates"]) == 1
        sources.unsafe = True
        await rejected(lambda: service.stage_capability(task_id=ident, candidate_id=cid))
        sources.unsafe = False
        staged = await service.stage_capability(task_id=ident, candidate_id=cid)
        digest = staged["task"]["candidates"][0]["digest"]
        await service.stage_capability(task_id=ident, candidate_id=cid)
        assert sources.fetches == 2, "a pinned snapshot must not fetch moving upstream again"
        checked = await service.check_capability(task_id=ident, candidate_id=cid)
        assert checked["task"]["candidates"][0]["checks"][0]["status"] == "passed"
        prepared = service.prepare_change(
            task_id=ident, candidate_id=cid, name="paper-tracking",
            description="Track primary paper sources", expected_revision=checked["task"]["revision"],
            request_key="prepare-1")
        change = prepared["change"]
        assert change["proposal"]["source"]["sha256"] == digest
        assert "paper-tracking" in change["body"] and prepared["created"] is True
        await rejected(lambda: service.prepare_change(
            task_id=ident, candidate_id=cid, name="paper-tracking",
            description="stale", expected_revision=checked["task"]["revision"]))
        validation = service.record_target_validation(
            task_id=ident, change_id=change["change_id"],
            expected_revision=prepared["task"]["revision"], target_hand="claude-code",
            provider_run_ref="omnigent-run://paper-check-1", outcome="passed",
            summary="Completed the representative paper verification task",
            evidence_refs=["omnigent-session://paper-check-1/output"])
        submitted = service.submit_change(
            task_id=ident, change_id=change["change_id"],
            expected_revision=validation["task"]["revision"], request_key="submit-1")
        assert submitted["task"]["stage"] == "review"
        assert drafts.value[0]["source"] == "team-construction:" + ident
        resubmitted = service.submit_change(
            task_id=ident, change_id=change["change_id"],
            expected_revision=submitted["task"]["revision"], request_key="submit-retry")
        assert resubmitted["draft_id"] == submitted["draft_id"] and len(drafts.value) == 1
        result = service.promote_capability(task_id=ident, candidate_id=cid, name="paper",
            body="kind: skill\nbind_to: researcher", evidence="Compared source and ran static checks")
        service.promote_capability(task_id=ident, candidate_id=cid, name="paper",
            body="kind: skill\nbind_to: researcher", evidence="Compared source and ran static checks")
        changed = service.promote_capability(task_id=ident, candidate_id=cid, name="paper",
            body="kind: skill\nbind_to: analyst", evidence="Changed target after review")
        assert len(drafts.value) == 3 and all(row["status"] == "pending" for row in drafts.value)
        await rejected(lambda: team_api.decide_draft(
            draft_id=result["draft_id"], decision="approve"), PermissionError)
        permissions.add("team.govern")
        assert team_api.decide_draft(draft_id=result["draft_id"], decision="approve")["ok"]
        body = yaml.safe_load(drafts.value[1]["body"])
        assert body["provenance"]["sha256"] == digest and body["checks"][0]["provider"] == "scanner"
        assert result["draft_id"] == drafts.value[1]["draft_id"]
        assert changed["draft_id"] == drafts.value[2]["draft_id"]
        events = service.get_acquisition(ident)["task"]["events"]
        assert [row["sequence"] for row in events] == sorted({row["sequence"] for row in events})

        collaborator = Collaborator()
        operations = TeamOpsApplication(
            catalog=Catalog(), team=team_api, repository=None, provider=None,
            provider_root=Path(temp), actor=actor,
            clock=lambda: "2026-09-05T00:00:00Z",
            acquisition=service, collaborator=collaborator,
        )
        started = await operations.start_acquisition(
            brief="Add source checking", request_key="start-once")
        restarted = await operations.start_acquisition(
            brief="Add source checking", request_key="start-once")
        assert started["task"]["assistant"]["active_run_id"] == "run_" + "9" * 32
        assert restarted["task"]["task_id"] == started["task"]["task_id"]
        assert collaborator.calls == 1
        paused = await operations.control_acquisition(
            task_id=started["task"]["task_id"], action="pause",
            expected_revision=restarted["task"]["revision"],
            controller_generation=restarted["task"]["controller_generation"])
        assert paused["task"]["status"] == "paused" and collaborator.calls == 1
        resumed = await operations.control_acquisition(
            task_id=started["task"]["task_id"], action="resume",
            expected_revision=paused["task"]["revision"],
            controller_generation=paused["task"]["controller_generation"])
        assert resumed["task"]["status"] == "active" and collaborator.calls == 2
        await operations.start_team_assistant_turn(
            task_id=started["task"]["task_id"], message="Only reuse tools already connected")
        continued = service.get_acquisition(started["task"]["task_id"])["task"]
        assert continued["requirements"][-1]["text"] == "Only reuse tools already connected"
        assert collaborator.calls == 3

    descriptors = CapabilityCheckers(skills_ref="/missing", skill_scanner="/missing").descriptors()
    assert next(row for row in descriptors if row["id"] == "oc-bundle-structure")["status"] == "ready"
    assert all(row["status"] == "unavailable" for row in descriptors
               if row["id"] != "oc-bundle-structure")
    custom_checks = CapabilityCheckerRegistry()
    custom_checks.register(CapabilityCheckerAdapter(
        "fixture-license", "Fixture license check", "contract fixture", "1",
        frozenset({"skill"}), lambda _root, _candidate: {
            "provider": "fixture-license", "status": "passed", "summary": "compatible"},
    ))
    assert CapabilityCheckers(registry=custom_checks).descriptors()[0]["id"] == "fixture-license"
    custom_sources = DiscoverySourceRegistry()
    async def search_fixture(query, kind):
        return [{"source": "fixture-market", "locator": query, "kind": kind,
                 "name": query, "description": "fixture", "url": "", "metadata": {}}]
    custom_sources.register(DiscoverySourceAdapter(
        "fixture-market", "Fixture market", search_fixture, None))
    fixture_discovery = DiscoverySources(
        hermes=type("FixtureHermes", (), {"descriptor": lambda self: {"status": "unavailable"}})(),
        registry=custom_sources)
    assert (await fixture_discovery.search("fixture-market", "papers", "skill"))[0]["name"] == "papers"
    class NoHermes:
        def descriptor(self): return {"status": "unavailable"}
    curated = await DiscoverySources(hermes=NoHermes()).search("team-curated", "agency", "role")
    assert curated[0]["name"] == "agency-agents"
    assert curated[0]["url"] == "https://github.com/msitarzewski/agency-agents"
    for url in ["file:///etc/passwd", "http://localhost", "https://user:password@example.org/", "https://example.org:444/"]:
        await rejected(lambda: public_url(url))
    with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]):
        await rejected(lambda: read_public("https://example.org/private"))


if __name__ == "__main__":
    asyncio.run(check())
    print("Team capability construction: Role, sources, pinning, open checks, governance and draft pass")
