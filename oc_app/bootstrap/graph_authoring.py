"""Exact native Team authoring glue over the sole accepted GraphOwner."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol, cast

from contexture.application.managed import GraphOwner
from contexture.application.managed_releases import ReleaseIntentCoordinator
from contexture.core.graph.canonical import (
    canonical_json,
    freeze_json,
    thaw_json,
    validate_id,
)
from contexture.core.graph.errors import GraphError
from contexture.core.graph.events import RevisionState
from contexture.core.graph.policy import VerifiedContext
from contexture.core.graph.releases import ReleaseRequest
from contexture.core.graph.transactions import Preview, TransactionEnvelope

from .graph_native import NativeGraphProvider
from .graph_change_projection import record_team_definition_commit, team_definition_mutation_scope
from oc_app.platform.owner_change_projection import ChangeRecorder


def digest(value: object) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value)).hexdigest()


def draft_subject(draft: Mapping[str, object]) -> dict[str, object]:
    # Governance/outbox updates do not change the immutable business proposal.
    return {key: draft[key] for key in (
        "draft_id", "kind", "title", "reason", "effect", "name", "target_scope",
        "body", "source", "created_by", "project", "created_at",
    )}


@dataclass(frozen=True)
class AuthoringFence:
    """Live trusted Host evidence, never accepted from HTTP/model arguments."""

    context: VerifiedContext
    source_digest: str
    identity_digest: str
    business_version: str

    def as_json(self) -> dict[str, object]:
        return {
            "actor_id": self.context.actor_id, "tenant_id": self.context.tenant_id,
            "authority_revision": self.context.authority_revision,
            "host_permissions": sorted(self.context.host_permissions),
            "source_digest": self.source_digest, "identity_digest": self.identity_digest,
            "business_version": self.business_version,
        }


@dataclass(frozen=True)
class GraphProposal:
    """Operator/source reviewer supplies the full native transaction and targets.

    New IDs, source/template review and executable registrations are explicit.
    A proposal is not approval and cannot create a registry handler.
    """

    proposal_id: str
    draft_digest: str
    envelope: Mapping[str, object]
    source_digest: str
    identity_digest: str
    business_version: str
    target_id: str
    expected_desired_epoch: str
    release_key: str
    expires_at: str
    evaluation: Mapping[str, object]

    def __post_init__(self) -> None:
        validate_id(self.proposal_id)
        validate_id(self.target_id)
        validate_id(self.release_key)
        parsed = TransactionEnvelope.from_json(self.envelope)
        if "approval_ref" in parsed.value:
            raise ValueError("Proposal must not supply approval authority")
        if self.release_key == parsed.value["idempotency_key"]:
            raise ValueError("Graph and release request keys must be distinct")
        object.__setattr__(self, "envelope", cast(Mapping[str, object], parsed.value))
        object.__setattr__(self, "evaluation",
                           cast(Mapping[str, object], freeze_json(self.evaluation)))

    def as_json(self) -> dict[str, object]:
        return {**self.__dict__, "envelope": thaw_json(self.envelope),
                "evaluation": thaw_json(self.evaluation)}


class AuthoringSources(Protocol):
    """Explicit trusted source/value port; no production resolver is assumed.

    hold() must fence source/identity changes for the complete synchronous
    native operation. GraphOwner separately fences current policy and journal.
    resolve() must refresh source review, not hot-evaluate author source.
    """

    def current(self) -> AuthoringFence: ...
    def resolve(self, proposal_id: str) -> GraphProposal: ...
    def hold(self, expected: AuthoringFence) -> AbstractContextManager[None]: ...


class NativeTeamAuthoring:
    def __init__(self, *, owner: GraphOwner, provider: NativeGraphProvider,
                 releases: ReleaseIntentCoordinator, sources: AuthoringSources,
                 record_change: ChangeRecorder | None = None):
        if (not isinstance(owner, GraphOwner) or not isinstance(provider, NativeGraphProvider)
                or not isinstance(releases, ReleaseIntentCoordinator)
                or releases.owner is not owner or releases.manifests is not provider):
            raise TypeError("One real GraphOwner and its native release provider are required")
        self.owner, self.provider, self.releases, self.sources = owner, provider, releases, sources
        self.record_change = record_change

    def set_change_recorder(self, recorder: ChangeRecorder | None) -> None:
        self.record_change = recorder

    def require_actor(self, principal_id: str) -> None:
        if self._fence()[0].context.actor_id != principal_id:
            raise GraphError("permission_denied", "Team and native current actor differ")

    def _fence(self) -> tuple[AuthoringFence, dict[str, object]]:
        fence = self.sources.current()
        if not isinstance(fence, AuthoringFence) or not isinstance(fence.context, VerifiedContext):
            raise GraphError("permission_denied", "Trusted current authoring identity required")
        contracts = self.provider.bridge.contracts
        registry = contracts.registry
        if registry is None:
            raise GraphError("binding_unavailable", "Captured native registry required")
        material = {
            **fence.as_json(), "registry_digest": registry.registry_digest,
            "bindings_digest": digest({
                key: value.as_json() for key, value in contracts.bindings.items()
            }),
            "dependency": contracts.dependency.as_json(),
            "compiler_contract_version": contracts.compiler_contract_version,
            "compiler_build": contracts.compiler_build,
            "environment_compatibility": list(contracts.environment_compatibility),
            "locale": contracts.locale, "profile_identities": thaw_json(contracts.node_extensions),
        }
        return fence, material

    def _proposal(self, draft: Mapping[str, object], proposal_id: str,
                  fence: AuthoringFence) -> GraphProposal:
        proposal = self.sources.resolve(validate_id(proposal_id))
        if (not isinstance(proposal, GraphProposal) or proposal.proposal_id != proposal_id
                or proposal.draft_digest != digest(draft_subject(draft))
                or (proposal.source_digest, proposal.identity_digest, proposal.business_version) !=
                (fence.source_digest, fence.identity_digest, fence.business_version)
                or proposal.envelope["graph_id"] != self.provider.graph_id):
            raise GraphError("approval_stale", "Current exact proposal/source/business identity differs")
        return proposal

    def review(self, draft: Mapping[str, object], proposal_id: str) -> dict:
        fence, material = self._fence()
        with self.sources.hold(fence):
            proposal = self._proposal(draft, proposal_id, fence)
            # reason participates in the native approval subject's command digest.
            # Bind the exact business draft/eval/source/version to that subject.
            envelope = cast(dict[str, object], thaw_json(proposal.envelope))
            envelope["reason"] = str(envelope["reason"]) + "\nTeam-subject:" + digest(
                {"draft": draft_subject(draft), "proposal": proposal.as_json(), "fence": material})
            preview = self.owner.preview(envelope, expires_at=proposal.expires_at)
            self._identity(preview, fence)
            revision = str(int(preview.prepared.base.revision) +
                           (preview.prepared.change.candidate.digest() !=
                            preview.prepared.base.definition_digest))
            candidate = RevisionState(preview.prepared.change.candidate, revision)
            plan = self.provider.compile(candidate)
            release = ReleaseRequest.from_json({
                "schema": "contexture.release-request/v1",
                "graph_id": self.provider.graph_id, "target_id": proposal.target_id,
                "revision": revision, "definition_digest": candidate.definition_digest,
                "manifest_digest": plan.manifest.manifest_digest,
                "expected_desired_epoch": proposal.expected_desired_epoch,
                "idempotency_key": proposal.release_key, "policy": "exact",
                "reason": envelope["reason"],
            })
            review = {
                "schema": "oc.team-graph-review/v1", "proposal_id": proposal_id,
                "proposal_digest": digest(proposal.as_json()), "draft_digest": proposal.draft_digest,
                "fence": material, "envelope": envelope, "preview": preview.as_json(),
                "subject_digest": preview.prepared.approval_subject_digest,
                "release_request": release.as_json(), "release_digest": release.digest(),
                "business_version": proposal.business_version, "evaluation": thaw_json(proposal.evaluation),
            }
            self._recheck(material)
            return {**review, "review_digest": digest(review)}

    @staticmethod
    def _identity(preview: Preview, fence: AuthoringFence) -> None:
        if preview.context != fence.context:
            raise GraphError("permission_denied", "Native and Team current actor/policy differ")

    def _recheck(self, material: Mapping[str, object]) -> None:
        if self._fence()[1] != material:
            raise GraphError("approval_stale", "Source/registry/identity/current policy changed")

    def _validate(self, draft: Mapping[str, object], review: Mapping[str, object]) -> AuthoringFence:
        if (review.get("schema") != "oc.team-graph-review/v1"
                or review.get("review_digest") !=
                digest({key: value for key, value in review.items() if key != "review_digest"})
                or review.get("draft_digest") != digest(draft_subject(draft))):
            raise GraphError("approval_stale", "Exact reviewed Team subject changed")
        fence, material = self._fence()
        if material != review["fence"]:
            raise GraphError("approval_stale", "Source/registry/identity/current policy changed")
        proposal = self._proposal(draft, cast(str, review["proposal_id"]), fence)
        if digest(proposal.as_json()) != review["proposal_digest"]:
            raise GraphError("approval_stale", "Registered proposal changed")
        return fence

    def _preview(self, review: Mapping[str, object], fence: AuthoringFence,
                 approval_ref: str) -> Preview:
        envelope = dict(cast(Mapping[str, object], review["envelope"]))
        envelope["approval_ref"] = validate_id(approval_ref)
        preview = self.owner.preview(envelope,
            expires_at=cast(str, cast(Mapping[str, object], review["preview"])["expires_at"]))
        self._identity(preview, fence)
        if (preview.as_json() != review["preview"]
                or preview.prepared.approval_subject_digest != review["subject_digest"]):
            raise GraphError("approval_stale", "Reproduced native preview differs")
        candidate = RevisionState(preview.prepared.change.candidate,
            cast(str, cast(Mapping[str, object], review["release_request"])["revision"]))
        plan = self.provider.compile(candidate)
        if plan.manifest.manifest_digest != cast(Mapping[str, object],
                                                review["release_request"])["manifest_digest"]:
            raise GraphError("approval_stale", "Captured execution manifest differs")
        return preview

    def _proof(self, reference: str, subject_digest: str, fence: AuthoringFence) -> None:
        with self.owner.release_boundary(write=False) as boundary:
            if boundary.context != fence.context:
                raise GraphError("permission_denied", "Current native policy identity differs")
            boundary.verify_approval(validate_id(reference), subject_digest, required=True)

    def approve(self, draft: Mapping[str, object], review: Mapping[str, object], *,
                reviewed_digest: str, approval_ref: str, release_approval_ref: str) -> None:
        fence = self._validate(draft, review)
        with self.sources.hold(fence):
            if reviewed_digest != review["review_digest"]:
                raise GraphError("approval_stale", "Decision must name the exact reviewed digest")
            self._preview(review, fence, approval_ref)
            self._proof(approval_ref, cast(str, review["subject_digest"]), fence)
            self._proof(release_approval_ref, cast(str, review["release_digest"]), fence)
            self._recheck(cast(Mapping[str, object], review["fence"]))

    def _receipt(self, review: Mapping[str, object], *, release: bool = False) -> dict | None:
        value = cast(Mapping[str, object], review["release_request" if release else "envelope"])
        receipt = self.owner.receipt(cast(str, value["graph_id"]), cast(str, value["idempotency_key"]))
        if receipt is not None:
            expected = review["release_digest"] if release else cast(Mapping[str, object],
                                                review["preview"])["command_digest"]
            if receipt["request_digest"] != expected:
                raise GraphError("idempotency_conflict", "Request key belongs to another exact subject")
            if not release and (receipt["revision"] != cast(Mapping[str, object],
                    review["release_request"])["revision"]
                    or receipt["status"] not in {"committed", "noop"}):
                raise GraphError("contract_mismatch", "Native commit receipt differs")
        return receipt

    def commit(self, draft: Mapping[str, object], review: Mapping[str, object], *,
               approval_ref: str) -> dict:
        fence = self._validate(draft, review)
        with self.sources.hold(fence):
            # Committed receipts remain recoverable after preview/approval expiry.
            # No prior receipt: reproduce under current CAS and approvals, never
            # deserialize Preview authority or blindly replay business commands.
            prior = self._receipt(review)
            if prior is not None:
                self._recheck(cast(Mapping[str, object], review["fence"]))
                self._record_definition_change(draft, review, prior, fence)
                return prior
            preview = self._preview(review, fence, approval_ref)
            self._proof(approval_ref, cast(str, review["subject_digest"]), fence)
            self._recheck(cast(Mapping[str, object], review["fence"]))
            with team_definition_mutation_scope(preview=preview, actor=fence.context.actor_id):
                receipt = self.owner.commit(preview, approval_ref=approval_ref)
                self._record_definition_change(draft, review, receipt, fence)
                return receipt

    def _record_definition_change(self, draft, review, receipt, fence) -> None:
        record_team_definition_commit(
            self.record_change, owner=self.owner, graph_id=str(review["envelope"]["graph_id"]),
            before_revision=str(review["preview"]["base_revision"]), receipt=receipt,
            actor=fence.context.actor_id,
        )

    def request_release(self, draft: Mapping[str, object], review: Mapping[str, object], *,
                        approval_ref: str) -> dict:
        fence = self._validate(draft, review)
        with self.sources.hold(fence):
            if self._receipt(review) is None:
                raise GraphError("not_ready", "Exact Graph commit receipt required")
            prior = self._receipt(review, release=True)
            if prior is not None:
                self._recheck(cast(Mapping[str, object], review["fence"]))
                return cast(dict, prior["operation_result"]["inline"])
            request = dict(cast(Mapping[str, object], review["release_request"]))
            request["approval_ref"] = validate_id(approval_ref)
            self._proof(approval_ref, cast(str, review["release_digest"]), fence)
            self._recheck(cast(Mapping[str, object], review["fence"]))
            return self.releases.request(request).as_json()

    def status(self, review: Mapping[str, object]) -> dict:
        request = cast(Mapping[str, object], review["release_request"])
        status = self.releases.status(cast(str, request["graph_id"]), cast(str, request["target_id"]))
        receipt = self._receipt(review)
        release = self._receipt(review, release=True)
        identity = None if release is None else release["operation_result"]["inline"]["release"]
        desired = any(item["release_epoch"] == identity["release_epoch"]
                      and item["request"]["definition_digest"] == request["definition_digest"]
                      and item["request"]["revision"] == request["revision"]
                      for item in cast(list[dict], status["desired_releases"])) if identity is not None else False
        observations = [
            item for item in cast(list[dict], status["observations_history"])
            if item["release"] == identity
            and item["definition_digest"] == request["definition_digest"]
            and item["manifest_digest"] == request["manifest_digest"]
            and item["revision"] == request["revision"]
        ]
        return {
            "committed": receipt is not None, "requested": release is not None,
            "desired": desired, "observed_history": observations,
            "commit_receipt": receipt, "release_receipt": release,
            "release_status": status,
            # Replay is historical observation, not proof of this process pointer
            # or an external worker's adoption. Those facts are never fabricated.
            "worker_adopted": None, "verified": None,
        }


__all__ = ["AuthoringFence", "AuthoringSources", "GraphProposal", "NativeTeamAuthoring"]
