"""Compose the human-facing HTTP adapters over Module APIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from oc_app.platform.http import BearerAuthenticator, CredentialKindAuthenticator, send_json
from .routes import HANDS_CONTROL_ROUTES, HUMAN_ROUTES
from .routing import ModuleRouteHttpApplication
from .execution import ExecutionHttpQuery
from .goal import GoalHttpQuery
from .project import ProjectHttpQuery
from .team import TeamHttpQuery
from .work_plan import WorkPlanHttpQuery
from .workitem import WorkItemHttpQuery
from .work import WorkHttpQuery
from .account import AccountHttpApplication
from .agent_run import HermesRunHttpApplication
from .distribution import DistributionHttpApplication
from .maintenance import MaintenanceHttpApplication


@dataclass(slots=True)
class ModuleQueryHttpApplication:
    controllers: tuple[Any, ...]

    async def try_handle(self, scope: dict, send: Any) -> bool:
        for controller in self.controllers:
            if await controller.try_handle(scope, send):
                return True
        return False


@dataclass(slots=True)
class HttpApiApplication:
    """Own all human/general HTTP routing; expose one mount to the Host."""

    module_queries: ModuleQueryHttpApplication
    module_routes: ModuleRouteHttpApplication
    hands_control_routes: ModuleRouteHttpApplication
    account: AccountHttpApplication
    hermes_runs: HermesRunHttpApplication
    distribution: DistributionHttpApplication
    maintenance: MaintenanceHttpApplication

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if await self.module_queries.try_handle(scope, send):
            return True
        if path == "/admission" or path.startswith("/v1/account/") or path == "/v1/bootstrap/sessions":
            await self.account(scope, receive, send)
            return True
        if path == "/v1/agent-runs" or path.startswith("/v1/agent-runs/"):
            await self.hermes_runs(scope, receive, send)
            return True
        if path in {"/oc", "/v1/bootstrap/oc"} or path.startswith("/bundle/") or path.startswith("/v1/distribution/"):
            await self.distribution(scope, receive, send)
            return True
        if await self.maintenance.try_handle(scope, send):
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
        WorkItemHttpQuery(authenticate, channels.workitem_api),
        WorkPlanHttpQuery(authenticate, channels.work_plan_api),
        ExecutionHttpQuery(authenticate, channels.execution_api),
        TeamHttpQuery(authenticate, channels.team_api),
    ))


def build_module_route_api(
    channels: Any, authenticate: BearerAuthenticator
) -> ModuleRouteHttpApplication:
    return ModuleRouteHttpApplication(authenticate, channels, HUMAN_ROUTES)


def build_http_api(channels: Any, authenticate: BearerAuthenticator,
                   maintenance_operation: Any) -> HttpApiApplication:
    human = CredentialKindAuthenticator(
        authenticate, denied=frozenset({"activity", "runner", "bootstrap", "client"}),
    )
    hands_control = CredentialKindAuthenticator(
        authenticate, denied=frozenset({"activity", "runner", "bootstrap"}),
    )
    return HttpApiApplication(
        module_queries=build_module_query_api(channels, human),
        module_routes=build_module_route_api(channels, human),
        hands_control_routes=ModuleRouteHttpApplication(
            hands_control, channels, HANDS_CONTROL_ROUTES,
        ),
        account=AccountHttpApplication(authenticate, channels.account_api),
        hermes_runs=HermesRunHttpApplication(human, channels.agent_run_api),
        distribution=DistributionHttpApplication(authenticate, channels.distribution_api),
        maintenance=MaintenanceHttpApplication(maintenance_operation),
    )


__all__ = [
    "HttpApiApplication", "ModuleQueryHttpApplication", "build_http_api",
    "build_module_query_api", "build_module_route_api",
]
