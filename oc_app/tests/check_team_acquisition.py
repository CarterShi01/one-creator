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
from oc_app.modules.team.application.service import TeamActor, TeamApplication
from oc_app.modules.team.providers.capability_checks import CapabilityCheckers
from oc_app.modules.team.providers.discovery import DiscoverySources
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
    assert "start-capability-trial" not in {tool.name for tool in develop.tools}

    with tempfile.TemporaryDirectory() as temp:
        permissions = set()
        actor = lambda: TeamActor("founder", permissions=frozenset(permissions))
        drafts, sources = Drafts(), Sources()
        team_api = TeamApplication(Catalog(), drafts, actor=actor, clock=lambda: "2026-09-05T00:00:00Z")
        repository = AcquisitionRepository(Path(temp))
        def app(): return TeamAcquisition(repository=repository, sources=sources, checkers=Checkers(),
                    team=team_api, actor=actor, clock=lambda: "2026-09-05T00:00:00Z")
        service = app()
        await rejected(lambda: service.create_acquisition(brief="Need papers"), PermissionError)
        permissions.add("team.optimize")
        created = service.create_acquisition(brief="Need papers", goal="introduce", title="Add paper tracking")
        ident = created["task"]["task_id"]
        assert created["task"]["stage"] == "inspect"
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
        await rejected(lambda: service.promote_capability(task_id=ident, candidate_id=cid,
            name="paper", body="kind: skill", evidence="checked"), PermissionError)
        permissions.add("team.govern")
        result = service.promote_capability(task_id=ident, candidate_id=cid, name="paper",
            body="kind: skill\nbind_to: researcher", evidence="Compared source and ran static checks")
        service.promote_capability(task_id=ident, candidate_id=cid, name="paper",
            body="kind: changed", evidence="same pinned source")
        assert len(drafts.value) == 1 and drafts.value[0]["status"] == "pending"
        body = yaml.safe_load(drafts.value[0]["body"])
        assert body["provenance"]["sha256"] == digest and body["checks"][0]["provider"] == "scanner"
        assert result["draft_id"] == drafts.value[0]["draft_id"]

    descriptors = CapabilityCheckers(skills_ref="/missing", skill_scanner="/missing").descriptors()
    assert all(row["status"] == "unavailable" for row in descriptors)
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
