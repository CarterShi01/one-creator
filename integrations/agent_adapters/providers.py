"""Supplier edge adapters; no Agent Session control is inferred from delivery."""
from __future__ import annotations

import base64
from collections.abc import Callable
from datetime import datetime
import hashlib
import hmac
import ipaddress
import json
import re
from urllib.parse import urlsplit

from oc_app.modules.automation.delivery.api import AgentDeliveryReceipt, AgentNotificationEvent

from .http import JsonTransport


_SESSION = re.compile(r"^[A-Za-z0-9_-]{1,160}$")


def _secret(value: str, label: str) -> str:
    selected = str(value or "").strip()
    if not selected or len(selected) > 4096 or any(ord(character) < 32 for character in selected):
        raise ValueError(f"invalid {label}")
    return selected


def _public_https(value: str) -> str:
    selected = str(value or "").strip()
    if (len(selected) > 2048 or "\\" in selected
            or any(ord(character) < 32 for character in selected)):
        raise ValueError("notification endpoint must be a public HTTPS URL")
    parsed = urlsplit(selected)
    host = (parsed.hostname or "").lower()
    try:
        parsed.port
    except ValueError as error:
        raise ValueError("notification endpoint must be a public HTTPS URL") from error
    if (parsed.scheme != "https" or not host
            or parsed.username or parsed.password or parsed.fragment):
        raise ValueError("notification endpoint must be a public HTTPS URL")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("notification endpoint cannot be local")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not address.is_global:
            raise ValueError("notification endpoint cannot be a private IP address")
    return selected


def _content(event: AgentNotificationEvent) -> str:
    return (
        f"{event.title}. Durable Message: {event.message_ref}. "
        f"{event.instruction} Notification id: {event.notification_id}."
    )


class WorkBuddyLocalAssistantAdapter:
    endpoint = "https://www.workbuddy.cn/openapi/v2/localassistant/message"

    def __init__(self, *, access_token: str, transport: JsonTransport | None = None) -> None:
        self.access_token = _secret(access_token, "WorkBuddy access token")
        self.transport = transport or JsonTransport()

    def deliver(self, event: AgentNotificationEvent) -> AgentDeliveryReceipt:
        body = json.dumps(
            {"content": _content(event), "msg_type": "text"},
            ensure_ascii=False, separators=(",", ":"),
        ).encode()
        status, response = self.transport.post(self.endpoint, headers={
            "Authorization": "Bearer " + self.access_token,
            "Content-Type": "application/json", "Accept": "application/json",
        }, body=body)
        data = response.get("data") if isinstance(response.get("data"), dict) else {}
        message_id = data.get("message_id")
        if status != 200 or response.get("code") != 0 or not isinstance(message_id, str) or not message_id:
            raise RuntimeError("WorkBuddy did not accept the notification")
        return AgentDeliveryReceipt("provider-accepted", message_id)


class GrokStandardWebhookAdapter:
    def __init__(self, *, endpoint: str, signing_secret: str,
                 clock: Callable[[], str], transport: JsonTransport | None = None) -> None:
        self.endpoint = _public_https(endpoint)
        encoded = _secret(signing_secret, "Grok webhook secret")
        if not encoded.startswith("whsec_"):
            raise ValueError("Grok webhook secret must use the whsec_ format")
        try:
            self.key = base64.b64decode(encoded.removeprefix("whsec_"), validate=True)
        except ValueError as error:
            raise ValueError("invalid Grok webhook secret") from error
        if len(self.key) < 16:
            raise ValueError("invalid Grok webhook secret")
        self.clock = clock
        self.transport = transport or JsonTransport()

    def deliver(self, event: AgentNotificationEvent) -> AgentDeliveryReceipt:
        body = json.dumps(event.public(), ensure_ascii=False, sort_keys=True,
                          separators=(",", ":")).encode()
        now = datetime.fromisoformat(self.clock().replace("Z", "+00:00"))
        timestamp = str(int(now.timestamp()))
        signed = event.notification_id.encode() + b"." + timestamp.encode() + b"." + body
        signature = base64.b64encode(hmac.new(self.key, signed, hashlib.sha256).digest()).decode()
        status, _ = self.transport.post(self.endpoint, headers={
            "Content-Type": "application/json",
            "Webhook-Id": event.notification_id,
            "Webhook-Timestamp": timestamp,
            "Webhook-Signature": "v1," + signature,
        }, body=body)
        if status != 200:
            raise RuntimeError("Grok Bot did not accept the webhook")
        # A 200 means the routine started, not that the Agent completed it.
        return AgentDeliveryReceipt("provider-accepted", event.notification_id)


class DuMateSessionEventAdapter:
    def __init__(self, *, api_key: str, session_id: str,
                 api_base: str = "https://api.dumate.cn/api/v1",
                 transport: JsonTransport | None = None) -> None:
        self.api_key = _secret(api_key, "DuMate API key")
        if not _SESSION.fullmatch(session_id):
            raise ValueError("invalid DuMate Session id")
        self.session_id = session_id
        self.api_base = _public_https(api_base).rstrip("/")
        self.transport = transport or JsonTransport()

    def deliver(self, event: AgentNotificationEvent) -> AgentDeliveryReceipt:
        body = json.dumps({"events": [{
            "type": "user.message",
            "content": [{"type": "text", "text": _content(event)}],
        }]}, ensure_ascii=False, separators=(",", ":")).encode()
        status, response = self.transport.post(
            f"{self.api_base}/sessions/{self.session_id}/events",
            headers={"Authorization": "Bearer " + self.api_key,
                     "Content-Type": "application/json", "Accept": "application/json"}, body=body,
        )
        if status < 200 or status >= 300:
            raise RuntimeError("DuMate did not accept the Session event")
        provider_ref = response.get("id") or response.get("event_id") or event.notification_id
        if not isinstance(provider_ref, str):
            provider_ref = event.notification_id
        return AgentDeliveryReceipt("provider-accepted", provider_ref)


class QwenWorkHookAdapter:
    """Render a pending event when QwenWork calls an authorized Hook bridge.

    This is deliberately not an outbound ``deliver`` implementation: QwenWork
    has no wake API in the documented Hook contract.  The bridge must select a
    pending durable Message only on SessionStart or UserPromptSubmit.
    """

    @staticmethod
    def render(event: AgentNotificationEvent, hook_event_name: str) -> dict:
        if hook_event_name not in {"SessionStart", "UserPromptSubmit"}:
            raise ValueError("QwenWork notification injection needs an activity Hook")
        return {"hookSpecificOutput": {
            "hookEventName": hook_event_name,
            "additionalContext": _content(event),
        }}


__all__ = [
    "DuMateSessionEventAdapter", "GrokStandardWebhookAdapter", "QwenWorkHookAdapter",
    "WorkBuddyLocalAssistantAdapter",
]
