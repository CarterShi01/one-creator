"""Ports owned by the Agent module.

Bootstrap injects every one of them; the module imports no other module.
"""

from __future__ import annotations

from typing import Protocol

from ..domain import ReconcilePlan, ReconcileRun


class SessionRepository(Protocol):
    """Session runs, their exact plans and operation receipts (``reconcile_*``)."""

    def run(self, run_ref: str, owner_ref: str) -> ReconcileRun: ...
    def replay(self, owner_ref: str, idempotency_key: str) -> ReconcileRun | None: ...
    def list_runs(self, owner_ref: str, limit: int = 100,
                  client_id: str = "") -> list[ReconcileRun]: ...
    def put_run(self, run: ReconcileRun, *, expected_revision: int | None) -> None: ...
    def put_plan(self, plan: ReconcilePlan) -> None: ...
    def plan(self, run_ref: str, plan_digest: str) -> ReconcilePlan: ...
    def receipt(self, run_ref: str, operation_id: str) -> dict | None: ...
    def begin_operation(self, run_ref: str, operation_id: str, receipt: dict, *, at: str) -> tuple[dict, bool]: ...
    def complete_operation(self, run_ref: str, operation_id: str, receipt: dict, *, at: str) -> None: ...


class AccountCredentials(Protocol):
    """Account: a person's credentials (no secret ever leaves Account)."""

    def list_credentials(self, owner: str) -> list[dict]: ...


class OAuthClients(Protocol):
    """Account: the OAuth client an Agent registered itself as."""

    def get_client(self, client_id: str) -> dict | None: ...


class WorkPresence(Protocol):
    """Work: an Agent's registration and reachability rows."""

    def forget_client(self, owner: str, client_id: str) -> dict: ...


class ProjectWriter(Protocol):
    """Project: where an approved session writes Project resources."""

    def list_projects(self, *args: object, **kwargs: object) -> object: ...
    def read_resource(self, *args: object, **kwargs: object) -> object: ...
    def write_resource(self, *args: object, **kwargs: object) -> object: ...


class TeamDrafts(Protocol):
    """Team: where an approved session proposes Team drafts."""

    def create_draft(self, **payload: object) -> object: ...


__all__ = [
    "AccountCredentials", "OAuthClients", "ProjectWriter", "SessionRepository",
    "TeamDrafts", "WorkPresence",
]
