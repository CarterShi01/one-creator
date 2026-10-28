"""Functional governance smoke against an independently running ExpertCompose."""

from __future__ import annotations

import os
from types import SimpleNamespace

from oc_app.modules.team.adapters import (
    ExpertComposeTeamWriter,
    expertcompose_catalog_loader,
)
from oc_app.modules.team.application import TeamActor, TeamApplication


class Drafts:
    def __init__(self) -> None:
        self.value: list[dict] = []

    def rows(self) -> list[dict]:
        return [dict(row) for row in self.value]

    def save(self, rows: list[dict]) -> None:
        self.value = [dict(row) for row in rows]


def main() -> int:
    base_url = os.environ["OC_EXPERTCOMPOSE_URL"]
    project_id = os.environ.get("OC_EXPERTCOMPOSE_PROJECT_ID", "one-creator-team")
    scope_ref = os.environ["OC_EXPERTCOMPOSE_SCOPE_REF"]
    token = os.environ.get("OC_EXPERTCOMPOSE_TOKEN", "")
    loader = expertcompose_catalog_loader(
        base_url=base_url,
        scope_refs=(scope_ref,),
        token=token,
        retries=0,
    )
    before = loader()
    writer = ExpertComposeTeamWriter(
        base_url=base_url,
        project_id=project_id,
        scope_ref=scope_ref,
        token=token,
        retries=0,
    )
    drafts = Drafts()
    application = TeamApplication(
        SimpleNamespace(),
        drafts,
        actor=lambda: TeamActor(
            "integration-governor",
            permissions=frozenset({"team.govern", "team.optimize"}),
        ),
        clock=lambda: "2026-10-28T16:00:00Z",
        expertcompose=writer,
    )
    body = """proposal:
  schema: oc.team-capability-change/1
  operation: improve
  capability:
    kind: skill
    name: research
    description: Research with explicit source provenance.
  target:
    role: researcher
  adaptation:
    instructions: Preserve exact source provenance and label every inference.
    status: prepared
"""
    created = application.create_draft(
        kind="skill",
        title="Improve research provenance",
        reason="The target-Hand validation passed.",
        name="research",
        target_scope="resource",
        body=body,
        effect="Tighten the existing research Skill.",
        source="team-construction:external-governance-smoke",
    )
    draft = application.get_draft(created["draft"]["draft_id"])["draft"]
    assert draft["expertcompose"]["status"] == "draft"
    approved = application.decide_draft(
        draft_id=draft["draft_id"],
        decision="approve",
        note="External governance acceptance",
    )
    assert approved["draft"]["status"] == "approved"
    release_id = approved["draft"]["expertcompose"]["release_id"]
    assert release_id.startswith("rel_")
    after = loader()
    assert after["blueprint_id"] != before["blueprint_id"]
    assert after["status"] == "approved"
    print(
        "OC external ExpertCompose governance: "
        f"Blueprint review, publication, and ScopeBinding switch pass; release={release_id}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
