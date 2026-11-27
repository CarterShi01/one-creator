"""Composition adapters giving the Space owner narrow views of other owners."""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from typing import Any

from contexture.core.graph.errors import GraphError
from oc_app.platform.owner_change_projection import ChangeRecorder

from .graph_team_drafts import parse_draft_reason


def _profile_identity(node) -> str | None:
    from .graph_team_directory import business_identity
    return business_identity(node)


class ProjectSpacePort:
    """Project rows and Resource writes through the Project owner's API."""

    def __init__(self, project_api: Any) -> None:
        self.api = project_api

    def visible(self) -> list[dict[str, Any]]:
        return list(self.api.list_projects().get("projects") or ())

    def project(self, slug: str) -> dict[str, Any] | None:
        try:
            return self.api.get_project(slug)
        except (KeyError, LookupError):
            return None
        except PermissionError:
            return None

    def create(self, slug: str, changes: Mapping[str, Any]) -> dict[str, Any]:
        return self.api.upsert_project(slug=slug, **dict(changes))

    def upload(self, slug: str, context_path: str, data: bytes,
               expected_etag: str | None) -> dict[str, Any]:
        """All file bytes enter the same Project owner, regardless of folder."""
        subject = f"project://{slug}"
        return self.api.upload_resource(
            subject, ref=context_path, content=base64.b64encode(data).decode("ascii"),
            encoding="base64", expected_etag=expected_etag,
        )

    def resources(self, slug: str, path: str = "") -> dict[str, Any]:
        return self.api.list_resources(f"project://{slug}", path=path, limit=1000)

    def resource(self, slug: str, path: str, *, byte_budget: int) -> dict[str, Any]:
        return self.api.read_resource_bytes(
            f"project://{slug}", ref=path, byte_budget=byte_budget,
        )

    def export_resources(self, slug: str) -> dict[str, Any]:
        return self.api.export_resource_tree(f"project://{slug}")

    def metadata(self, slug: str, path: str) -> dict:
        return self.api.read_resource_metadata(f"project://{slug}", ref=path)

    def import_metadata(self, slug: str, resources: dict, source: dict,
                        expected_revisions: dict[str, int]) -> dict:
        return self.api.import_resource_metadata(
            f"project://{slug}", resources=resources, source=source,
            expected_revisions=expected_revisions,
        )

    def restore(self, slug: str, entry_id: str) -> dict:
        return self.api.restore_resource_history(f"project://{slug}", entry_id=entry_id)

    def mkdir(self, slug: str, path: str) -> dict:
        return self.api.mkdir_resource(f"project://{slug}", path=path)


class WorkSpacePort:
    """Read-only ``task.md`` cards for every Task the caller can see."""

    def __init__(self, work_api: Any) -> None:
        self.api = work_api

    def task_cards(self) -> dict[str, bytes]:
        cards: dict[str, bytes] = {}
        listing = self.api.list_tasks(include_archived=True, limit=1000)
        tasks = listing.get("tasks") or ()
        if listing.get("truncated") or len(tasks) > 1000:
            raise ValueError("Work export exceeds the complete task-card budget")
        for task in tasks:
            fields = {"id": task["id"], "title": task.get("title"), "project": task.get("project"),
                      "status": task.get("status"), "assignee": task.get("assignee"),
                      "dependencies": list(task.get("dependencies") or ()),
                      "work_contract": task.get("work_contract"),
                      "affair_root_id": task.get("affair_root_id"),
                      "dependency_edges": list(task.get("dependency_edges") or ()),
                      "context_bindings": list(task.get("context_bindings") or ()),
                      "revision": task.get("revision")}
            lines = ["---", *(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items()),
                     "---"]
            body = str(task.get("description") or "")
            cards[str(task["id"])] = ("\n".join(lines) + "\n" + body + "\n").encode("utf-8")
        return cards


