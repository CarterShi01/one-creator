"""Compose the human-facing HTTP adapters over Module APIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from oc_app.platform.http import BearerAuthenticator, CredentialKindAuthenticator, send_json
from .routes import HUMAN_ROUTES
from .routing import ModuleRouteHttpApplication
from .project import ProjectHttpQuery
from .project_types import ProjectTypesHttpQuery
from .team import TeamHttpQuery
from .work import WorkHttpQuery
from .account import AccountHttpApplication
from .oauth import OAUTH_PATHS, OAuthHttpApplication
from .distribution import DistributionHttpApplication
from .notifications import NotificationHttpApplication
from .message import MessageHttpApplication
from .message_commands import MessageCommandHttpApplication
from .server_info import ServerInfoHttpApplication
from .usage import UsageHttpApplication
from .session import SessionHttpApplication
from .space import SpaceHttpApplication
from .changes import ChangeStreamHttpApplication
from .hosting_wake import HostingWakeHttpApplication
from .sharing import SharingHttpApplication
from .change_history import ChangeHistoryHttpApplication


@dataclass(slots=True)
class ModuleQueryHttpApplication:
    controllers: tuple[Any, ...]

    async def try_handle(self, scope: dict, send: Any) -> bool:
        for controller in self.controllers:
            if await controller.try_handle(scope, send):
                return True
        return False


_DISTRIBUTION_PATHS = frozenset({
    "/oc", "/oc.ps1", "/oc-codex.ps1", "/oc-mcp.ps1", "/setup", "/api/setup", "/setup-redirect.js",
    "/v1/bootstrap/oc", "/v1/bootstrap/oc.ps1", "/v1/bootstrap/oc-codex.ps1",
    "/v1/bootstrap/oc-mcp.ps1",
})


def path_owner(path: str) -> str | None:
    """Name the path-dispatched application for ``path``, if any.

    Shared with the public-surface contract so a gateway entry is proven to
    reach a real App handler by the same rule the App routes with.
    """
    if path in OAUTH_PATHS:
        return "oauth"
    if path.startswith("/v1/account/"):
        return "account"
    if path in _DISTRIBUTION_PATHS or path.startswith("/bundle/") or path.startswith("/v1/distribution/"):
        return "distribution"
    return None


@dataclass(slots=True)
class HttpApiApplication:
    """Own all human/general HTTP routing; expose one mount to the Host."""

    module_queries: ModuleQueryHttpApplication
    module_routes: ModuleRouteHttpApplication
    account: AccountHttpApplication
    oauth: OAuthHttpApplication
    distribution: DistributionHttpApplication
    notifications: NotificationHttpApplication
    messages: MessageHttpApplication
    message_commands: MessageCommandHttpApplication
    session: SessionHttpApplication | None = None
    server_info: ServerInfoHttpApplication | None = None
    space: SpaceHttpApplication | None = None
    changes: ChangeStreamHttpApplication | None = None
    hosting_wake: HostingWakeHttpApplication | None = None
    usage: UsageHttpApplication | None = None
    sharing: SharingHttpApplication | None = None
    change_history: ChangeHistoryHttpApplication | None = None

    def __post_init__(self) -> None:
        # The session surface composes existing human routes (the Account
        # self projection) through in-process sub-requests.
        if self.session is not None:
            self.session.handle = self.try_handle
        if self.server_info is not None:
            self.server_info.handle = self.try_handle
        if self.changes is not None:
            self.changes.handle = self.try_handle

    @property
    def browser_origins(self) -> tuple[str, ...]:
        return self.session.config.allowed_browser_origins if self.session is not None else ()

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if self.changes is not None and await self.changes.try_handle(scope, receive, send):
            return True
        if self.hosting_wake is not None and await self.hosting_wake.try_handle(scope, receive, send):
            return True
        if self.server_info is not None and await self.server_info.try_handle(scope, receive, send):
            return True
        if self.session is not None and await self.session.try_handle(scope, receive, send):
            return True
        if await self.oauth.try_handle(scope, receive, send):
            return True
        if await self.message_commands.try_handle(scope, receive, send):
            return True
        if self.sharing is not None and await self.sharing.try_handle(scope, receive, send):
            return True
        if await self.module_queries.try_handle(scope, send):
            return True
        owner = path_owner(path)
        if owner == "account":
            await self.account(scope, receive, send)
            return True
        if owner == "distribution":
            await self.distribution(scope, receive, send)
            return True
        if await self.notifications.try_handle(scope, receive, send):
            return True
        if await self.messages.try_handle(scope, receive, send):
            return True
        if self.space is not None and await self.space.try_handle(scope, receive, send):
            return True
        if self.usage is not None and await self.usage.try_handle(scope, receive, send):
            return True
        if self.change_history is not None and await self.change_history.try_handle(scope, receive, send):
            return True
        if await self.module_routes.try_handle(scope, receive, send):
            return True
        if path.startswith("/v1/"):
            await send_json(send, 404, {"error": "not_found"})
            return True
        return False


def build_module_query_api(channels: Any, authenticate: BearerAuthenticator) -> ModuleQueryHttpApplication:
    types = ((ProjectTypesHttpQuery(authenticate, channels.project_types_api),)
             if hasattr(channels, "project_types_api") else ())
    return ModuleQueryHttpApplication((
        *types,
        ProjectHttpQuery(authenticate, channels.project_api),
        WorkHttpQuery(authenticate, channels.work_api),
        TeamHttpQuery(authenticate, channels.team_api),
    ))


def build_module_route_api(
    channels: Any, authenticate: BearerAuthenticator
) -> ModuleRouteHttpApplication:
    return ModuleRouteHttpApplication(authenticate, channels, HUMAN_ROUTES)


def build_http_api(channels: Any, authenticate: BearerAuthenticator) -> HttpApiApplication:
    non_mcp = CredentialKindAuthenticator(
        authenticate, denied=frozenset({"oauth_mcp"}),
    )
    human = CredentialKindAuthenticator(
        authenticate, denied=frozenset({"bootstrap", "client", "oauth_mcp"}),
    )
    return HttpApiApplication(
        module_queries=build_module_query_api(channels, human),
        module_routes=build_module_route_api(channels, human),
        sharing=(SharingHttpApplication(authenticate, channels.sharing_api)
                 if hasattr(channels, "sharing_api") else None),
        change_history=(ChangeHistoryHttpApplication(human, channels.operations_api)
                        if hasattr(channels, "operations_api") else None),
        account=AccountHttpApplication(
            authenticate, channels.account_api,
            access_administration=(
                getattr(channels, "access_admin_api", None)
                if getattr(channels, "_authorization_enforced", False) else None
            ),
            project_access_administration=(
                getattr(channels, "project_access_admin_api", None)
                if getattr(channels, "_authorization_enforced", False) else None
            ),
            access_resolver=(
                getattr(channels, "access_resolver", None)
                if getattr(channels, "_authorization_enforced", False) else None
            ),
        ),
        oauth=OAuthHttpApplication(
            authenticate=authenticate,
            store=channels.account_oauth,
            issuer=authenticate.auth.issuer if authenticate.auth is not None else "",
            resource=authenticate.auth.resource if authenticate.auth is not None else "",
            consent=getattr(channels, "automation_api", None),
        ),
        distribution=DistributionHttpApplication(
            non_mcp, channels.distribution_api,
            access_resolver=(
                getattr(channels, "access_resolver", None)
                if getattr(channels, "_authorization_enforced", False) else None
            ),
        ),
        notifications=NotificationHttpApplication(human, channels.notification_api),
        messages=MessageHttpApplication(human, channels.message_api),
        message_commands=MessageCommandHttpApplication(
            non_mcp, channels.idea_top3_message_sink,
        ),
        session=SessionHttpApplication(
            authenticate=authenticate,
            account_api=channels.account_api,
            session_secret=channels.account_session_secret,
            session_ttl=channels.account_session_ttl,
        ),
        server_info=ServerInfoHttpApplication(human),
        usage=UsageHttpApplication(human),
        changes=(
            ChangeStreamHttpApplication(
                human, channels.resource_changes,
                access_resolver=(
                    getattr(channels, "access_resolver", None)
                    if getattr(channels, "_authorization_enforced", False) else None
                ),
            )
            if getattr(channels, "resource_changes", None) is not None else None
        ),
        space=(SpaceHttpApplication(human, channels.space_api)
               if getattr(channels, "space_api", None) is not None else None),
        hosting_wake=(
            HostingWakeHttpApplication(non_mcp, channels.resource_changes, channels.hosting_wake)
            if getattr(channels, "resource_changes", None) is not None
            and getattr(channels, "hosting_wake", None) is not None else None
        ),
    )


__all__ = [
    "HttpApiApplication", "ModuleQueryHttpApplication", "build_http_api",
    "build_module_query_api", "build_module_route_api",
]
