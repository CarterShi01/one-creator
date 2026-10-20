"""Compose the human-facing HTTP adapters over Module APIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from oc_app.platform.http import BearerAuthenticator, CredentialKindAuthenticator, send_json
from .routes import HANDS_CONTROL_ROUTES, HUMAN_ROUTES
from .routing import ModuleRouteHttpApplication
from .goal import GoalHttpQuery
from .project import ProjectHttpQuery
from .team import TeamHttpQuery
from .work import WorkHttpQuery
from .account import AccountHttpApplication
from .distribution import DistributionHttpApplication
from .assistant import AssistantHttpApplication
from .speech import SpeechHttpApplication
from .notifications import NotificationHttpApplication
from .message import MessageHttpApplication
from .message_commands import MessageCommandHttpApplication


@dataclass(slots=True)
class ModuleQueryHttpApplication:
    controllers: tuple[Any, ...]

    async def try_handle(self, scope: dict, send: Any) -> bool:
        for controller in self.controllers:
            if await controller.try_handle(scope, send):
                return True
        return False


_DISTRIBUTION_PATHS = frozenset({
    "/oc", "/oc.ps1", "/oc-codex.ps1", "/oc-mcp.ps1", "/setup", "/setup-redirect.js",
    "/v1/bootstrap/oc", "/v1/bootstrap/oc.ps1", "/v1/bootstrap/oc-codex.ps1",
    "/v1/bootstrap/oc-mcp.ps1",
})


def path_owner(path: str) -> str | None:
    """Name the path-dispatched application for ``path``, if any.

    Shared with the public-surface contract so a gateway entry is proven to
    reach a real App handler by the same rule the App routes with.
    """
    if path == "/admission" or path.startswith("/v1/account/") or path == "/v1/bootstrap/sessions":
        return "account"
    if path in _DISTRIBUTION_PATHS or path.startswith("/bundle/") or path.startswith("/v1/distribution/"):
        return "distribution"
    return None


@dataclass(slots=True)
class HttpApiApplication:
    """Own all human/general HTTP routing; expose one mount to the Host."""

    module_queries: ModuleQueryHttpApplication
    module_routes: ModuleRouteHttpApplication
    hands_control_routes: ModuleRouteHttpApplication
    account: AccountHttpApplication
    distribution: DistributionHttpApplication
    assistant: AssistantHttpApplication
    notebook_assistant: AssistantHttpApplication
    speech: SpeechHttpApplication
    notifications: NotificationHttpApplication
    messages: MessageHttpApplication
    message_commands: MessageCommandHttpApplication

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if await self.message_commands.try_handle(scope, receive, send):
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
        if await self.assistant.try_handle(scope, receive, send):
            return True
        if await self.notebook_assistant.try_handle(scope, receive, send):
            return True
        if await self.speech.try_handle(scope, receive, send):
            return True
        if await self.notifications.try_handle(scope, receive, send):
            return True
        if await self.messages.try_handle(scope, receive, send):
            return True
        if await self.hands_control_routes.try_handle(scope, receive, send):
            return True
        if await self.module_routes.try_handle(scope, receive, send):
            return True
        if path.startswith("/v1/"):
            await send_json(send, 404, {"error": "not_found"})
            return True
        return False


def build_module_query_api(channels: Any, authenticate: BearerAuthenticator) -> ModuleQueryHttpApplication:
    return ModuleQueryHttpApplication((
        ProjectHttpQuery(authenticate, channels.project_api),
        GoalHttpQuery(authenticate, channels.goal_api),
        WorkHttpQuery(authenticate, channels.work_api),
        TeamHttpQuery(authenticate, channels.team_api),
    ))


def build_module_route_api(
    channels: Any, authenticate: BearerAuthenticator
) -> ModuleRouteHttpApplication:
    return ModuleRouteHttpApplication(authenticate, channels, HUMAN_ROUTES)


def build_http_api(channels: Any, authenticate: BearerAuthenticator) -> HttpApiApplication:
    human = CredentialKindAuthenticator(
        authenticate, denied=frozenset({"bootstrap", "client"}),
    )
    hands_control = CredentialKindAuthenticator(
        authenticate, denied=frozenset({"bootstrap"}),
    )
    return HttpApiApplication(
        module_queries=build_module_query_api(channels, human),
        module_routes=build_module_route_api(channels, human),
        hands_control_routes=ModuleRouteHttpApplication(
            hands_control, channels, HANDS_CONTROL_ROUTES,
        ),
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
            session_secret=channels.account_session_secret,
            session_ttl=channels.account_session_ttl,
        ),
        distribution=DistributionHttpApplication(
            authenticate, channels.distribution_api,
            access_resolver=(
                getattr(channels, "access_resolver", None)
                if getattr(channels, "_authorization_enforced", False) else None
            ),
        ),
        assistant=AssistantHttpApplication(human, channels.assistant_api),
        notebook_assistant=AssistantHttpApplication(
            human, channels.notebook_assistant_api,
            route_prefix="/v1/notebook-assistant", display_name="Notebook Hermes",
        ),
        speech=SpeechHttpApplication(human, channels.speech_api),
        notifications=NotificationHttpApplication(human, channels.notification_api),
        messages=MessageHttpApplication(human, channels.message_api),
        message_commands=MessageCommandHttpApplication(
            authenticate, channels.idea_top3_message_sink,
        ),
    )


__all__ = [
    "HttpApiApplication", "ModuleQueryHttpApplication", "build_http_api",
    "build_module_query_api", "build_module_route_api",
]
