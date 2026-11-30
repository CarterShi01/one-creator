"""Team catalog queries and declaration DraftDecision use cases."""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass

import yaml

from oc_app.platform.invocation.permissions import require_permission

from ..api.types import HandDescriptor, ProfileDescriptor, ResourceDescriptor, TeamRoleDescriptor
from ..domain import (
    DRAFT_SCHEMA, DRAFT_SCHEMA_V2, decide_draft, graph_draft_operations, is_candidate_member, matches, parse_graph_draft,
    parse_selector, project_slug, validate_draft,
)
from .graph_authoring import ManagedTeamAuthoring, require_managed
from .ports import DraftRepository, ProfileCatalog
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher
from oc_app.platform.owner_change_projection import ChangeRecorder


@dataclass(frozen=True, slots=True)
class TeamActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()
    permissions: frozenset[str] = frozenset()


@dataclass(slots=True)
class TeamApplication:
    catalog: ProfileCatalog
    drafts: DraftRepository
    actor: Callable[[], TeamActor]
    clock: Callable[[], str]
    authorize: Callable[[str], None] | None = None
    draft_id: Callable[[], str] = lambda: "trd_" + secrets.token_hex(10)
    managed_authoring: ManagedTeamAuthoring | None = None
    changes: ChangePublisher | None = None
    record_change: ChangeRecorder | None = None

    def _save_drafts(self, rows: list[dict], draft_id: str, *, decided: bool = False) -> None:
        self.drafts.save(rows)
        scope: dict = {"read_path": "/v1/team/draft", "query": {"draft_id": draft_id}}
        row = next((row for row in rows if row.get("draft_id") == draft_id), None)
        profiles = _draft_profiles(row) if decided and row is not None else ()
        if len(profiles) == 1:
            # A decision changes one member: its page and Activity group the change there.
            scope["profile"] = profiles[0]
        elif profiles:
            scope["profiles"] = list(profiles)
        emit_change(self.changes, "team", draft_id, scope=scope)

    def profile_descriptors(self) -> tuple[ProfileDescriptor, ...]:
        """Typed declaration view for peer modules; never expose Role objects."""
        return self.catalog.profiles()

    def hand_descriptors(self) -> tuple[HandDescriptor, ...]:
        """Typed runtime-type declarations for Infra/Distribution validation."""
        return self.catalog.hands()

    def business_role_descriptors(self) -> tuple[TeamRoleDescriptor, ...]:
        return self.catalog.business_roles()

    def list_roster(self) -> dict:
        """The members, plus the candidates (「培养中」) that pending drafts would add.

        Candidates are computed from pending ``add_profile`` / ``add_role`` drafts on every
        read; nothing is stored for them. Only a person who decides drafts sees
        them.
        """
        self.require_tenant("read")
        rows = [profile.to_dict() for profile in self.catalog.business_roles()]
        candidates = self._candidates()
        groups = {"内置": sum(row["origin"] == "builtin" for row in rows),
                  "我沉淀的": sum(row["origin"] != "builtin" for row in rows),
                  "培养中": len(candidates)}
        return {
            "count": len(rows), "roles": rows, "business_roles": rows,
            "profiles": [row for row in rows if row["assignable"]],
            "candidates": candidates, "groups": groups,
        }

    def _candidates(self) -> list[dict]:
        try:
            require_permission(self.actor().permissions, "team.govern")
        except PermissionError:
            return []
        drafts = self.drafts.rows()
        rows = []
        for draft in drafts:
            if draft.get("status") != "pending":
                continue
            try:
                spec = parse_graph_draft(str(draft.get("body") or ""))
            except ValueError:
                continue
            if spec is None or not is_candidate_member(spec):
                continue
            for operation in graph_draft_operations(spec):
                if operation["op"] not in {"add_profile", "add_role"}:
                    continue
                key = operation.get("role") or operation["profile"]
                rows.append({"name": key, "origin": "candidate", "description": operation["description"],
                             "hand": operation.get("hand", ""), "project": operation.get("project", "*"),
                             "assignable": False, "execution_profile": operation["op"] == "add_profile",
                             "group": "培养中", "status": "candidate",
                             "draft_id": draft["draft_id"], "title": operation.get("title") or key,
                             "draft_title": draft.get("title") or operation.get("title") or key,
                             "created_at": draft.get("created_at")})
        return rows

    def check_draft_body(self, body: str) -> None:
        """Refuse a draft body this Team could never apply.

        The product's managed Team translates only typed
        ``oc.team-graph-draft/1`` or bounded ``/2`` documents (its port says so with
        ``requires_typed_drafts``), so a free-form draft would wait for an
        approval that cannot happen. Without such a port (static catalogs, an
        operator port that registers explicit proposals) any non-empty body is
        still accepted.
        """
        if not getattr(self.managed_authoring, "requires_typed_drafts", False):
            return
        if parse_graph_draft(str(body or "")) is None:
            raise ValueError(
                f"Team draft body must be an {DRAFT_SCHEMA} or {DRAFT_SCHEMA_V2} YAML document "
                "(/2: base_revision and 1-10 add_role/update_role/add_skill/update_skill operations); "
                "free-form drafts cannot be approved. See the team/capture procedure for an example"
            )

    def get_role(self, name: str) -> dict:
        self.require_tenant("read")
        for profile in self.catalog.business_roles():
            if profile.name == name:
                return profile.to_dict()
        raise KeyError(name)

    def list_methods(self, *, query: str = "", limit: int = 32) -> dict:
        self.require_tenant("read")
        if not isinstance(query, str) or len(query) > 200:
            raise ValueError("method query must be at most 200 characters")
        if type(limit) is not int or not 1 <= limit <= 128:
            raise ValueError("method limit must be between 1 and 128")
        terms = query.casefold().split()
        methods = [
            row for row in self.catalog.methods()
            if all(term in f"{row.name} {row.description} {row.role}".casefold() for term in terms)
        ]
        methods.sort(key=lambda row: (row.role, row.kind, row.name, row.graph_version.node_id))
        return {
            "schema": "oc.team-methods/1", "methods": [row.to_dict() for row in methods[:limit]],
            "count": len(methods[:limit]), "truncated": len(methods) > limit,
        }

    def context_candidates(self, *, query: str = "", limit: int = 32) -> dict:
        methods = self.list_methods(query=query, limit=limit)
        return {"candidates": methods["methods"], "truncated": methods["truncated"]}

    def read_method(self, ref: str, *, graph_version: dict | None = None,
                    byte_budget: int = 262144) -> dict:
        self.require_tenant("read")
        return self.catalog.read_method(ref, graph_version=graph_version, byte_budget=byte_budget)

    def resolve_project_types(self, types: list[str]) -> dict:
        """Resolve mandatory Project Types against the current Team authority.

        Resolution only proves that every required Role exists. It never runs a
        Skill, grants a Tool, or mutates either Project or Team state.
        """
        self.require_tenant("read")
        requested = [str(value or "").strip() for value in types]
        if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?", value)
               for value in requested):
            raise ValueError("Project Types must be lowercase Team Role names")
        if len(requested) != len(set(requested)):
            raise ValueError("Project Types must not contain duplicates")
        requested = sorted(requested)
        by_name = {profile.name: profile for profile in self.catalog.business_roles()}
        required_roles = []
        unresolved = []
        for project_type in requested:
            profile = by_name.get(project_type)
            if profile is None:
                unresolved.append(project_type)
                continue
            required: dict[str, object] = {
                "type": project_type,
                "role_ref": f"team/{profile.name}",
                "name": profile.name,
                "description": profile.description,
                "skills": list(profile.skills),
                "assignable": isinstance(profile, ProfileDescriptor),
            }
            if profile.graph_version is not None:
                required["graph_version"] = profile.graph_version.to_dict()
                required["capability_ref"] = profile.graph_version.reference
            required_roles.append(required)
        return {
            "types": requested,
            "required_roles": required_roles,
            "unresolved_types": unresolved,
            "complete": not unresolved,
        }

    def list_resources(self, kind: str = "") -> dict:
        self.require_tenant("read")
        seen: dict[tuple[str, str], ResourceDescriptor] = {}
        for profile in self.catalog.business_roles():
            for name in profile.skills:
                seen.setdefault(("skill", name), ResourceDescriptor(name, "skill"))
            for name in profile.plugins if isinstance(profile, ProfileDescriptor) else ():
                seen.setdefault(("cc-plugin", name), ResourceDescriptor(
                    name, "cc-plugin", hand="claude-code"))
        rows = [seen[key].to_dict() for key in sorted(seen)
                if not kind or key[0] == kind]
        return {"count": len(rows), "resources": rows}

    def scope_roster(self, selector: str) -> dict:
        self.require_tenant("read")
        ast = parse_selector(selector)
        rows = []
        for profile in self.catalog.business_roles():
            row = profile.to_dict()
            if matches(ast, {key: row[key] for key in ("name", "hand", "division", "project")}):
                rows.append(row)
        return {"count": len(rows), "roles": rows}

    def resolve_assignment(self, project: str | None, assignee: str,
                           selector: str = "*") -> dict:
        """Resolve one Task assignee to its declared Profile and Hand.

        ``project`` is ``None`` for a Task without a Project; only Profiles
        that apply to every Project (``"*"``) serve such a Task.

        ``selector`` remains a catalog-query compatibility seam. New Task and
        Automation paths call this method without a selector; physical routing
        never depends on Team query expressions.
        """
        slug = None if project is None else self._project_scope(project)
        name = str(assignee or "").strip()
        if not name:
            raise ValueError("automatic Task requires a Team Profile assignee")
        profile = next((row for row in self.catalog.profiles() if row.name == name), None)
        if profile is None:
            raise ValueError(f"Task assignee {name!r} is not a declared Team Profile")
        if slug is None and profile.project != "*":
            raise ValueError(
                f"Team Profile {name!r} applies only to Project {profile.project!r}; "
                "a Task without a Project needs a Profile that applies to every Project"
            )
        if slug is not None and profile.project not in {"*", slug}:
            raise ValueError(
                f"Team Profile {name!r} does not apply to Project {slug!r}"
            )
        context = {
            "name": profile.name, "hand": profile.hand,
            "division": profile.division, "project": profile.project,
        }
        expression = str(selector or "").strip()
        if not expression or not matches(parse_selector(expression), context):
            raise ValueError(
                f"Team Profile {name!r} does not match automation selector {expression!r}"
            )
        return {
            "project": slug, "selector": expression,
            "profile": profile.to_dict(), "context": context,
        }

    def list_hands(self) -> dict:
        self.require_tenant("read")
        return {"hands": [hand.to_dict() for hand in self.catalog.hands()]}

    #: Who proposed a draft: a person (page or Agent on their behalf) or a
    #: knowledge-sync session (``reconciliation:<run>``).
    DRAFT_SOURCES = ("cockpit", "reconciliation:")

    def create_draft(self, *, kind: str, title: str, reason: str, name: str,
                     target_scope: str, body: str, effect: str = "",
                     project: str = "", source: str = "cockpit",
                     idempotency_key: str = "") -> dict:
        """The one way to propose a Team change; it never decides it.

        ``source`` is ``cockpit`` for a person's draft or ``reconciliation:<run>``
        for a knowledge-sync session; ``idempotency_key`` lets a repeated
        submit from the same source return the existing draft.
        """
        actor = self.actor()
        require_permission(actor.permissions, "team.govern")
        self.require_tenant("create")
        source = str(source or "cockpit")
        if source != "cockpit" and not (source.startswith("reconciliation:")
                                        and len(source) > len("reconciliation:")):
            raise ValueError("Team draft source must be cockpit or reconciliation:<run>")
        key = str(idempotency_key or "").strip()
        if len(key) > 256:
            raise ValueError("draft idempotency_key must be at most 256 characters")
        validate_draft(name=name, target_scope=target_scope, body=body)
        self.check_draft_body(body)
        rows = self.drafts.rows()
        if key:
            existing = next((row for row in rows
                             if row.get("source") == source
                             and row.get("idempotency_key") == key), None)
            if existing:
                return {"ok": True, "draft": self._public_draft(existing),
                        "deduped": True}
        row = {"draft_id": self.draft_id(), "kind": str(kind), "status": "pending",
               "title": str(title or name), "reason": str(reason or ""),
               "effect": str(effect or ""), "name": name, "target_scope": target_scope,
               "body": str(body), "source": source, "created_by": actor.principal_id,
               **({"idempotency_key": key} if key else {}),
               "project": str(project or ""), "created_at": self.clock(), "decision": None}
        rows.append(row); self._save_drafts(rows, row["draft_id"])
        return {"ok": True, "draft": self._public_draft(row)}

    def list_drafts(self, status: str = "pending") -> dict:
        require_permission(self.actor().permissions, "team.govern")
        self.require_tenant("read")
        rows = [row for row in self.drafts.rows() if not status or row.get("status") == status]
        return {"ok": True, "count": len(rows),
                "drafts": [self._with_impact(self._public_draft(row), row) for row in rows]}

    def _with_impact(self, public: dict, row: dict) -> dict:
        """A pending draft with who else leans on the members it changes.

        Shown before the decision, not after: changing a member that Projects
        use as a Type or that Tasks are assigned to is a wider change than its
        text. An unreadable usage is left out, never shown as "nobody".
        """

        impacts = getattr(self.managed_authoring, "impacts", None)
        if row.get("status") != "pending" or impacts is None:
            return public
        try:
            usage = impacts(row)
        except (ValueError, KeyError, RuntimeError):
            return public
        return public if usage is None else {**public, "impact": usage}

    def get_draft(self, draft_id: str) -> dict:
        require_permission(self.actor().permissions, "team.govern")
        self.require_tenant("read")
        row = next((row for row in self.drafts.rows() if row.get("draft_id") == draft_id), None)
        return ({"ok": True, "draft": self._public_draft(row, detail=True)} if row
                else {"ok": False, "error": "not_found"})

    def decide_draft(self, *, draft_id: str, decision: str,
                     note: str | None = None, reviewed_digest: str = "",
                     approval_ref: str = "", release_approval_ref: str = "") -> dict:
        actor = self.actor()
        require_permission(actor.permissions, "team.govern")
        self.require_tenant("approve")
        rows = self.drafts.rows()
        index = next((index for index, row in enumerate(rows)
                      if row.get("draft_id") == draft_id), None)
        if index is None:
            return {"ok": False, "error": "not_found"}
        if rows[index].get("status") != "pending":
            return {"ok": False, "error": "not_pending"}
        if self.managed_authoring is not None:
            return self._decide_managed(rows, index, decision=decision, note=note,
                reviewed_digest=reviewed_digest, approval_ref=approval_ref,
                release_approval_ref=release_approval_ref)
        if reviewed_digest or approval_ref or release_approval_ref:
            raise ValueError("managed_team_authoring_unavailable")
        if decision == "approve" and not isinstance(yaml.safe_load(rows[index]["body"]), dict):
            raise ValueError("Team draft body must be a YAML mapping")
        updated = decide_draft(rows[index], decision=decision,
                               decided_by=actor.principal_id, at=self.clock(), note=note)
        rows[index] = updated; self._save_drafts(rows, draft_id, decided=True)
        result = (updated.get("decision") or {}).get("result")
        return {"ok": True, "draft_id": draft_id, "result": result,
                "draft": self._public_draft(updated)}

    def review_draft_graph(self, *, draft_id: str, proposal_id: str = "") -> dict:
        """Review a trusted explicit transaction; never translate YAML into commands."""
        require_permission(self.actor().permissions, "team.govern")
        self.require_tenant("create")
        port = require_managed(self.managed_authoring)
        port.require_actor(self.actor().principal_id)
        rows = self.drafts.rows()
        index = next((i for i, row in enumerate(rows) if row["draft_id"] == draft_id), None)
        if index is None:
            return {"ok": False, "error": "not_found"}
        row = rows[index]
        if row["status"] != "pending":
            return {"ok": False, "error": "not_pending"}
        if not proposal_id:
            # Typed graph drafts are translated by the trusted port; free-form
            # drafts still need an explicit reviewed proposal.
            propose = getattr(port, "propose", None)
            if propose is None:
                raise ValueError("exact_graph_proposal_required")
            proposal_id = propose(row)
        review = port.review(row, proposal_id)
        row["graph"] = {"review": review, "outbox": "unapproved"}
        self._save_drafts(rows, draft_id)
        return {"ok": True, "draft_id": draft_id, "review": review}

    def _decide_managed(self, rows: list[dict], index: int, *, decision: str,
                        note: str | None, reviewed_digest: str, approval_ref: str,
                        release_approval_ref: str) -> dict:
        """The one approval path for every caller (page, phone, Agent).

        Approving reviews the draft's exact graph change itself when the caller
        brings no digest (or the draft has no review yet), then approves that
        digest. A caller that showed a review passes its ``reviewed_digest`` and
        approves exactly that one.
        """
        row = rows[index]
        if decision == "approve":
            port = require_managed(self.managed_authoring)
            port.require_actor(self.actor().principal_id)
            graph = row.get("graph")
            reviewed = isinstance(graph, dict) and isinstance(graph.get("review"), dict)
            propose = getattr(port, "propose", None)
            if (not reviewed_digest or not reviewed) and propose is not None:
                review = port.review(row, propose(row))
                row["graph"] = graph = {"review": review, "outbox": "unapproved"}
                reviewed_digest = reviewed_digest or str(review["review_digest"])
            elif not reviewed:
                raise ValueError("exact_graph_review_required")
        updated = decide_draft(row, decision=decision,
            decided_by=self.actor().principal_id, at=self.clock(), note=note)
        if decision == "approve":
            mint = getattr(port, "mint_approvals", None)
            if not approval_ref and not release_approval_ref and mint is not None:
                # One decision approves the exact change and its release.
                approval_ref, release_approval_ref = mint(graph["review"])
            port.approve(row, graph["review"],
                reviewed_digest=reviewed_digest, approval_ref=approval_ref,
                release_approval_ref=release_approval_ref)
            updated["graph"] = {**graph, "outbox": "pending",
                "approved_digest": reviewed_digest, "approval_ref": approval_ref,
                "release_approval_ref": release_approval_ref}
            updated["decision"]["result"] = {
                "approved_digest": reviewed_digest, "outbox": "pending",
                "next_step": "Dispatch the approved exact Graph outbox; approval is not commit or serving.",
            }
        elif "graph" in updated:
            updated["graph"] = {**updated["graph"], "outbox": "cancelled"}
        rows[index] = updated
        # One existing Team SQL CAS persists the decision and pending outbox.
        self._save_drafts(rows, row["draft_id"], decided=True)
        result = {"ok": True, "draft_id": row["draft_id"],
            "result": updated["decision"]["result"], "draft": self._public_draft(updated)}
        if decision == "approve" and getattr(self.managed_authoring, "auto_dispatch", False):
            # Approved commits publish automatically; the outbox stays the
            # recovery path when this step fails part-way.
            result["graph"] = self.dispatch_draft_graph(draft_id=row["draft_id"])
        return result

    def dispatch_draft_graph(self, *, draft_id: str) -> dict:
        """Explicit authorized recovery; no background grant or business-command replay."""
        require_permission(self.actor().permissions, "team.govern")
        self.require_tenant("approve")
        port = require_managed(self.managed_authoring)
        port.require_actor(self.actor().principal_id)
        rows = self.drafts.rows()
        row = next((row for row in rows if row["draft_id"] == draft_id), None)
        if row is None:
            return {"ok": False, "error": "not_found"}
        graph = row.get("graph")
        if (row["status"] != "approved" or not isinstance(graph, dict)
                or graph.get("outbox") not in {"pending", "committed", "requested"}):
            raise ValueError("approved_graph_outbox_required")
        review = graph["review"]
        if graph["approved_digest"] != review["review_digest"]:
            raise ValueError("approved_graph_digest_mismatch")
        if graph["outbox"] == "pending":
            recorder = getattr(port, "set_change_recorder", None)
            if callable(recorder):
                recorder(self.record_change)
            elif self.record_change is not None:
                raise ValueError("Team change recording requires exact native commit/version evidence")
            try:
                receipt = port.commit(row, review, approval_ref=graph["approval_ref"])
            except Exception as error:
                if getattr(error, "committed", False):
                    emit_change(self.changes, "team", draft_id, scope={
                        "read_path": "/v1/team/draft", "query": {"draft_id": draft_id},
                        "profile": _draft_profile(row),
                    })
                raise
            graph.update(commit_receipt=receipt, outbox="committed")
            self._save_drafts(rows, draft_id)
            # Reload the SQL baseline; never reuse the pre-commit list snapshot.
            rows = self.drafts.rows()
            row = next(row for row in rows if row["draft_id"] == draft_id)
            graph = row["graph"]
        if graph["outbox"] == "committed":
            receipt = port.request_release(row, review,
                approval_ref=graph["release_approval_ref"])
            graph.update(release_receipt=receipt, outbox="requested")
            self._save_drafts(rows, draft_id)
        return self.draft_graph_status(draft_id=draft_id)

    def draft_graph_status(self, *, draft_id: str) -> dict:
        require_permission(self.actor().permissions, "team.govern")
        self.require_tenant("read")
        port = require_managed(self.managed_authoring)
        port.require_actor(self.actor().principal_id)
        row = next((row for row in self.drafts.rows() if row["draft_id"] == draft_id), None)
        if row is None:
            return {"ok": False, "error": "not_found"}
        graph = row.get("graph")
        if not isinstance(graph, dict):
            raise TypeError("exact_graph_review_required")
        return {"ok": True, "draft_id": draft_id, "approved": row["status"] == "approved",
            "outbox": graph["outbox"], "native": port.status(graph["review"])}

    def placements(self) -> dict[str, tuple[str, tuple[str, ...]]]:
        return {profile.name: (profile.hand, profile.fallback_hands)
                for profile in self.catalog.profiles()}

    def require_tenant(self, action: str) -> None:
        if self.authorize is not None:
            self.authorize(action)

    def _project_scope(self, project: str) -> str:
        return project_slug(project)

    @staticmethod
    def _public_draft(row: dict, detail: bool = False) -> dict:
        value = dict(row)
        if not detail and value.get("body"):
            value["body_preview"] = str(value.pop("body"))[:1200]
        return value


def _draft_profile(row: dict) -> str:
    """The member a draft changes: its typed body's ``profile``, else its name."""
    return ",".join(_draft_profiles(row))


def _draft_profiles(row: dict) -> tuple[str, ...]:
    try:
        spec = parse_graph_draft(str(row.get("body") or ""))
    except ValueError:
        spec = None
    if spec is not None:
        return tuple(sorted({str(operation.get("role") or operation["profile"])
                             for operation in graph_draft_operations(spec)}))
    return (str(row["name"]),) if row.get("name") else ()


__all__ = ["TeamActor", "TeamApplication"]
