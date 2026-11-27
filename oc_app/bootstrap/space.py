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
    from .graph_team import PROFILE_EXTENSION
    metadata = node.extensions.get(PROFILE_EXTENSION)
    if metadata is None:
        return None
    if not isinstance(metadata, Mapping) or not isinstance(metadata.get("profile_id"), str):
        raise ValueError("share_team_profile_metadata_invalid")
    return metadata["profile_id"]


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
        """Write through the owner's own path: binary files only under resources/."""
        subject = f"project://{slug}"
        if context_path.startswith("resources/"):
            return self.api.upload_resource(
                subject, ref=context_path, content=base64.b64encode(data).decode("ascii"),
                encoding="base64", expected_etag=expected_etag,
            )
        try:
            body = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("only text can be restored outside resources/") from None
        return self.api.write_resource(subject, ref=context_path, body=body,
                                       expected_etag=expected_etag)


class WorkSpacePort:
    """Read-only ``task.md`` cards for every Task the caller can see."""

    def __init__(self, work_api: Any) -> None:
        self.api = work_api

    def task_cards(self) -> dict[str, bytes]:
        cards: dict[str, bytes] = {}
        for task in self.api.list_tasks(include_archived=True, limit=1000).get("tasks") or ():
            fields = {"id": task["id"], "title": task.get("title"), "project": task.get("project"),
                      "status": task.get("status"), "assignee": task.get("assignee"),
                      "dependencies": list(task.get("dependencies") or ())}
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

    def export_member(self, name: str) -> dict[str, Any]:
        from contexture.core.graph.directory import encode_directory
        from .graph_team import team_profile_paths
        from .graph_team_drafts import _paths
        owner = self._owner()
        with self.graph.policy.deployment("export one selected Team member"):
            head = owner.read(self.graph.graph_id)
        paths = _paths(head.definition)
        node_id = paths.get(team_profile_paths(head.definition, paths).get(name, f"team/{name}"))
        if node_id is None:
            raise FileNotFoundError("share_team_member_not_found")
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
            "dependencies": [
                {"ref": by_id.get(identity, identity), "version": None, "required": True}
                for identity in sorted(references)
            ],
        }

    def template_member(self, entry: Mapping[str, Any], hand: str) -> dict[str, bytes]:
        from contexture.core.graph.directory import (
            DIRECTORY_SCHEMA, MANIFEST, ROLE_FILE, encode_directory, render_front_matter,
        )
        from .graph_team import PROFILE_EXTENSION
        from .graph_team_drafts import _paths
        with self.graph.policy.deployment("read Team parent identity for a curated package"):
            head = self._owner().read(self.graph.graph_id)
        parent_id = _paths(head.definition)["team"]
        parent_files = encode_directory(head.definition, node_ids=[parent_id])
        parent_file = next(path for path in parent_files if path.endswith("/" + ROLE_FILE))
        parent_path = parent_file.removesuffix("/" + ROLE_FILE)
        name = str(entry["id"])
        role_id = "oc.rt.profile.market." + name
        skill_id = "oc.rt.skill.market." + name
        prefix = f"{parent_path}/roles/{name}"
        metadata = {
            "schema": "oc.profile-metadata/v1", "profile_id": name, "hand": hand,
            "project": "*", "division": "market", "model": "", "fallback_hands": [],
            "connectors": [], "mcp_bindings": [], "plugins": [], "is_orchestrator": False,
            "compatible_harnesses": list(entry["harnesses"]),
        }
        manifest = {
            "schema": DIRECTORY_SCHEMA, "graph_id": head.definition.graph_id,
            "nodes": [role_id, skill_id],
            "placeholders": {parent_path: parent_id},
        }
        return {
            MANIFEST: (json.dumps(manifest, sort_keys=True) + "\n").encode(),
            f"{prefix}/ROLE.md": render_front_matter(
                {"id": role_id, "name": entry["name"],
                 "description": entry["description"], "mutable": True,
                 "extensions": {PROFILE_EXTENSION: metadata}},
                str(entry["instructions"]),
            ),
            f"{prefix}/skills/guide/SKILL.md": render_front_matter(
                {"id": skill_id, "name": "guide", "description": entry["description"]},
                str(entry["instructions"]),
            ),
        }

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

    def _proposal(self, files: Mapping[str, bytes], *, addition: str | None = None):
        from contexture.core.graph.directory import (
            MANIFEST, ROLE_FILE, encode_directory, overlay_directory, parse_front_matter,
        )

        from .graph_policy import later, utc_now
        from .graph_team import PROFILE_EXTENSION
        from .graph_team_drafts import _paths
        owner = self._owner()
        context = self.graph.policy.principal_context()
        head = owner.read(self.graph.graph_id)
        if addition is not None:
            paths = _paths(head.definition)
            if "team" not in paths or any(
                _profile_identity(head.definition.nodes[identity]) == addition
                for ref, identity in paths.items() if ref.startswith("team/")
            ):
                raise ValueError("team_member_already_exists_or_parent_missing")
            team_id = paths["team"]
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
                metadata = extensions.get(PROFILE_EXTENSION) if isinstance(extensions, dict) else None
                if isinstance(metadata, dict) and metadata.get("profile_id") == addition:
                    roots.append(path.removesuffix(ROLE_FILE))
            if len(roots) != 1 or any(path != MANIFEST and not path.startswith(roots[0]) for path in files):
                raise ValueError("share_team_directory_must_add_only_the_selected_member")
        try:
            overlay = overlay_directory(head.definition, dict(files))
        except GraphError as error:
            raise ValueError(str(error)) from None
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
            raise ValueError(str(error)) from None
        return overlay, preview, context

    def preview(self, files: Mapping[str, bytes]) -> dict[str, Any]:
        try:
            overlay, _, _ = self._proposal(files)
        except ValueError as error:
            return {"changes": 0, "refused": [{"path": "team/", "reason": str(error)[:300]}]}
        changes = len(overlay.created) + len(overlay.updated) + len(overlay.deleted)
        return {"changes": changes, "created": list(overlay.created), "updated": list(overlay.updated),
                "deleted": list(overlay.deleted), "ignored": list(overlay.ignored), "refused": []}

    def commit(self, files: Mapping[str, bytes]) -> dict[str, Any]:
        from .graph_change_projection import record_team_definition_commit, team_definition_mutation_scope
        overlay, preview, context = self._proposal(files)
        if preview is None:
            return {"revision": None}
        if "graph.approve" not in context.host_permissions:
            raise PermissionError("only the Founder commits Team changes")
        with team_definition_mutation_scope(preview=preview, actor=context.actor_id):
            approval = self.graph.policy.approve(preview.prepared.approval_subject_digest, context=context)
            committed = self._owner().commit(preview, approval_ref=approval)
            record_team_definition_commit(
                self.record_change, owner=self._owner(), graph_id=self.graph.graph_id,
                before_revision=str(preview.prepared.base.revision), receipt=committed,
                actor=context.actor_id,
            )
        return {"revision": int(committed["revision"]) if committed.get("revision") else None,
                "created": list(overlay.created), "updated": list(overlay.updated),
                "deleted": list(overlay.deleted)}

    def preview_member(self, files: Mapping[str, bytes], name: str) -> dict[str, Any]:
        try:
            overlay, _, _ = self._proposal(files, addition=name)
        except ValueError as error:
            return {"changes": 0, "refused": [{"reason": str(error)[:300]}]}
        return {
            "changes": len(overlay.created) + len(overlay.updated),
            "created": list(overlay.created), "updated": list(overlay.updated),
            "deleted": [], "refused": [],
        }

    def commit_member(self, files: Mapping[str, bytes], name: str) -> dict[str, Any]:
        from .graph_change_projection import record_team_definition_commit, team_definition_mutation_scope
        overlay, preview, context = self._proposal(files, addition=name)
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
