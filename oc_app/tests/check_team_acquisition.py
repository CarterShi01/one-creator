"""Behavior contract for broad Team capability construction and open-tool checks."""

import asyncio
import base64
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import yaml

from oc_app.capabilities.team.ops import TeamOps
from oc_app.capabilities.team.acquisition_tools import StartAcquisition, _agent_projection
from oc_app.capabilities.team.role import Team
from oc_app.modules.team.adapters.acquisition_filesystem import AcquisitionRepository
from oc_app.tests.team_sql_fixture import initialize
from oc_app.modules.team.adapters.sql_state import SqlDraftRepository, TeamSession
from oc_app.modules.team.application.acquisition import TeamAcquisition
from oc_app.modules.team.application.ops_service import TeamOpsApplication
from oc_app.modules.team.application.service import TeamActor, TeamApplication
from oc_app.modules.team.api.types import ProfileDescriptor
from oc_app.modules.team.providers.capability_checks import CapabilityCheckers
from oc_app.modules.team.providers.capability_registry import (
    CapabilityCheckerAdapter, CapabilityCheckerRegistry,
    CapabilityExecutionAdapter, CapabilityExecutionRegistry,
)
from oc_app.modules.team.providers.discovery import DiscoverySources
from oc_app.modules.team.providers.discovery import (
    DiscoverySourceAdapter, DiscoverySourceRegistry,
)
from oc_app.modules.team.providers.discovery.public_http import public_url, read_public


class Catalog:
    def profiles(self): return ()


class InternalCatalog:
    def profiles(self):
        return (ProfileDescriptor(name="researcher", hand="claude-code", project="*",
            division="research", model="", description="Research role",
            skills=("existing-skill",)),)
    def profile_body(self, name):
        return b"class Researcher: skills = ['existing-skill']" if name == "researcher" else None
    def skill_body(self, name):
        return b"---\nname: existing-skill\n---\nCurrent method." if name == "existing-skill" else None


class Drafts(SqlDraftRepository):
    @property
    def value(self): return self.rows()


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
        if item["locator"] == "https://example.org/pack":
            return {"files": {"repository.json": base64.b64encode(b"{}").decode()},
                    "revision": "pack-sha", "kind": "plugin",
                    "materialization": "component-catalog",
                    "components": [{"component_id": "skill_tdd", "name": "tdd",
                        "kind": "skill", "root": "skills/tdd",
                        "files": ["skills/tdd/SKILL.md"], "maturity": "published"}]}
        path = "../outside" if self.unsafe else "SKILL.md"
        return {"files": {path: base64.b64encode(b"---\nname: paper\ndescription: Track papers\n---\nUse primary sources.").decode()}, "revision": "abc123"}
    async def resolve_component(self, item, component):
        assert component["component_id"] == "skill_tdd"
        return {"files": {"SKILL.md": base64.b64encode(
                    b"---\nname: tdd\ndescription: Test first\n---\nUse red-green-refactor.").decode()},
                "revision": item["revision"], "materialization": "component",
                "kind": "skill", "selected_component": {
                    "component_id": component["component_id"], "name": "tdd",
                    "kind": "skill", "root": component["root"]}}


class Checkers:
    def descriptors(self): return [{"id": "scanner", "status": "ready"}]
    def run(self, candidate):
        assert candidate["digest"]
        return [{"provider": "scanner", "status": "passed", "summary": "no high findings"}]


