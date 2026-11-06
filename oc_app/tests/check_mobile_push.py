#!/usr/bin/env python3
"""Focused contracts for account-scoped Web Push after native voice retirement."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from contexture import Principal
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from oc_app.bootstrap.storage import registered_schemas, storage_runtime
from oc_app.http_api.notifications import NotificationHttpApplication
from oc_app.modules.message import MessageActor, MessageApplication, ObjectDbMessageRepository
from oc_app.modules.notifications import (
    NotificationActor, NotificationApplication, NotificationPublisher,
    ObjectDbNotificationRepository, PyWebPushProvider,
)
from oc_app.modules.notifications import PushDeliveryError
from storage.api import StorageRuntime


NOW = "2026-09-15T12:00:00Z"


class Auth:
    async def __call__(self, request):
        if request.headers.get("authorization") != "Bearer owner-token":
            return None
        return Principal(subject="owner", claims={"credential_kind": "account-session"})


class FakePush:
    def __init__(self) -> None:
        self.sent: list[tuple[dict, dict]] = []
        self.expire = False

    def capabilities(self):
        return {"configured": True, "public_key": "public"}

    def send(self, subscription: dict, payload: dict):
        if self.expire:
            raise PushDeliveryError("gone", expired=True)
        self.sent.append((subscription, payload))


async def request(app, method: str, path: str, *, raw: bytes = b"", content_type: str = "application/json", token: str = "owner-token"):
    route, _, query = path.partition("?")
    incoming = iter(({"type": "http.request", "body": raw, "more_body": False},))
    sent: list[dict] = []
    handled = await app.try_handle(
        {"type": "http", "method": method, "path": route, "query_string": query.encode(),
         "headers": [(b"authorization", f"Bearer {token}".encode()), (b"content-type", content_type.encode())]},
        lambda: asyncio.sleep(0, result=next(incoming)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    assert handled
    status = next(item["status"] for item in sent if item["type"] == "http.response.start")
    body = b"".join(item.get("body", b"") for item in sent if item["type"] == "http.response.body")
    return status, sent, body


def encoded(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def notification_checks() -> None:
    private_raw = b"\0" * 31 + b"\x01"
    public_raw = ec.derive_private_key(1, ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint,
    )
    valid_public = encoded(public_raw)
    valid_private = encoded(private_raw)
    assert PyWebPushProvider(public_key=valid_public, private_key=valid_private, subject="mailto:ops@example.com").capabilities()["configured"]
    assert not PyWebPushProvider(public_key="bad", private_key=valid_private, subject="mailto:ops@example.com").capabilities()["configured"]
    assert not PyWebPushProvider(public_key=encoded(b"\x04" + b"p" * 64), private_key=valid_private, subject="mailto:ops@example.com").capabilities()["configured"]
    assert not PyWebPushProvider(public_key=valid_public, private_key=valid_private, subject="owner@example.com").capabilities()["configured"]
    assert not PyWebPushProvider(public_key=valid_public, private_key=valid_private, subject="mailto:ops@example.com", ttl=0).capabilities()["configured"]
    with TemporaryDirectory() as directory:
        path = Path(directory) / "object.db"
        storage_runtime(path).initialize()
        repository = ObjectDbNotificationRepository(path)
        provider = FakePush()
        publisher = NotificationPublisher(repository, provider, lambda: NOW)
        api = NotificationApplication(repository, publisher, lambda: NotificationActor("owner", True), lambda: NOW)
        created = api.subscribe(
            endpoint="https://web.push.apple.com/QPUSH/abc",
            p256dh=encoded(b"\x04" + b"p" * 64), auth=encoded(b"a" * 16),
            timezone="Asia/Shanghai", quiet_start="", quiet_end="", target_path="/m",
        )
        subscription_id = created["subscription"]["subscription_id"]
        assert created["created"] and "endpoint" not in created["subscription"]
        assert len(api.list_subscriptions()["subscriptions"]) == 1
        message = {"message_id": "msg_1", "ref": "message://msg_1", "recipient_ref": "principal://owner", "priority": "high", "kind": "action_required"}
        assert publisher.publish(message) == {"attempted": 1, "delivered": 1}
        assert provider.sent[0][1]["data"]["url"] == "/m"
        assert created["subscription"]["target_path"] == "/m"
        assert publisher.publish({**message, "priority": "normal"}) == {"attempted": 0, "delivered": 0}
        api.update(subscription_id, quiet_start="19:00", quiet_end="21:00")
        assert publisher.publish({**message, "message_id": "msg_quiet"}) == {"attempted": 0, "delivered": 0}
        other = NotificationApplication(
            repository, publisher, lambda: NotificationActor("other-founder", True), lambda: NOW,
        )
        assert other.list_subscriptions()["subscriptions"] == []
        assert not other.delete(subscription_id)["deleted"]
        member = NotificationApplication(
            repository, publisher, lambda: NotificationActor("member", False), lambda: NOW,
        )
        assert member.capabilities()["ok"]
        assert member.list_subscriptions()["subscriptions"] == []
        try:
            other.subscribe(
                endpoint="https://web.push.apple.com/QPUSH/abc",
                p256dh=encoded(b"\x04" + b"o" * 64), auth=encoded(b"o" * 16),
            )
        except Exception:
            pass
        else:
            raise AssertionError("another account adopted an existing push endpoint")
        provider.expire = True
        assert publisher.publish({**message, "message_id": "msg_2", "priority": "urgent"}) == {"attempted": 1, "delivered": 0}
        assert api.list_subscriptions()["subscriptions"][0]["enabled"] is False
        assert api.delete(subscription_id)["deleted"] is True

        observed: list[dict] = []
        messages = MessageApplication(
            ObjectDbMessageRepository(path),
            actor=lambda: MessageActor("owner"), clock=lambda: NOW,
            principal_exists=lambda ref: ref == "principal://owner",
            notification_observer=observed.append,
        )
        command = {
            "source_event_key": "waiting:mobile:1", "message_type": "automation.hitl.waiting",
            "recipient_ref": "principal://owner", "summary": "执行等待回答",
            "instruction": "进入现场回答。", "evidence_refs": ("task://demo/1",),
            "subject_refs": ("project://demo",), "occurred_at": NOW,
        }
        messages.publish("automation.prefect", **command)
        messages.publish("automation.prefect", **command)
        assert len(observed) == 1 and observed[0]["priority"] == "urgent"

    # Message remains the one-way authority cutover after its historical
    # predecessors; later owners may only append to the registry.
    migrations = registered_schemas()
    boundary = next(i for i, migration in enumerate(migrations)
                    if migration.migration_id == "message.v1")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "old-object.db"
        StorageRuntime(path=path, migrations=migrations[:boundary]).initialize()
        StorageRuntime(path=path, migrations=migrations[:boundary + 1]).upgrade()
        assert StorageRuntime(path=path, migrations=migrations[:boundary + 1]).check()["migrations"] == boundary + 1


async def notification_http_checks() -> None:
    with TemporaryDirectory() as directory:
        path = Path(directory) / "object.db"
        storage_runtime(path).initialize()
        repository = ObjectDbNotificationRepository(path)
        provider = FakePush()
        publisher = NotificationPublisher(repository, provider, lambda: NOW)
        api = NotificationApplication(repository, publisher, lambda: NotificationActor("owner", True), lambda: NOW)
        http = NotificationHttpApplication(Auth(), api)
        payload = {"endpoint": "https://web.push.apple.com/QPUSH/http", "keys": {"p256dh": encoded(b"\x04" + b"k" * 64), "auth": encoded(b"s" * 16)}, "timezone": "Asia/Shanghai", "target_path": "/m"}
        status, _, body = await request(http, "POST", "/v1/notifications/subscriptions", raw=json.dumps(payload).encode())
        assert status == 201
        response = json.loads(body)
        subscription_id = response["subscription"]["subscription_id"]
        assert response["subscription"]["target_path"] == "/m"
        status, _, body = await request(http, "PATCH", f"/v1/notifications/subscriptions/{subscription_id}", raw=b'{"minimum_severity":"critical"}')
        assert status == 200 and json.loads(body)["subscription"]["minimum_severity"] == "critical"
        status, _, _ = await request(http, "GET", "/v1/notifications/subscriptions", token="bad")
        assert status == 401


def main() -> None:
    notification_checks()
    asyncio.run(notification_http_checks())
    print("mobile push contracts: PASS")


if __name__ == "__main__":
    main()
