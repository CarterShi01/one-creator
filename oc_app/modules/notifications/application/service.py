"""Account-scoped subscription use cases and FounderSignal delivery policy."""

from __future__ import annotations

import base64
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import hashlib
import ipaddress
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..domain import SEVERITIES
from .ports import NotificationRepository, PushDeliveryError, PushProvider


_RANK = {"ok": 0, "info": 1, "high": 2, "critical": 3}


@dataclass(frozen=True, slots=True)
class NotificationActor:
    principal_id: str
    founder: bool = False


def _key(value: str, *, minimum: int, exact: int | None = None) -> str:
    selected = str(value or "").strip()
    try:
        raw = base64.b64decode(
            selected + "=" * (-len(selected) % 4), altchars=b"-_", validate=True,
        )
    except Exception as error:
        raise ValueError("invalid push subscription key") from error
    if len(raw) < minimum or (exact is not None and len(raw) != exact):
        raise ValueError("invalid push subscription key")
    if exact == 65 and raw[:1] != b"\x04":
        raise ValueError("invalid push subscription key")
    return selected


def _endpoint(value: str) -> str:
    selected = str(value or "").strip()
    parsed = urlparse(selected)
    host = (parsed.hostname or "").lower()
    if len(selected) > 2048 or parsed.scheme != "https" or not host or parsed.username or parsed.password:
        raise ValueError("invalid push endpoint")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("push endpoint cannot be an IP address")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("invalid push endpoint host")
    return selected


def _time(value: str) -> str:
    selected = str(value or "").strip()
    if not selected:
        return ""
    try:
        parsed = datetime.strptime(selected, "%H:%M")
    except ValueError as error:
        raise ValueError("quiet time must use HH:MM") from error
    return parsed.strftime("%H:%M")


def _timezone(value: str) -> str:
    selected = str(value or "UTC").strip()
    try:
        ZoneInfo(selected)
    except ZoneInfoNotFoundError as error:
        raise ValueError("unknown timezone") from error
    return selected


def _target_path(value: str) -> str:
    selected = str(value or "/").strip()
    if selected not in {"/", "/m"}:
        raise ValueError("target_path must be / or /m")
    return selected


def _public(value: dict) -> dict:
    return {key: value.get(key) for key in (
        "subscription_id", "enabled", "minimum_severity", "quiet_start",
        "quiet_end", "timezone", "target_path", "created_at", "updated_at",
        "last_success_at", "last_failure_at",
    )}


@dataclass(slots=True)
class NotificationPublisher:
    repository: NotificationRepository
    provider: PushProvider
    clock: Callable[[], str]

    @staticmethod
    def _selected(signal: dict) -> bool:
        return bool(signal.get("blocking")) or signal.get("severity") == "critical" or (
            signal.get("mode") == "action_required" and signal.get("severity") == "high"
        )

    @staticmethod
    def _quiet(subscription: dict, signal: dict, now: datetime) -> bool:
        if signal.get("blocking") or signal.get("severity") == "critical":
            return False
        start, end = subscription.get("quiet_start"), subscription.get("quiet_end")
        if not start or not end or start == end:
            return False
        try:
            local = now.astimezone(ZoneInfo(subscription.get("timezone") or "UTC")).strftime("%H:%M")
        except ZoneInfoNotFoundError:
            local = now.astimezone(ZoneInfo("UTC")).strftime("%H:%M")
        return start <= local < end if start < end else local >= start or local < end

    def _deliver(self, subscription: dict, payload: dict) -> bool:
        now = self.clock()
        try:
            self.provider.send(subscription, payload)
        except PushDeliveryError as error:
            self.repository.delivery(subscription["subscription_id"], succeeded=False, now=now, disable=error.expired)
            return False
        except Exception:
            self.repository.delivery(subscription["subscription_id"], succeeded=False, now=now)
            return False
        self.repository.delivery(subscription["subscription_id"], succeeded=True, now=now)
        return True

    def publish(self, signal: dict) -> dict:
        if not self._selected(signal) or not self.provider.capabilities().get("configured"):
            return {"attempted": 0, "delivered": 0}
        now = datetime.fromisoformat(self.clock().replace("Z", "+00:00"))
        severity = str(signal.get("severity") or "info")
        action = signal.get("action_ref") if isinstance(signal.get("action_ref"), dict) else {}
        url = str(action.get("href") or "/")
        if not url.startswith("/") or url.startswith("//"):
            url = "/"
        attempted = delivered = 0
        for subscription in self.repository.enabled():
            minimum = str(subscription.get("minimum_severity") or "high")
            if _RANK.get(severity, -1) < _RANK.get(minimum, 2) and not signal.get("blocking"):
                continue
            if self._quiet(subscription, signal, now):
                continue
            target_path = _target_path(str(subscription.get("target_path") or "/"))
            target_url = "/m" if target_path == "/m" and not url.startswith("/m") else url
            payload = {
                "title": "One Creator 有事项待处理",
                "body": "需要你处理一条关键事项。打开 Cockpit 查看详情。",
                "tag": str(signal.get("signal_id") or "founder-signal"),
                "data": {"url": target_url, "signal_id": str(signal.get("signal_id") or "")},
            }
            attempted += 1
            delivered += 1 if self._deliver(subscription, payload) else 0
        return {"attempted": attempted, "delivered": delivered}

    def test(self, subscription: dict) -> bool:
        target_path = _target_path(str(subscription.get("target_path") or "/"))
        return self._deliver(subscription, {
            "title": "One Creator 通知已连接",
            "body": "这台设备可以接收需要你处理的关键事项。",
            "tag": "notification-test", "data": {"url": target_path},
        })