class Collaborator:
    def __init__(self): self.calls, self.runs = 0, {}
    def start_turn(self, **command):
        self.calls += 1
        run_id = "run_" + str(self.calls) * 32
        value = {"run_id": run_id, "status": "queued",
                 "session_id": "oc_team_" + command["task_id"],
                 "metadata": {"team_task_id": command["task_id"],
                              "controller_generation": command["controller_generation"]}}
        self.runs[run_id] = value
        return value
    def run(self, run_id): return self.runs[run_id]
    def stop(self, run_id): return {**self.runs[run_id], "status": "cancelled"}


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
    assert {"prepare-capability-change", "record-target-validation", "submit-capability-change",
            "close-capability-construction"} <= {
        tool.name for tool in develop.tools}
    assert "start-capability-trial" not in {tool.name for tool in develop.tools}
    assert "refine-capability-construction" in {tool.name for tool in discover.tools}

    with tempfile.TemporaryDirectory() as temp:
        permissions = set()
        actor = lambda: TeamActor("founder", permissions=frozenset(permissions))
        factory = initialize(Path(temp) / 'team.db').relational
        session = TeamSession(factory)
        drafts, sources = Drafts(factory=factory, session=session), Sources()
        team_api = TeamApplication(Catalog(), drafts, actor=actor, clock=lambda: "2026-09-05T00:00:00Z")
        repository = AcquisitionRepository(factory=factory, session=session)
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
        refined = service.refine_goal(task_id=ident, goal="improve",
            expected_revision=bound["task"]["revision"], controller_generation=1,
            title="Improve paper tracking")
        assert refined["task"]["goal"] == "improve" and refined["changed"] is True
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

        pack_task = service.create_acquisition(brief="Choose one skill from a pack")["task"]
        imported_pack = service.import_capability(task_id=pack_task["task_id"],
            url="https://example.org/pack", kind="repository")["task"]
        pack_candidate = imported_pack["candidates"][0]
        catalogued = await service.stage_capability(task_id=pack_task["task_id"],
            candidate_id=pack_candidate["candidate_id"])
        assert catalogued["task"]["candidates"][0]["status"] == "catalogued"
        compact = _agent_projection(catalogued)
        compact_candidate = compact["task"]["candidates"][0]
        assert "files" not in compact_candidate
        assert "files" not in compact_candidate["components"][0]
        assert compact_candidate["components"][0]["component_id"] == "skill_tdd"
        assert len(json.dumps(compact, ensure_ascii=False)) < 8_000
        selected = await service.stage_capability(task_id=pack_task["task_id"],
            candidate_id=pack_candidate["candidate_id"], component_id="skill_tdd")
        selected_candidate = selected["task"]["candidates"][0]
        assert selected_candidate["kind"] == "skill"
        assert selected_candidate["selected_component"]["name"] == "tdd"
        assert selected_candidate["files"][0]["path"] == "SKILL.md"

        # A direct public GitHub URL uses the same component protocol as a
        # GitHub search result. This is the mattpocock/skills acceptance shape:
        # first catalogue the pack, then pin only the selected Skill files.
        real_sources = DiscoverySources(hermes=SimpleNamespace(
            descriptor=lambda: {"status": "unavailable"}))
        real_service = TeamAcquisition(repository=repository, sources=real_sources,
            checkers=Checkers(), team=team_api, actor=actor,
            clock=lambda: "2026-09-05T00:00:00Z")
        real_task = real_service.create_acquisition(
            brief="引入 mattpocock/skills 中适合团队的 Skill")["task"]
        real_import = real_service.import_capability(task_id=real_task["task_id"],
            url="https://github.com/mattpocock/skills", kind="repository")["task"]
        real_candidate = real_import["candidates"][0]
        source_sha = "3" * 40

        def github_json(url):
            if "/commits/" in url:
                return {"sha": source_sha}
            if "/git/trees/" in url:
                return {"tree": [
                    {"type": "blob", "path": "skills/tdd/SKILL.md"},
                    {"type": "blob", "path": "skills/tdd/agents/openai.yaml"},
                    {"type": "blob", "path": "skills/research/SKILL.md"},
                ]}
            return {"full_name": "mattpocock/skills", "description": "Skills For Real Engineers",
                    "html_url": "https://github.com/mattpocock/skills", "license": {"spdx_id": "MIT"}}

        with patch("oc_app.modules.team.providers.discovery.sources.read_json",
                   side_effect=github_json), patch(
                   "oc_app.modules.team.providers.discovery.sources.read_public",
                   return_value=b"---\nname: tdd\ndescription: Test first\n---\n"):
            real_catalogue = await real_service.stage_capability(
                task_id=real_task["task_id"], candidate_id=real_candidate["candidate_id"])
            catalogue_candidate = real_catalogue["task"]["candidates"][0]
            assert catalogue_candidate["status"] == "catalogued"
            assert catalogue_candidate["metadata"]["repository"] == "mattpocock/skills"
            tdd_component = next(component for component in catalogue_candidate["components"]
                                 if component["name"] == "tdd")
            real_selected = await real_service.stage_capability(
                task_id=real_task["task_id"], candidate_id=real_candidate["candidate_id"],
                component_id=tdd_component["component_id"])
        pinned = real_selected["task"]["candidates"][0]
        assert pinned["revision"] == source_sha and pinned["kind"] == "skill"
        assert {row["path"] for row in pinned["files"]} == {"SKILL.md", "agents/openai.yaml"}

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
        first_run = "run_" + "1" * 32
        assert started["task"]["assistant"]["active_run_id"] == first_run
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
        second_run = "run_" + "2" * 32
        stale = await operations.get_team_assistant_run(
            task_id=started["task"]["task_id"], run_id=first_run)
        assert stale["run"]["superseded"] is True
        assert service.get_acquisition(started["task"]["task_id"])["task"][
            "assistant"]["active_run_id"] == second_run
        await operations.start_team_assistant_turn(
            task_id=started["task"]["task_id"], message="Only reuse tools already connected")
        continued = service.get_acquisition(started["task"]["task_id"])["task"]
        assert continued["requirements"][-1]["text"] == "Only reuse tools already connected"
        assert collaborator.calls == 3

        # A non-Cockpit Hand reaches the same use case through Contexture and
        # the dedicated collaborator continues the same Team-owned record.
        external_hand = StartAcquisition()
        external_hand.channels = SimpleNamespace(team_ops_api=operations)
        external_started = await external_hand.invoke(
            brief="从异构公开来源发现并引入一个能力",
            request_key="external-hand-start")
        assert external_started["task"]["created_by"] == "founder"
        assert external_started["task"]["assistant"]["active_run_id"] == "run_" + "4" * 32
        assert collaborator.calls == 4

        # Execution providers expose one generic durable-run contract and are
        # truthful about operations they cannot perform.
        execution_registry = CapabilityExecutionRegistry()
        execution_registry.register(CapabilityExecutionAdapter(
            provider_id="fixture", label="Fixture", version="1",
            operations=frozenset({"team.collaborate"}),
            input_kinds=frozenset({"team-construction"}), target_runtime="fixture",
            start=lambda command: collaborator.start_turn(**command),
            status=collaborator.run, result=collaborator.run,
        ))
        adapter = execution_registry.select("team.collaborate", "team-construction")
        assert adapter.cancel_run("run-fixture")["status"] == "unsupported"
        assert adapter.resume_run("run-fixture")["status"] == "unsupported"
        assert adapter.descriptor()["supports_cancel"] is False

        diagnosis = service.create_acquisition(brief="Check whether the source process is weak",
            goal="diagnose")["task"]
        closed = service.close_without_change(task_id=diagnosis["task_id"],
            outcome="no_change", summary="Existing process passed representative checks",
            evidence_refs=["runlog://diagnosis/representative"],
            expected_revision=diagnosis["revision"])["task"]
        assert closed["status"] == "completed" and closed["outcome"] == "no_change"
        assert [step["id"] for step in closed["steps"] if step["applicable"]] == [
            "inspect", "validate"]

        # Existing Skills and Roles use the same versioned change, real Hand
        # validation, and Draft path as a new external Skill.
        internal_team = TeamApplication(InternalCatalog(), drafts, actor=actor,
            clock=lambda: "2026-09-05T00:00:00Z")
        internal_repository = AcquisitionRepository(factory=factory, session=session)
        deliveries = []
        internal = TeamAcquisition(repository=internal_repository, sources=sources,
            checkers=Checkers(), team=internal_team, actor=actor,
            clock=lambda: "2026-09-05T00:00:00Z",
            target_receipts=lambda ref: {"ref": ref, "status": "idle",
                "agent_ref": "claude-code", "host_ref": "local"},
            delivery_receipts=lambda: deliveries)
        for goal, kind, existing_name, target_role, change_name in (
            ("improve", "skill", "existing-skill", "", "existing-skill"),
            ("equip", "role", "researcher", "researcher", "researcher"),
        ):
            task = internal.create_acquisition(brief=f"{goal} existing capability",
                goal=goal, target_role=target_role)["task"]
            prepared_internal = internal.prepare_change(task_id=task["task_id"],
                name=change_name, description=f"Concrete {goal} instructions",
                expected_revision=task["revision"], existing_kind=kind,
                existing_name=existing_name, request_key=goal)
            internal_change = prepared_internal["change"]
            assert internal_change["proposal"]["source"]["provider"] == "team-declarations"
            validated_internal = internal.record_target_validation(
                task_id=task["task_id"], change_id=internal_change["change_id"],
                expected_revision=prepared_internal["task"]["revision"],
                target_hand="claude-code", provider_run_ref=f"hand-session://{goal}",
                outcome="passed", summary=f"Representative {goal} task passed",
                evidence_refs=[f"runlog://{goal}/output"])
            submitted_internal = internal.submit_change(task_id=task["task_id"],
                change_id=internal_change["change_id"],
                expected_revision=validated_internal["task"]["revision"],
                request_key=f"submit-{goal}")
            projected = internal.get_acquisition(task["task_id"])["task"]
            assert projected["status"] == "waiting_input" and projected["stage"] == "review"
            draft_id = submitted_internal["draft_id"]
            assert internal_team.decide_draft(draft_id=draft_id, decision="approve")["ok"]
            approved_projection = internal.get_acquisition(task["task_id"])["task"]
            assert approved_projection["stage"] == "effective"
            assert approved_projection["pending_action"] == "已批准，等待实施"
            deliveries.append({"receipt_id": f"change:{goal}", "type": "change",
                "outcome": "applied", "timestamp": "2026-09-05T00:00:00Z",
                "actor": "principal://release", "target_refs": [
                    f"team://construction/{task['task_id']}", f"team://draft/{draft_id}"],
                "evidence_refs": [f"repo://one-creator/{goal}"]})
            applied_projection = internal.get_acquisition(task["task_id"])["task"]
            assert applied_projection["status"] == "active"
            assert applied_projection["pending_action"] == "已应用，等待目标环境确认"
            deliveries.append({"receipt_id": f"distribution:{goal}",
                "type": "distribution", "outcome": "verified",
                "timestamp": "2026-09-05T00:00:00Z", "actor": "principal://release",
                "target_refs": [f"team://construction/{task['task_id']}"],
                "evidence_refs": [f"runlog://{goal}/target"]})
            effective = internal.get_acquisition(task["task_id"])["task"]
            assert effective["status"] == "completed" and effective["outcome"] == "applied"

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
