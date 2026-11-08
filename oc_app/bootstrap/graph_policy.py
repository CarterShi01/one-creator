"""OC governance for the managed graph (decisions 2 and C7 of the 2.0 plan).

Maps OC's live request identity onto Contexture's ``HostPolicy`` port:

* every authenticated OC caller may read the served graph;
* Founder / tenant admin humans may preview, commit, approve and release;
* Agents (hand, OAuth MCP and machine client credentials) may only preview:
  they propose, and a human commits (no self-approval);
* the deployment itself acts through :meth:`OCHostPolicy.deployment`, an
  explicit in-process scope used only by trusted composition code (seed and
  release of a freshly deployed build), never reachable from a request.

Approvals are explicit records: a Founder approves one exact preview subject
digest; the approval expires with the preview. One approval covers the draft
and every ``protected_dependents`` entry, because the subject digest binds the
complete protection report.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
from threading import Lock
from typing import Any

from contexture.core.graph.errors import GraphError
from contexture.core.graph.policy import (
    AdmissionDecision,
    AdmissionRequest,
    VerifiedApproval,
    VerifiedContext,
)
from contexture.core.principal import Principal, current_principal

READ = frozenset({"graph.read", "graph.catalog", "graph.watch"})
PROPOSE = READ | {"graph.preview"}
EDIT = PROPOSE | {"graph.transition", "release.request", "graph.approve"}
# The release worker (prepare/swap/observe) acts only as the deployment.
DEPLOY = EDIT | {"graph.bootstrap", "graph.bootstrap.preview", "graph.roots", "graph.import_history",
                 "release.prepare", "release.swap", "release.observe"}

AGENT_CREDENTIALS = frozenset({"hand", "oauth_mcp", "client"})
DEPLOYMENT_ACTOR = "oc.deployment"
DEPLOYMENT_TENANT = "oc.deployment"
_PREVIEW_OPERATIONS = frozenset({"graph.preview", "graph.bootstrap.preview"})


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def later(now: str, seconds: int) -> str:
    moment = datetime.strptime(now, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (moment + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _permissions(caller: Any, principal: Principal) -> frozenset[str]:
    kind = str(principal.claims.get("credential_kind") or "")
    if kind in AGENT_CREDENTIALS:
        return PROPOSE
    return EDIT if bool(getattr(caller, "founder", False)) else READ


@dataclass(frozen=True)
class _Approval:
    actor_id: str
    tenant_id: str
    authority_revision: str
    subject_digest: str
    expires_at: str


class OCHostPolicy:
    """The production ``HostPolicy`` for OC (identity, admission, approvals).

    ``caller`` resolves the live OC ``Caller`` of the current request
    (``ApplicationServices.caller``); it must consult server-side authority,
    never client claims alone. ``selection`` returns the node IDs a context may
    route to (default: every served node; Team/Project attenuation stays in
    the existing OC catalog and Tool bodies).
    """

    def __init__(self, caller: Callable[[], Any], *, clock: Callable[[], str] = utc_now,
                 approval_seconds: int = 900):
        if not callable(caller):
            raise TypeError("A live OC caller resolver is required")
        self._caller = caller
        self._clock = clock
        self._approval_seconds = approval_seconds
        self._deployment: ContextVar[VerifiedContext | None] = ContextVar(
            "oc-graph-deployment", default=None)
        self._approvals: dict[str, _Approval] = {}
        self._lock = Lock()
        self._fence = Lock()

    # -- identity ---------------------------------------------------------

    @contextmanager
    def deployment(self, reason: str) -> Iterator[VerifiedContext]:
        """Trusted composition-only scope for seeding and deploy releases."""
        if not reason:
            raise ValueError("deployment scope requires a reason")
        context = VerifiedContext(DEPLOYMENT_ACTOR, DEPLOYMENT_TENANT, "1", DEPLOY)
        token = self._deployment.set(context)
        try:
            yield context
        finally:
            self._deployment.reset(token)

    def principal_context(self, principal: Principal | None = None) -> VerifiedContext:
        principal = principal or current_principal()
        if principal is None:
            raise GraphError("permission_denied", "Authenticated OC caller required")
        try:
            caller = self._caller()
        except PermissionError as error:
            raise GraphError("permission_denied", "OC caller refused") from error
        actor = str(getattr(caller, "principal_id", "") or "")
        if not actor or actor == DEPLOYMENT_ACTOR:
            raise GraphError("permission_denied", "OC caller has no usable identity")
        tenant = str(getattr(caller, "tenant_id", None) or "personal")
        revision = int(getattr(caller, "permission_revision", 0) or 0) + int(
            getattr(caller, "access_revision", 0) or 0)
        return VerifiedContext(actor, tenant, str(revision), _permissions(caller, principal))

    def current(self) -> VerifiedContext:
        deployment = self._deployment.get()
        return deployment if deployment is not None else self.principal_context()

    def actor_ref(self, context: VerifiedContext) -> str:
        return f"{context.tenant_id}:{context.actor_id}"

    @contextmanager
    def hold(self, context: VerifiedContext) -> Iterator[None]:
        # Authority fence: admission and append happen under one held decision.
        with self._fence:
            yield

    # -- admission --------------------------------------------------------

    def decide(self, request: AdmissionRequest) -> AdmissionDecision:
        context = request.context
        operation = request.operation
        allowed = operation in context.host_permissions
        if operation in _PREVIEW_OPERATIONS:
            allowed = "graph.preview" in context.host_permissions or operation in context.host_permissions
        scope = frozenset((*request.impact, *request.reference_targets)) if allowed else frozenset()
        # Decision 2: a human commit needs one explicit approval of the exact
        # preview (which binds protected_dependents); the deployment does not.
        required = (allowed and operation == "graph.transition"
                    and context.actor_id != DEPLOYMENT_ACTOR)
        return AdmissionDecision(allowed, context.authority_revision, scope, approval_required=required)

    async def authorize_request(self, request: Any) -> AdmissionDecision:
        """Read admission, attenuated by the principal's surface ceiling claim.

        ``contexture_select`` on the verified token bounds what this principal
        may route to in the served generation (static-gateway parity); a
        request header can only narrow it further.
        """
        from .graph_selection import principal_ceiling
        context = request.context
        allowed = "graph.read" in context.host_permissions
        scope = frozenset(request.requested_ids) if allowed else frozenset()
        if allowed and self._deployment.get() is None:
            ceiling = principal_ceiling(request.current_index.definition, current_principal())
            if ceiling is not None:
                scope &= ceiling
        return AdmissionDecision(allowed, context.authority_revision, scope)

    # -- approvals --------------------------------------------------------

    def approve(self, subject_digest: str, *, context: VerifiedContext | None = None) -> str:
        """Record the current Founder's approval of one exact preview subject."""
        context = context or self.current()
        if "graph.approve" not in context.host_permissions:
            raise GraphError("permission_denied", "Only a Founder or tenant admin approves graph changes")
        now = self._clock()
        record = _Approval(context.actor_id, context.tenant_id, context.authority_revision,
                           subject_digest, later(now, self._approval_seconds))
        reference = "oc.approval." + hashlib.sha256(
            f"{context.tenant_id}\0{context.actor_id}\0{subject_digest}\0{now}".encode()).hexdigest()[:32]
        with self._lock:
            self._approvals = {k: v for k, v in self._approvals.items() if v.expires_at > now}
            self._approvals[reference] = record
        return reference

    def verify_approval(self, context: VerifiedContext, reference: str, subject_digest: str,
                        now: str) -> VerifiedApproval:
        if context.actor_id == DEPLOYMENT_ACTOR and self._deployment.get() == context:
            # The deployed build is the reviewed authority for seed/release.
            return VerifiedApproval(context.actor_id, context.tenant_id, context.authority_revision,
                                    subject_digest, later(now, 300))
        with self._lock:
            record = self._approvals.get(reference)
        if (record is None or record.subject_digest != subject_digest
                or (record.actor_id, record.tenant_id) != (context.actor_id, context.tenant_id)
                or record.expires_at <= now
                or "graph.approve" not in context.host_permissions):
            raise GraphError("approval_stale", "No current Founder approval for this exact change")
        return VerifiedApproval(record.actor_id, record.tenant_id, context.authority_revision,
                                subject_digest, record.expires_at)

    # GraphOwner's ``approvals`` port.
    def verify(self, context: VerifiedContext, reference: str, subject_digest: str,
               now: str) -> VerifiedApproval:
        return self.verify_approval(context, reference, subject_digest, now)


class RequestAuthority:
    """ManagedRuntime ``authority`` port backed by :class:`OCHostPolicy`."""

    def __init__(self, policy: OCHostPolicy):
        self._policy = policy

    async def verify(self, request: Any) -> AdmissionDecision:
        return await self._policy.authorize_request(request)


__all__ = ["DEPLOY", "EDIT", "OCHostPolicy", "PROPOSE", "READ", "RequestAuthority"]
