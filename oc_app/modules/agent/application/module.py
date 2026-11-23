"""The Agent module, assembled from what bootstrap injects."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from oc_app.platform.resource_changes import ChangePublisher

from .lifecycle import AgentLifecycle
from .ports import AccountCredentials, OAuthClients, ProjectWriter, SessionRepository, TeamDrafts, WorkPresence
from .roster import AgentRoster, calling_credential
from .self_description import AgentSelfDescriptionApplication
from .sessions import AgentSessions


class AgentModule:
    """Sessions, self-description, roster and disconnect coordination of connected Agents."""

    def __init__(
        self, *,
        sessions: SessionRepository,
        project: ProjectWriter,
        team: TeamDrafts,
        credentials: AccountCredentials,
        clients: OAuthClients,
        content_store: Any,
        owner_ref: Callable[[], str],
        owner_id: Callable[[], object],
        clock: Callable[[], str],
        renewal_horizon_seconds: int,
        changes: ChangePublisher | None = None,
        history: Any = None,
        presence: WorkPresence | None = None,
        credential: Callable[[], dict] = calling_credential,
    ) -> None:
        self.sessions = AgentSessions(
            sessions,
            changes=changes,
            actor_ref=owner_ref,
            project_api=project,
            team_api=team,
            clock=clock,
            requester=credential,
        )
        self.self_description = AgentSelfDescriptionApplication(
            content_store, credential=credential,
            clock=clock, changes=changes, history=history,
        )
        self.roster = AgentRoster(
            credentials=credentials, clients=clients, owner=owner_id, clock=clock,
            renewal_horizon_seconds=renewal_horizon_seconds,
        )
        self.lifecycle = AgentLifecycle(presence)

    @property
    def presence(self) -> WorkPresence | None:
        return self.lifecycle.presence

    @presence.setter
    def presence(self, value: WorkPresence | None) -> None:
        self.lifecycle.presence = value

    def disconnected(self, owner: str, client_id: str) -> dict | None:
        return self.lifecycle.disconnected(owner, client_id)


__all__ = ["AgentModule"]