@dataclass(slots=True)
class NotificationApplication:
    repository: NotificationRepository
    publisher: NotificationPublisher
    actor: Callable[[], NotificationActor]
    clock: Callable[[], str]

    def _principal(self) -> str:
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("Founder notifications are founder-only")
        value = str(actor.principal_id or "").strip()
        if not value:
            raise PermissionError("account identity is required")
        return value

    def capabilities(self) -> dict:
        self._principal()
        value = self.publisher.provider.capabilities()
        return {"ok": True, "configured": bool(value.get("configured")), "public_key": str(value.get("public_key") or ""), "minimum_severities": list(SEVERITIES)}

    def list_subscriptions(self) -> dict:
        principal = self._principal()
        return {"ok": True, "subscriptions": [_public(row) for row in self.repository.list_for(principal)]}

    def subscribe(self, *, endpoint: str, p256dh: str, auth: str, minimum_severity: str = "high",
                  quiet_start: str = "22:00", quiet_end: str = "08:00", timezone: str = "UTC",
                  target_path: str = "/") -> dict:
        principal = self._principal()
        selected_endpoint = _endpoint(endpoint)
        severity = str(minimum_severity or "high").strip().lower()
        if severity not in SEVERITIES:
            raise ValueError("minimum_severity must be high or critical")
        digest = hashlib.sha256(selected_endpoint.encode()).hexdigest()
        now = self.clock()
        value = {
            "schema": "oc.notification-subscription/1",
            "subscription_id": "nsub_" + hashlib.sha256((principal + "\0" + selected_endpoint).encode()).hexdigest()[:32],
            "principal_id": principal, "endpoint_digest": digest, "endpoint": selected_endpoint,
            "p256dh": _key(p256dh, minimum=65, exact=65), "auth": _key(auth, minimum=16, exact=16), "enabled": True,
            "minimum_severity": severity, "quiet_start": _time(quiet_start), "quiet_end": _time(quiet_end),
            "timezone": _timezone(timezone), "target_path": _target_path(target_path),
            "created_at": now, "updated_at": now,
        }
        result = self.repository.put(value)
        return {"ok": True, "created": result["created"], "subscription": _public(result["subscription"])}

    def update(self, subscription_id: str, **changes: object) -> dict:
        principal = self._principal()
        allowed = {"enabled", "minimum_severity", "quiet_start", "quiet_end", "timezone", "target_path"}
        if set(changes) - allowed:
            raise ValueError("unsupported notification preference")
        normalized: dict[str, object] = {}
        if "enabled" in changes:
            if type(changes["enabled"]) is not bool:
                raise ValueError("enabled must be boolean")
            normalized["enabled"] = changes["enabled"]
        if "minimum_severity" in changes:
            severity = str(changes["minimum_severity"] or "").lower()
            if severity not in SEVERITIES:
                raise ValueError("minimum_severity must be high or critical")
            normalized["minimum_severity"] = severity
        for field in ("quiet_start", "quiet_end"):
            if field in changes:
                normalized[field] = _time(str(changes[field] or ""))
        if "timezone" in changes:
            normalized["timezone"] = _timezone(str(changes["timezone"] or ""))
        if "target_path" in changes:
            normalized["target_path"] = _target_path(str(changes["target_path"] or ""))
        value = self.repository.update(subscription_id, principal, normalized, self.clock())
        return {"ok": True, "subscription": _public(value)}

    def delete(self, subscription_id: str) -> dict:
        return {"ok": True, "deleted": self.repository.delete(subscription_id, self._principal())}

    def test(self, subscription_id: str) -> dict:
        principal = self._principal()
        value = self.repository.get(subscription_id)
        if value is None or value.get("principal_id") != principal:
            raise KeyError(subscription_id)
        if not value.get("enabled"):
            raise ValueError("subscription is disabled")
        return {"ok": True, "delivered": self.publisher.test(value)}


__all__ = ["NotificationActor", "NotificationApplication", "NotificationPublisher", "SEVERITIES"]
