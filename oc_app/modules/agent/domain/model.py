"""Typed Source Reconciliation state.

The models deliberately contain references, bounded summaries and reviewed owner
operations. Provider transcript items are request-scoped evidence and are never
stored as a second transcript database.
"""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


#: OC keeps a summary and distilled excerpts of a session, never a transcript:
#: one upload is at most this many bytes of UTF-8 text.
MAX_UPLOAD_BYTES = 64 * 1024
#: The one-line summary of a session.
MAX_SUMMARY_CHARS = 280


def canonical_digest(value: object) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class SourceSelector(BaseModel):
    """How a Session record entered OC without OC reading provider history.

    ``session_ref`` / ``agent_ref`` stay only so stored runs (which serialized
    them as ``null``) still load; they must be empty.
    """

    model_config = ConfigDict(extra="forbid")

    #: ``record``: the Agent already wrote with the owning modules' Tools, after
    #: the person agreed in the conversation, and only reports what it produced.
    #: ``scan``: bounded metadata discovered in the Agent's own history. It is
    #: not readable evidence until the person chooses it and the Agent uploads
    #: the excerpts worth keeping.
    kind: Literal["upload", "record", "scan"]
    session_ref: None = None
    agent_ref: None = None
    upload_ref: str | None = Field(default=None, pattern=r"^upload://[a-f0-9]{64}$")

    @model_validator(mode="after")
    def exact_identity(self) -> "SourceSelector":
        if self.kind == "upload" and not self.upload_ref:
            raise ValueError("upload selector requires its stable ref")
        if self.kind in {"record", "scan"} and self.upload_ref:
            raise ValueError(f"a {self.kind} session carries no upload")
        return self


class ReconcileScope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_sessions: int = Field(default=20, ge=1, le=50)
    # The Provider page is 20 items, but one reviewed run may advance through
    # multiple pages. This remains a hard collection budget, not an assertion
    # that the Provider has no more history.
    max_items_per_session: int = Field(default=100, ge=1, le=500)
    kinds: list[str] = Field(default_factory=lambda: ["human", "assistant"], max_length=16)

    @field_validator("kinds")
    @classmethod
    def kinds_are_unique(cls, value: list[str]) -> list[str]:
        normalized = [str(item).strip().lower() for item in value if str(item).strip()]
        if len(normalized) != len(set(normalized)):
            raise ValueError("scope kinds must be unique")
        return normalized


class TeamCandidatePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(default="reconciliation-candidate", min_length=1, max_length=80)
    title: str = Field(default="Agent context candidate", min_length=1, max_length=200)
    reason: str = Field(
        default="Review evidence-backed changes before editing live Team instructions",
        min_length=1, max_length=2_000,
    )
    name: str = Field(default="agent-context", pattern=r"^[a-z][a-z0-9-]{0,63}$")
    target_scope: Literal["role", "resource"] = "resource"
    #: Required: an ``oc.team-graph-draft/1`` document (the Team refuses any other body).
    body: str = Field(min_length=1, max_length=100_000)
    effect: str = Field(default="", max_length=2_000)
    project: str = Field(default="", max_length=128)


class TargetPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_ref: str | None = Field(default=None, pattern=r"^project://[A-Za-z0-9._~-]{1,128}$")
    team_candidate: TeamCandidatePolicy | None = None


class ReconcileOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: str = Field(pattern=r"^rop_[a-f0-9]{32}$")
    owner: Literal["project", "team", "reconciliation"]
    action: Literal["write_project_context", "create_team_draft", "skip_evidence"]
    target_ref: str | None = Field(default=None, max_length=400)
    payload: dict = Field(default_factory=dict)
    evidence_refs: list[str] = Field(default_factory=list, max_length=1_000)
    reason: str = Field(min_length=1, max_length=2_000)


class ReconcilePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.reconcile-plan/1"] = "oc.reconcile-plan/1"
    plan_ref: str = Field(pattern=r"^rplan_[a-f0-9]{32}$")
    run_ref: str = Field(pattern=r"^rrun_[a-f0-9]{32}$")
    operations: list[ReconcileOperation] = Field(min_length=1, max_length=100)
    candidate_coverage: dict[str, list[str]]
    plan_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    created_at: str


class SessionAgent(BaseModel):
    """The Agent connection that uploaded a session (its credential, never a secret)."""

    model_config = ConfigDict(extra="forbid")

    client_id: str = Field(default="", max_length=200)
    label: str = Field(default="", max_length=120)
    kind: str = Field(default="", max_length=40)


#: What one session can produce: a Project page, a Team draft, a Task.
OUTPUT_KINDS = ("page", "team_draft", "task")
#: Outputs one session record keeps (a longer session is several records' worth).
MAX_SESSION_OUTPUTS = 200


class SessionOutput(BaseModel):
    """One thing a session produced, as the Agent reports it: a pointer, never content."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["page", "team_draft", "task"]
    ref: str = Field(min_length=1, max_length=400)
    title: str = Field(default="", max_length=200)


class ReconcileRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_ref: str = Field(pattern=r"^rrun_[a-f0-9]{32}$")
    owner_ref: str
    idempotency_key: str = Field(min_length=1, max_length=256)
    selector: SourceSelector
    scope: ReconcileScope
    target_policy: TargetPolicy
    state: Literal[
        "discovered", "collecting", "awaiting_review", "applying", "failed_retriable",
        "finalized", "dismissed", "aborted",
    ]
    revision: int = Field(ge=1)
    source_summary: list[dict] = Field(default_factory=list, max_length=100)
    candidate_coverage: dict[str, list[str]] = Field(default_factory=dict)
    plan_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    allowed_decisions: list[str] = Field(default_factory=list)
    receipts: list[dict] = Field(default_factory=list)
    # A run is one Agent session record: who uploaded it, when the session
    # took place and one line saying what it was about. Older runs have none.
    requested_by: SessionAgent | None = None
    session_at: str | None = Field(default=None, max_length=64)
    summary: str = Field(default="", max_length=MAX_SUMMARY_CHARS)
    # Scan provenance is metadata only: never the Provider's native session id.
    scanned_at: str | None = Field(default=None, max_length=64)
    scan_source_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    # One invisible marker records a successful empty scan, so "last scanned"
    # remains truthful without inventing a Session row.
    scan_marker: bool = False
    # A recorded session (selector kind ``record``) lists what it produced
    # itself; an uploaded one derives its outputs from the plan and receipts.
    outputs: list[SessionOutput] = Field(default_factory=list, max_length=MAX_SESSION_OUTPUTS)
    created_at: str
    updated_at: str


__all__ = [
    "MAX_SESSION_OUTPUTS", "MAX_SUMMARY_CHARS", "MAX_UPLOAD_BYTES", "OUTPUT_KINDS",
    "ReconcileOperation", "ReconcilePlan", "ReconcileRun", "ReconcileScope",
    "SessionAgent", "SessionOutput", "SourceSelector", "TargetPolicy", "TeamCandidatePolicy",
    "canonical_digest",
]
