"""Native Project navigation projection through ordinary reviewed transactions."""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Protocol

from contexture.application.managed import GraphOwner
from contexture.core.graph.canonical import canonical_json, validate_id
from contexture.core.graph.errors import GraphError
from contexture.core.graph.model import GraphDefinition
from contexture.core.graph.policy import VerifiedContext
from contexture.core.graph.transactions import TransactionEnvelope

from .graph_authoring import digest

EXTENSION = "one-creator:project-navigation"
ROOT_ID = "oc-project-navigation-root"


class NavigationAPI(Protocol):
    def navigation_snapshot(self) -> dict: ...


class NavigationSources(Protocol):
    """Trusted coordinator fences live identity AND Project/Resource sources.

    The hold spans all authorized reads, preview, approval and Journal append.
    A JSON source digest or the GraphOwner's policy fence alone is not that lock.
    """

    def current(self) -> VerifiedContext: ...
    def hold(self, context: VerifiedContext) -> AbstractContextManager[None]: ...


def navigation_definition(snapshot: dict, graph_id: str) -> GraphDefinition:
    subject = {key: value for key, value in snapshot.items() if key != "source_digest"}
    if (snapshot.get("schema") != "oc.project-navigation-source/1"
            or snapshot.get("source_digest") != digest(subject)):
        raise ValueError("project_navigation_invalid: exact source digest required")
    projects = {project["slug"]: project for project in snapshot["projects"]}
    identities = {slug: "oc-project-" + digest("project://" + slug).removeprefix("sha256:")
                  for slug in projects}
    children = {slug: [] for slug in projects}
    roots = []
    for slug, project in sorted(projects.items()):
        parent = project["parent"]
        (roots if parent is None else children[parent]).append(identities[slug])
    nodes = [{
        "node_id": ROOT_ID, "kind": "role", "name": "projects",
        "description": "Authorized Project navigation; content remains at its Resource owner",
        "instructions": "", "mutable": True, "members": {"children": roots},
        "extensions": {EXTENSION: {"kind": "root"}},
    }]
    for slug, project in sorted(projects.items()):
        nodes.append({
            "node_id": identities[slug], "kind": "role", "name": slug,
            "description": project["title"], "instructions": "", "mutable": True,
            "members": {"children": children[slug]},
            "extensions": {EXTENSION: {"kind": "project", "project_ref": "project://" + slug,
                                      **project}},
        })
    return GraphDefinition.from_json({
        "schema": "contexture.graph/v1", "semantic_version": "1",
        "graph_id": validate_id(graph_id), "application_name": "project-navigation",
        "mode": "disclosure_only", "nodes": nodes,
        "roots": [{"node_id": ROOT_ID, "plane": "model"}],
        "presentations": {"default_locale": "en", "catalogs": []},
        "extensions": {EXTENSION: {"source_digest": snapshot["source_digest"]}},
    })


class ProjectNavigationProducer:
    def __init__(self, *, owner: GraphOwner, graph_id: str,
                 project_api: NavigationAPI, sources: NavigationSources):
        if not isinstance(owner, GraphOwner):
            raise TypeError("Project navigation requires the real accepted GraphOwner")
        self.owner, self.graph_id = owner, validate_id(graph_id)
        self.project_api, self.sources = project_api, sources

    def _identity(self) -> VerifiedContext:
        context = self.sources.current()
        if not isinstance(context, VerifiedContext):
            raise GraphError("permission_denied", "Trusted current Project identity required")
        return context

    def _candidate(self) -> tuple[GraphDefinition, str]:
        snapshot = self.project_api.navigation_snapshot()
        return navigation_definition(snapshot, self.graph_id), snapshot["source_digest"]

    def review(self, *, idempotency_key: str, correlation_id: str, expires_at: str) -> dict:
        context = self._identity()
        with self.sources.hold(context):
            return self._review(context, idempotency_key=idempotency_key,
                                correlation_id=correlation_id, expires_at=expires_at)

    def _review(self, context: VerifiedContext, *, idempotency_key: str,
                correlation_id: str, expires_at: str) -> dict:
        candidate, source_digest = self._candidate()
        base = self.owner.read(self.graph_id)
        if (base.definition.application_name != "project-navigation"
                or base.definition.mode != "disclosure_only"
                or set(base.definition.extensions) != {EXTENSION}
                or ROOT_ID not in base.definition.nodes):
            raise GraphError("identity_conflict", "Project producer cannot overwrite another dataset")
        before, after = set(base.definition.nodes), set(candidate.nodes)
        envelope = {
            "schema": "contexture.transaction/v1", "graph_id": self.graph_id,
            "base_revision": base.revision, "idempotency_key": validate_id(idempotency_key),
            "correlation_id": validate_id(correlation_id),
            "reason": "Project navigation source:" + source_digest,
            "commands": [{"op": "reconcile", "scope_ids": [ROOT_ID],
                          "id_mapping": {"retained_ids": sorted(before & after),
                                         "new_ids": sorted(after - before),
                                         "deleted_ids": sorted(before - after)},
                          "payload": {"inline": candidate.as_json()}}],
        }
        preview = self.owner.preview(envelope, expires_at=expires_at)
        if preview.context != context:
            raise GraphError("permission_denied", "Project and Graph current identities differ")
        return {"schema": "oc.project-navigation-review/1", "source_digest": source_digest,
                "envelope": envelope, "native": preview.as_json()}

    def commit(self, review: dict, *, approval_ref: str) -> dict:
        context = self._identity()
        if review.get("schema") != "oc.project-navigation-review/1":
            raise ValueError("project_navigation_invalid: native review required")
        with self.sources.hold(context):
            envelope, native = review["envelope"], review["native"]
            parsed = TransactionEnvelope.from_json(envelope)
            if parsed.command_digest != native["command_digest"]:
                raise GraphError("approval_stale", "Review command digest differs")
            if envelope["graph_id"] != self.graph_id:
                raise GraphError("identity_conflict", "Review belongs to another Project dataset")
            prior = self.owner.receipt(self.graph_id, envelope["idempotency_key"])
            if prior is not None:
                if prior["request_digest"] != native["command_digest"]:
                    raise GraphError("idempotency_conflict", "Another Project command owns this key")
                return prior
            fresh = self._review(context, idempotency_key=envelope["idempotency_key"],
                                 correlation_id=envelope["correlation_id"],
                                 expires_at=native["expires_at"])
            if canonical_json(fresh) != canonical_json(review):
                raise GraphError("approval_stale", "Project source or accepted graph changed")
            preview = self.owner.preview(envelope, expires_at=native["expires_at"])
            if preview.context != context:
                raise GraphError("permission_denied", "Project and Graph current identities differ")
            return self.owner.commit(preview, approval_ref=validate_id(approval_ref))
