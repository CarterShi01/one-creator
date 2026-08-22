"""Project Intent mutation rules, separated from Contexture controllers.

These functions deliberately have no approval or scope implementation. Those
remain host-bound protocol concerns around both the Contexture Controllers and
the frozen Brain MCP facade. The functions preserve the legacy node identity,
ordinal, CAS, graph, and lifecycle semantics.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

from ..models.entities import KINDS, PREFIX, IntentNode, make_ref, parse_ref
from ..models.graph import graph_errors
from ..models.repository import ProjectIntentDomainError, ProjectIntentRepository


def create_node(repository: ProjectIntentRepository, *, project_ref: str, kind: str, title: str,
                created_by_ref: str, request_id: str | None, now: Callable[[], str], project_exists: Callable[[str], bool], body: str | None = None,
                truth: str | None = None, refinement_mode: str | None = None, ordinal: int | None = None) -> dict:
    """Create the same UUID5-addressed node a legacy request-id retry reaches."""

    if kind not in KINDS:
        raise ProjectIntentDomainError(f"kind must be one of {KINDS}")
    project = project_ref.removeprefix("project://")
    if project_ref != f"project://{project}":
        raise ProjectIntentDomainError("invalid project_ref")
    if not project_exists(project_ref):
        raise ProjectIntentDomainError(f"unknown project_ref: {project_ref}")
    if kind == "assumption":
        truth = truth or "unknown"
    elif truth is not None:
        raise ProjectIntentDomainError("truth is only valid on assumption")
    if kind == "intent":
        refinement_mode = refinement_mode or "all"
    elif refinement_mode is not None:
        raise ProjectIntentDomainError("refinement_mode is only valid on intent")
    seed = f"{project_ref}\0{kind}\0{created_by_ref}\0{request_id or uuid.uuid4()}"
    node_id = f"{PREFIX[kind]}-{uuid.uuid5(uuid.NAMESPACE_URL, seed).hex[:12].upper()}"
    ref = make_ref(project, node_id)
    try:
        existing = repository.node(ref)
    except KeyError:
        existing = None
    if existing is not None:
        compared = {"project_ref": project_ref, "kind": kind, "title": title, "body": body,
                    "truth": truth, "refinement_mode": refinement_mode, "created_by_ref": created_by_ref}
        if all(getattr(existing, key) == value for key, value in compared.items()):
            return {"ok": True, "created": False, "deduped": True, "ref": ref,
                    "revision": existing.revision, "entry": _entry(existing)}
        raise ProjectIntentDomainError("request_id resolves to a different Project Intent node")
    timestamp = _timestamp(now)
    candidate = IntentNode(ref=ref, node_id=node_id, project_ref=project_ref, kind=kind, title=title, body=body,
                           truth=truth, refinement_mode=refinement_mode,
                           ordinal=ordinal if ordinal is not None else repository.max_ordinal(project_ref, kind) + 1000,
                           created_by_ref=created_by_ref, created_at=timestamp, updated_at=timestamp, revision=1)
    repository.put(candidate, expected_revision=None)
    return {"ok": True, "created": True, "deduped": False, "ref": ref,
            "revision": 1, "entry": _entry(candidate)}


def patch_node(repository: ProjectIntentRepository, *, node_ref: str, expected_revision: int,
               now: Callable[[], str], **changes: object) -> dict:
    current = repository.node(node_ref)
    semantic = {key for key in ("title", "body", "truth", "refinement_mode") if changes.get(key) is not None}
    if current.state != "proposed" and semantic:
        raise ProjectIntentDomainError("accepted/terminal node semantics evolve through supersedes")
    if current.kind != "assumption" and changes.get("truth") is not None:
        raise ProjectIntentDomainError("truth is only valid on assumption")
    if current.kind != "intent" and changes.get("refinement_mode") is not None:
        raise ProjectIntentDomainError("refinement_mode is only valid on intent")
    values = current.model_dump(mode="json")
    values.update({key: value for key, value in changes.items() if key in {"title", "body", "truth", "refinement_mode", "ordinal"} and value is not None})
    values.update({"revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = IntentNode.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "ref": candidate.ref, "revision": candidate.revision,
            "entry": _entry(candidate)}


def replace_links(repository: ProjectIntentRepository, *, node_ref: str, expected_revision: int,
                  now: Callable[[], str], **changes: list[str] | None) -> dict:
    current = repository.node(node_ref)
    relations = {"refined_by", "constrained_by", "supported_by", "conflicts_with", "supersedes"}
    unknown = set(changes) - relations
    if unknown:
        raise ProjectIntentDomainError(f"unknown Project Intent relations: {sorted(unknown)}")
    values = current.model_dump(mode="json")
    values.update({key: value for key, value in changes.items() if value is not None})
    values.update({"revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = IntentNode.model_validate(values)
    project, _ = parse_ref(node_ref)
    before = set(graph_errors(project, repository.nodes(project)))
    nodes = [candidate if node.ref == candidate.ref else node for node in repository.nodes(project)]
    introduced = sorted(set(graph_errors(project, nodes)) - before)
    if introduced:
        raise ProjectIntentDomainError("; ".join(introduced))
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "ref": candidate.ref, "revision": candidate.revision,
            "entry": _entry(candidate)}


def transition_node(repository: ProjectIntentRepository, *, node_ref: str, to: str, expected_revision: int,
                    now: Callable[[], str], replacement_ref: str | None = None) -> dict:
    current = repository.node(node_ref)
    allowed = {"accepted": {"proposed"}, "rejected": {"proposed"},
               "archived": {"proposed", "accepted", "rejected", "superseded"}, "superseded": {"accepted"}}
    if current.state not in allowed.get(to, set()):
        raise ProjectIntentDomainError(f"cannot transition from {current.state!r} to {to!r}")
    project, _ = parse_ref(node_ref)
    if to == "accepted":
        related = [error for error in graph_errors(project, repository.nodes(project)) if node_ref in error]
        if related:
            raise ProjectIntentDomainError("; ".join(related))
    if to == "superseded":
        if replacement_ref is None:
            raise ProjectIntentDomainError("supersede requires replacement_ref")
        replacement = repository.node(replacement_ref)
        if parse_ref(replacement_ref)[0] != project or replacement.kind != current.kind or replacement.state != "accepted" or node_ref not in replacement.supersedes:
            raise ProjectIntentDomainError("replacement must be accepted same-kind node that supersedes the old node")
    values = current.model_dump(mode="json")
    values.update({"state": to, "revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = IntentNode.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "ref": candidate.ref, "state": candidate.state,
            "revision": candidate.revision, "entry": _entry(candidate)}


def _entry(node: IntentNode) -> dict:
    """Project a write receipt exactly as the legacy row document did."""

    value = node.model_dump(mode="json", exclude_none=True)
    value.pop("ref", None)
    return value


def _timestamp(now: Callable[[], str]) -> str:
    value = str(now())
    if not value:
        raise ProjectIntentDomainError("clock returned an empty timestamp")
    return value