class ManagedTeamSpace:
    """The served Team graph in the framework directory form.

    Only what the author owns is exported: effectively mutable nodes that are
    new or changed since the reviewed seed (revision 1). System Roles and the
    product's own defaults never leave the graph. Imports are one ordinary
    reconcile transaction: the Founder's decision approves and commits it,
    locks and barriers still refuse what they protect.
    """

    SEED_REVISION = "1"

    def __init__(self, graph: Any, *, record_change: ChangeRecorder | None = None) -> None:
        self.graph = graph
        self.record_change = record_change
        self._cache: tuple[str, dict[str, bytes]] | None = None

    def _owner(self):
        if self.graph.owner is None:
            raise ValueError("the Team graph is not serving")
        return self.graph.owner

    def files(self) -> dict[str, bytes]:
        from contexture.core.graph.directory import encode_directory, select_nodes
        owner = self._owner()
        with self.graph.policy.deployment("export the author's Team directory"):
            head = owner.read(self.graph.graph_id)
            if self._cache is not None and self._cache[0] == head.definition_digest:
                return self._cache[1]
            seed = owner.read(self.graph.graph_id, self.SEED_REVISION).definition
        selected = select_nodes(head.definition, mutable_only=True, changed_since=seed)
        files = encode_directory(head.definition, node_ids=selected, revision=head.revision)
        self._cache = (head.definition_digest, files)
        return files

    def export_member(self, name: str, *, graph_version: dict | None = None) -> dict[str, Any]:
        from contexture.core.graph.directory import encode_directory
        from oc_app.modules.team.api.types import ProfileGraphVersion
        from .graph_team import BUSINESS_ROLE_EXTENSION, team_business_role_paths
        from .graph_team_drafts import _paths
        owner = self._owner()
        expected = ProfileGraphVersion.from_dict(graph_version) if graph_version is not None else None
        if expected is not None and expected.graph_id != self.graph.graph_id:
            raise ValueError("share_team_graph_version_mismatch")
        with self.graph.policy.deployment("export one selected Team member"):
            head = (owner.read(self.graph.graph_id, expected.revision) if expected is not None
                    else owner.read(self.graph.graph_id))
        if expected is not None and head.definition_digest != expected.definition_digest:
            raise ValueError("share_team_graph_version_mismatch")
        paths = _paths(head.definition)
        member_path = team_business_role_paths(head.definition, paths).get(name)
        node_id = paths.get(member_path) if member_path is not None else None
        if node_id is None:
            raise FileNotFoundError("share_team_member_not_found")
        if expected is not None and node_id != expected.node_id:
            raise ValueError("share_team_graph_version_mismatch")
        selected = []
        pending = [node_id]
        while pending:
            identity = pending.pop()
            if identity in selected:
                continue
            selected.append(identity)
            if len(selected) > 2000:
                raise ValueError("share_team_member_exceeds_budget")
            node = head.definition.nodes[identity]
            if node.members:
                pending.extend(child for _, _, child in node.members.placements())
        chosen = set(selected)
        references = {
            ref for identity in selected for ref in head.definition.nodes[identity].uses
            if ref not in chosen
        }
        by_id = {identity: ref for ref, identity in paths.items()}
        return {
            "files": encode_directory(head.definition, node_ids=selected, revision=head.revision),
            "revision": head.revision,
            "business_roles": any(BUSINESS_ROLE_EXTENSION in head.definition.nodes[identity].extensions
                                  for identity in selected),
            "dependencies": [
                {"ref": by_id.get(identity, identity), "version": None, "required": True}
                for identity in sorted(references)
            ],
        }

    def template_member(self, entry: Mapping[str, Any], hand: str | None = None) -> dict[str, bytes]:
        from .graph_team_directory import template_member
        return template_member(self.graph, entry, hand)

    def history(self, *, limit: int) -> list[dict[str, Any]]:
        owner = self._owner()
        with self.graph.policy.deployment("read Team history for the space"):
            history = owner.history(self.graph.graph_id)
            provenance = owner.provenance(self.graph.graph_id)
        rows = []
        for record in reversed(history.records[-limit:]):
            revision = record.state.revision
            facts = provenance.get(revision, {})
            event = dict(record.event or {})
            actor = str(facts.get("actor_ref") or "")
            row = {"id": f"team:{revision}", "source": "team",
                   "at": facts.get("written_at"), "actor": actor.split(":", 1)[-1] or None,
                   "op": "seed" if revision == self.SEED_REVISION else "commit", "path": "team",
                   "size": None, "before": None, "after": record.state.definition_digest,
                   "revision": int(revision), "reason": event.get("reason")}
            draft = parse_draft_reason(event.get("reason"))
            if draft is not None:
                # An approved draft names the member it changed: its Activity row.
                row.update(reason=draft["title"], profile=draft["profile"], draft_id=draft["draft_id"])
            rows.append(row)
        return rows

    def _proposal(self, files: Mapping[str, bytes], *, addition: str | None = None,
                  allow_business_roles: bool = True, preserve_graph_errors: bool = False):
        from contexture.core.graph.directory import (
            MANIFEST, ROLE_FILE, encode_directory, overlay_directory, parse_front_matter,
        )

        from .graph_policy import later, utc_now
        from .graph_team import (
            BUSINESS_ROLE_EXTENSION, PROFILE_EXTENSION, team_business_role_paths, team_root_path,
        )
        from .graph_team_drafts import _paths
        owner = self._owner()
        context = self.graph.policy.principal_context()
        head = owner.read(self.graph.graph_id)
        if addition is not None:
            paths = _paths(head.definition)
            root_path = team_root_path(head.definition, paths)
            if any(
                _profile_identity(head.definition.nodes[identity]) == addition
                for ref, identity in paths.items() if ref.startswith(root_path + "/")
            ):
                raise ValueError("team_member_already_exists_or_parent_missing")
            team_id = paths[root_path]
            parent_files = encode_directory(head.definition, node_ids=[team_id])
            parent_path = next(path for path in parent_files if path.endswith("/" + ROLE_FILE))
            parent_prefix = parent_path.removesuffix("/" + ROLE_FILE) + "/roles/"
            roots = []
            for path, raw in files.items():
                if not path.endswith("/" + ROLE_FILE) or not path.startswith(parent_prefix):
                    continue
                branch = path[len(parent_prefix):].removesuffix("/" + ROLE_FILE)
                if "/" in branch:
                    continue
                fields, _ = parse_front_matter(raw, path)
                extensions = fields.get("extensions")
                profile = extensions.get(PROFILE_EXTENSION) if isinstance(extensions, dict) else None
                role = extensions.get(BUSINESS_ROLE_EXTENSION) if isinstance(extensions, dict) else None
                if profile is not None and role is not None:
                    raise ValueError("share_team_conflicting_business_identity")
                metadata = profile if profile is not None else role
                key = "profile_id" if profile is not None else "role_id"
                if isinstance(metadata, dict) and metadata.get(key) == addition:
                    roots.append(path.removesuffix(ROLE_FILE))
            if len(roots) != 1 or any(path != MANIFEST and not path.startswith(roots[0]) for path in files):
                raise ValueError("share_team_directory_must_add_only_the_selected_member")
        try:
            overlay = overlay_directory(head.definition, dict(files))
        except GraphError as error:
            if preserve_graph_errors:
                raise
            raise ValueError(str(error)) from None
        if not allow_business_roles and any(BUSINESS_ROLE_EXTENSION in node.extensions
                                            for identity, node in overlay.candidate.nodes.items()
                                            if identity in overlay.created or identity in overlay.updated):
            raise ValueError("share_team_owner_version_required")
        business_keys = [_profile_identity(node) for node in overlay.candidate.nodes.values()]
        declared = [key for key in business_keys if key is not None]
        if len(set(declared)) != len(declared):
            raise ValueError("share_team_duplicate_business_identity")
        scoped = team_business_role_paths(overlay.candidate, _paths(overlay.candidate))
        if set(scoped) != set(declared):
            raise ValueError("share_team_business_role_outside_owner")
        catalog = self.graph.bridge.team_catalog
        if catalog is None:
            raise ValueError("share_team_accepted_catalog_required")
        from oc_app.capabilities.team.hands import EXTERNAL_AGENT
        from contexture.core.graph.canonical import thaw_json
        known_hands = {hand.name for hand in catalog.hand_types}
        for node in overlay.candidate.nodes.values():
            if PROFILE_EXTENSION not in node.extensions:
                continue
            metadata = thaw_json(node.extensions[PROFILE_EXTENSION])
            if (metadata["hand"] not in known_hands | {EXTERNAL_AGENT.name}
                    or not set(metadata["fallback_hands"]) <= known_hands):
                raise ValueError("share_team_profile_hand_unsupported")
        if addition is not None:
            matches = [
                identity for identity in overlay.created
                if _profile_identity(overlay.candidate.nodes[identity]) == addition
            ]
            new_root = matches[0] if len(matches) == 1 else None
            if new_root is None or overlay.deleted or set(overlay.updated) - {team_id}:
                raise ValueError("share_team_import_cannot_modify_existing_definitions")
            descendants = set()
            pending = [new_root]
            while pending:
                identity = pending.pop()
                if identity in descendants:
                    continue
                descendants.add(identity)
                node = overlay.candidate.nodes[identity]
                if node.members:
                    pending.extend(child for _, _, child in node.members.placements())
            if not set(overlay.created) <= descendants:
                raise ValueError("share_team_import_has_unrelated_definitions")
            before = head.definition.nodes[team_id].as_json()
            after = overlay.candidate.nodes[team_id].as_json()
            expected = {**before, "members": {
                **before.get("members", {}),
                "children": [*head.definition.nodes[team_id].members.children, new_root],
            }}
            if after != expected:
                raise ValueError("share_team_import_cannot_change_parent_policy")
        if not overlay.changed:
            return overlay, None, context
        key = "oc.space-import." + overlay.candidate.digest()[7:39]
        result, envelope = owner.merge_envelope(
            self.graph.graph_id, overlay.candidate, base_revision=head.revision,
            idempotency_key=key, reason="import Team files into the space", correlation_id=key)
        if envelope is None:
            raise ValueError("; ".join(c.message for c in result.conflicts)[:300] or "merge conflict")
        try:
            preview = owner.preview(envelope, expires_at=later(utc_now(), 300))
        except GraphError as error:
            if preserve_graph_errors:
                raise
            raise ValueError(str(error)) from None
        return overlay, preview, context

    def preview(self, files: Mapping[str, bytes]) -> dict[str, Any]:
        try:
            owner = self._owner()
            head = owner.read(self.graph.graph_id)
            overlay, native_preview, _ = self._proposal(files)
        except ValueError as error:
            return {"changes": 0, "refused": [{"path": "team/", "reason": str(error)[:300]}]}
        base = native_preview.prepared.base if native_preview is not None else owner.read(self.graph.graph_id)
        if (base.definition.graph_id, base.revision, base.definition_digest) != (
                head.definition.graph_id, head.revision, head.definition_digest):
            raise GraphError("revision_conflict", "Team directory changed while preparing the preview")
        version = {
            "schema": "oc.team-directory-version/1", "graph_id": base.definition.graph_id,
            "revision": base.revision, "definition_digest": base.definition_digest,
        }
        changes = len(overlay.created) + len(overlay.updated) + len(overlay.deleted)
        return {"changes": changes, "created": list(overlay.created), "updated": list(overlay.updated),
                "deleted": list(overlay.deleted), "ignored": list(overlay.ignored), "refused": [],
                "version": version}

    def commit(self, files: Mapping[str, bytes], *,
               expected_version: Mapping[str, Any] | None = None) -> dict[str, Any]:
        from oc_app.kernel.failures import RevisionConflict
        from .graph_change_projection import record_team_definition_commit, team_definition_mutation_scope

        def version(state):
            return {
                "schema": "oc.team-directory-version/1", "graph_id": state.definition.graph_id,
                "revision": state.revision, "definition_digest": state.definition_digest,
            }

        try:
            expected = None
            owner = self._owner()
            if expected_version is not None:
                if (not isinstance(expected_version, Mapping)
                        or set(expected_version) != {"schema", "graph_id", "revision", "definition_digest"}
                        or any(not isinstance(value, str) or not value for value in expected_version.values())
                        or expected_version["schema"] != "oc.team-directory-version/1"):
                    raise ValueError("team_directory_version_invalid")
                expected = dict(expected_version)
                head = owner.read(self.graph.graph_id)
                if expected != version(head):
                    raise GraphError("revision_conflict", "Team directory preview base changed; preview again")
            overlay, preview, context = self._proposal(files, preserve_graph_errors=True)
            if expected is not None:
                base = preview.prepared.base if preview is not None else owner.read(self.graph.graph_id)
                if expected != version(base):
                    raise GraphError("revision_conflict", "Team directory transaction no longer matches the reviewed base")
            if preview is None:
                return {"revision": None}
            if "graph.approve" not in context.host_permissions:
                raise PermissionError("only the Founder commits Team changes")
            with team_definition_mutation_scope(preview=preview, actor=context.actor_id):
                approval = self.graph.policy.approve(preview.prepared.approval_subject_digest, context=context)
                committed = owner.commit(preview, approval_ref=approval)
                record_team_definition_commit(
                    self.record_change, owner=self._owner(), graph_id=self.graph.graph_id,
                    before_revision=str(preview.prepared.base.revision), receipt=committed,
                    actor=context.actor_id,
                )
            return {"revision": int(committed["revision"]) if committed.get("revision") else None,
                    "created": list(overlay.created), "updated": list(overlay.updated),
                    "deleted": list(overlay.deleted)}
        except GraphError as error:
            if error.code == "revision_conflict":
                raise RevisionConflict(str(error)) from error
            if error.code == "permission_denied":
                raise PermissionError(str(error)) from error
            raise

    def preview_member(self, files: Mapping[str, bytes], name: str, *,
                       allow_business_roles: bool = True) -> dict[str, Any]:
        try:
            overlay, _, _ = self._proposal(files, addition=name, allow_business_roles=allow_business_roles)
        except ValueError as error:
            return {"changes": 0, "refused": [{"reason": str(error)[:300]}]}
        return {
            "changes": len(overlay.created) + len(overlay.updated),
            "created": list(overlay.created), "updated": list(overlay.updated),
            "deleted": [], "refused": [],
        }

    def commit_member(self, files: Mapping[str, bytes], name: str, *,
                      allow_business_roles: bool = True) -> dict[str, Any]:
        from .graph_change_projection import record_team_definition_commit, team_definition_mutation_scope
        overlay, preview, context = self._proposal(files, addition=name, allow_business_roles=allow_business_roles)
        if preview is None:
            return {"revision": None}
        if "graph.approve" not in context.host_permissions:
            raise PermissionError("only the Founder accepts imported Team definitions")
        with team_definition_mutation_scope(preview=preview, actor=context.actor_id):
            approval = self.graph.policy.approve(preview.prepared.approval_subject_digest, context=context)
            committed = self._owner().commit(preview, approval_ref=approval)
            record_team_definition_commit(
                self.record_change, owner=self._owner(), graph_id=self.graph.graph_id,
                before_revision=str(preview.prepared.base.revision), receipt=committed,
                actor=context.actor_id,
            )
        return {"revision": int(committed["revision"]) if committed.get("revision") else None,
                "created": list(overlay.created)}


__all__ = ["ManagedTeamSpace", "ProjectSpacePort", "WorkSpacePort"]
