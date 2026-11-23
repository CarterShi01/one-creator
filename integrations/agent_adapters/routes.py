"""Deployment-owned route file -> provider-neutral OC notification publisher."""
from __future__ import annotations

import json
import re
from pathlib import Path

from oc_app.modules.automation.delivery.api import AgentNotificationPublisher, AgentNotificationRoute

from .providers import (
    DuMateSessionEventAdapter, GrokStandardWebhookAdapter, WorkBuddyLocalAssistantAdapter,
)


_ENVIRONMENT = re.compile(r"^[A-Z][A-Z0-9_]{0,127}$")
_PROVIDERS = {"workbuddy", "grok-bot", "du-mate"}


def _credential(environment, name: object) -> str:
    selected = str(name or "")
    if not _ENVIRONMENT.fullmatch(selected):
        raise ValueError("notification credential must name an environment secret")
    value = str(environment.get(selected) or "")
    if not value:
        raise RuntimeError(f"missing Agent notification credential: {selected}")
    return value


def routes_from_file(*, path: Path, clock, environment) -> AgentNotificationPublisher:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema") != "oc.agent-notification-routes/1":
        raise ValueError("unsupported Agent notification route file")
    rows = document.get("routes")
    if not isinstance(rows, list) or len(rows) > 64:
        raise ValueError("invalid Agent notification routes")
    routes = []
    for raw in rows:
        if not isinstance(raw, dict) or raw.get("provider") not in _PROVIDERS:
            raise ValueError("unsupported Agent notification route provider")
        settings = raw.get("settings")
        if not isinstance(settings, dict):
            raise ValueError("Agent notification route settings are required")
        # Route files can name secret locations but never contain secret values.
        forbidden = {key for key in settings if any(word in key.lower() for word in ("token", "secret", "api_key"))}
        if forbidden:
            raise ValueError("Agent notification route settings cannot contain credentials")
        credential = _credential(environment, raw.get("credential_env"))
        provider = raw["provider"]
        if provider == "workbuddy":
            if settings:
                raise ValueError("WorkBuddy route has no endpoint override")
            adapter = WorkBuddyLocalAssistantAdapter(access_token=credential)
        elif provider == "grok-bot":
            if set(settings) != {"endpoint"}:
                raise ValueError("Grok Bot route needs only its endpoint")
            adapter = GrokStandardWebhookAdapter(
                endpoint=str(settings["endpoint"]), signing_secret=credential, clock=clock,
            )
        else:
            if set(settings) - {"session_id", "api_base"} or "session_id" not in settings:
                raise ValueError("DuMate route needs a Session id and optional API base")
            adapter = DuMateSessionEventAdapter(
                api_key=credential, session_id=str(settings["session_id"]),
                api_base=str(settings.get("api_base") or "https://api.dumate.cn/api/v1"),
            )
        routes.append(AgentNotificationRoute(
            route_id=str(raw.get("route_id") or ""),
            principal_ref=str(raw.get("principal_ref") or ""),
            provider=provider,
            minimum_priority=str(raw.get("minimum_priority") or "high"),
            deliver=adapter.deliver,
        ))
    return AgentNotificationPublisher(routes)


__all__ = ["routes_from_file"]
