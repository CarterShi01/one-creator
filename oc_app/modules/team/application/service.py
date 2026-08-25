"""Team catalog queries and Squad/DraftDecision use cases."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass

import yaml

from ..api.types import HandDescriptor, ProfileDescriptor, ResourceDescriptor
from ..domain import (
    change_squad, decide_draft, matches, parse_selector,
    project_slug, validate_draft,
)
from .ports import DraftRepository, ProfileCatalog, SquadRepository


@dataclass(frozen=True, slots=True)
class TeamActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


@dataclass(slots=True)
class TeamApplication:
    catalog: ProfileCatalog
    squads: SquadRepository
    drafts: DraftRepository
    actor: Callable[[], TeamActor]
    clock: Callable[[], str]
    draft_id: Callable[[], str] = lambda: "trd_" + secrets.token_hex(10)

    def profile_descriptors(self) -> tuple[ProfileDescriptor, ...]:
        """Typed declaration view for peer modules; never expose Role objects."""
        return self.catalog.profiles()

    def hand_descriptors(self) -> tuple[HandDescriptor, ...]:
        """Typed runtime-type declarations for Infra/Distribution validation."""
        return self.catalog.hands()

    def list_roster(self) -> dict:
        rows = [profile.to_dict() for profile in self.catalog.profiles()]
        return {"count": len(rows), "roles": rows}

    def get_role(self, name: str) -> dict:
        for profile in self.catalog.profiles():
            if profile.name == name:
                return profile.to_dict()
        raise KeyError(name)

    def list_resources(self, kind: str = "") -> dict:
        seen: dict[tuple[str, str], ResourceDescriptor] = {}
        for profile in self.catalog.profiles():
            for name in profile.skills:
                seen.setdefault(("skill", name), ResourceDescriptor(name, "skill"))
            for name in profile.connectors:
                seen.setdefault(("mcp", name), ResourceDescriptor(name, "mcp"))
            for name in profile.plugins:
                seen.setdefault(("cc-plugin", name), ResourceDescriptor(
                    name, "cc-plugin", hand="claude-code"))
        rows = [seen[key].to_dict() for key in sorted(seen)
                if not kind or key[0] == kind]
        return {"count": len(rows), "resources": rows}

    def scope_roster(self, selector: str) -> dict:
        ast = parse_selector(selector)
        rows = [profile.to_dict() for profile in self.catalog.profiles()
                if matches(ast, {"name": profile.name, "hand": profile.hand,
                                 "division": profile.division, "project": profile.project})]
        return {"count": len(rows), "roles": rows}

    def list_hands(self) -> dict:
        return {"hands": [hand.to_dict() for hand in self.catalog.hands()]}

    def get_squad(self, project: str) -> dict:
        slug = self._project_scope(project)
        return self.squads.get(slug)

    def set_squad(self, project: str, kind: str = "profile",
                  enable: list[str] | None = None,
                  disable: list[str] | None = None) -> dict:
        slug = self._project_scope(project)
        enabled = self.squads.update(
            slug, lambda current: change_squad(current, kind, enable, disable)
        )
        return {"project": slug, "kind": kind, "enabled": enabled}

    def create_draft(self, *, kind: str, title: str, reason: str, name: str,
                     target_scope: str, body: str, effect: str = "",
                     project: str = "one-creator") -> dict:
        validate_draft(name=name, target_scope=target_scope, body=body)
        actor = self.actor()
        row = {"draft_id": self.draft_id(), "kind": str(kind), "status": "pending",
               "title": str(title or name), "reason": str(reason or ""),
               "effect": str(effect or ""), "name": name, "target_scope": target_scope,
               "body": str(body), "source": "cockpit", "created_by": actor.principal_id,
               "project": str(project), "created_at": self.clock(), "decision": None}
        rows = self.drafts.rows(); rows.append(row); self.drafts.save(rows)
        return {"ok": True, "draft": self._public_draft(row)}

    def list_drafts(self, status: str = "pending") -> dict:
        rows = [row for row in self.drafts.rows() if not status or row.get("status") == status]
        return {"ok": True, "count": len(rows),
                "drafts": [self._public_draft(row) for row in rows]}

    def get_draft(self, draft_id: str) -> dict:
        row = next((row for row in self.drafts.rows() if row.get("draft_id") == draft_id), None)
        return ({"ok": True, "draft": self._public_draft(row, detail=True)} if row
                else {"ok": False, "error": "not_found"})

    def decide_draft(self, *, draft_id: str, decision: str,
                     note: str | None = None) -> dict:
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("founder role is required")
        rows = self.drafts.rows()
        index = next((index for index, row in enumerate(rows)
                      if row.get("draft_id") == draft_id), None)
        if index is None:
            return {"ok": False, "error": "not_found"}
        if rows[index].get("status") != "pending":
            return {"ok": False, "error": "not_pending"}
        if decision == "approve" and not isinstance(yaml.safe_load(rows[index]["body"]), dict):
            raise ValueError("Team draft body must be a YAML mapping")
        updated = decide_draft(rows[index], decision=decision,
                               decided_by=actor.principal_id, at=self.clock(), note=note)
        rows[index] = updated; self.drafts.save(rows)
        result = (updated.get("decision") or {}).get("result")
        return {"ok": True, "draft_id": draft_id, "result": result,
                "draft": self._public_draft(updated)}

    def placements(self) -> dict[str, tuple[str, tuple[str, ...]]]:
        return {profile.name: (profile.hand, profile.fallback_hands)
                for profile in self.catalog.profiles()}

    def _project_scope(self, project: str) -> str:
        slug = project_slug(project)
        actor = self.actor()
        if not actor.founder and slug not in actor.allowed_projects:
            raise PermissionError("caller is not scoped to this project Team selection")
        return slug

    @staticmethod
    def _public_draft(row: dict, detail: bool = False) -> dict:
        value = dict(row)
        if not detail and value.get("body"):
            value["body_preview"] = str(value.pop("body"))[:1200]
        return value


__all__ = ["TeamActor", "TeamApplication"]
