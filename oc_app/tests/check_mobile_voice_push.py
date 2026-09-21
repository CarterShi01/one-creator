#!/usr/bin/env python3
"""Focused contracts for speech wrapping and account-scoped Web Push."""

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
from oc_app.http_api.speech import SpeechHttpApplication
from oc_app.modules.founder_communication.adapters import ObjectDbFounderSignalRepository
from oc_app.modules.founder_communication.api import FounderCommunicationActor
from oc_app.modules.founder_communication.application import FounderCommunicationApplication
from oc_app.modules.notifications import (
    NotificationActor, NotificationApplication, NotificationPublisher,
    ObjectDbNotificationRepository, PyWebPushProvider,
)
from oc_app.modules.notifications import PushDeliveryError
from oc_app.modules.speech.application import SpeechActor, SpeechApplication, SpeechAudio
from oc_app.modules.speech.adapters import OpenAISpeechProvider
from storage.api import StorageRuntime


NOW = "2026-09-15T12:00:00Z"


class Auth:
    async def __call__(self, request):
        if request.headers.get("authorization") != "Bearer owner-token":
            return None
        return Principal(subject="owner", claims={"credential_kind": "account-session"})


class FakeSpeech:
    def __init__(self, configured: bool = True) -> None:
        self.configured = configured
        self.transcriptions: list[tuple[bytes, str, str]] = []

    def capabilities(self):
        return {"configured": self.configured, "provider": "fake", "transcription_model": "fake-stt", "tts_model": "fake-tts", "default_voice": "test"}

    def transcribe(self, audio: bytes, *, media_type: str, language: str):
        self.transcriptions.append((audio, media_type, language))
        return "  这是可编辑的转写  "

    def synthesize(self, text: str, *, voice: str, language: str):
        return SpeechAudio((f"{language}:{voice}:{text}").encode(), "audio/aac")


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


class CapturingOpenAI(OpenAISpeechProvider):
    def __init__(self) -> None:
        super().__init__(api_key="server-secret")
        self.requests: list[tuple[str, bytes, str, str]] = []

    def _request(self, path: str, data: bytes, content_type: str, accept: str) -> bytes:
        self.requests.append((path, data, content_type, accept))
        return b'{"text":"adapter transcript"}' if path.endswith("/transcriptions") else b"aac-audio"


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


async def speech_checks() -> None:
    provider = FakeSpeech()
    api = SpeechApplication(provider, actor=lambda: SpeechActor("account://owner", frozenset({"assistant.use"})))
    http = SpeechHttpApplication(Auth(), api)
    status, _, body = await request(http, "POST", "/v1/speech/transcriptions?language=zh", raw=b"voice", content_type="audio/mp4")
    assert status == 200 and json.loads(body)["text"] == "这是可编辑的转写"
    assert provider.transcriptions == [(b"voice", "audio/mp4", "zh")]
    status, sent, body = await request(http, "POST", "/v1/speech/synthesis", raw=json.dumps({"text": "Hermes 回复", "language": "zh"}).encode())
    assert status == 200 and body == b"zh::Hermes \xe5\x9b\x9e\xe5\xa4\x8d"
    headers = dict(next(item["headers"] for item in sent if item["type"] == "http.response.start"))
    assert headers[b"content-type"] == b"audio/aac" and headers[b"cache-control"] == b"no-store"
    status, _, _ = await request(http, "POST", "/v1/speech/transcriptions", raw=b"voice", content_type="text/plain")
    assert status == 422
    status, _, _ = await request(http, "GET", "/v1/speech/capabilities", token="bad")
    assert status == 401

    openai = CapturingOpenAI()
    assert not OpenAISpeechProvider(api_key="server-secret", timeout_seconds=0).capabilities()["configured"]
    assert openai.transcribe(b"iphone-audio", media_type="audio/mp4", language="zh") == "adapter transcript"
    path, raw, content_type, accept = openai.requests[-1]
    assert path == "/v1/audio/transcriptions" and b'name="model"' in raw and b'name="file"; filename="recording.m4a"' in raw
    assert b'\r\n\r\nzh\r\n' in raw and content_type.startswith("multipart/form-data; boundary=oc-") and accept == "application/json"
    audio = openai.synthesize("Hermes reply", voice="", language="en")
    path, raw, content_type, accept = openai.requests[-1]
    body = json.loads(raw)
    assert path == "/v1/audio/speech" and body == {
        "model": "gpt-4o-mini-tts", "input": "Hermes reply", "voice": "marin",
        "instructions": "Speak naturally in English.", "response_format": "aac",
    }
    assert content_type == "application/json" and accept == "audio/aac" and audio.data == b"aac-audio"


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
        signal = {"signal_id": "fs_1", "severity": "high", "mode": "action_required", "blocking": False, "action_ref": {"href": "/?msg=fs_1"}}
        assert publisher.publish(signal) == {"attempted": 1, "delivered": 1}
        assert provider.sent[0][1]["data"]["url"] == "/m"
        assert created["subscription"]["target_path"] == "/m"
        assert publisher.publish({**signal, "severity": "info"}) == {"attempted": 0, "delivered": 0}
        api.update(subscription_id, quiet_start="19:00", quiet_end="21:00")
        assert publisher.publish({**signal, "signal_id": "fs_quiet"}) == {"attempted": 0, "delivered": 0}
        other = NotificationApplication(
            repository, publisher, lambda: NotificationActor("other-founder", True), lambda: NOW,
        )
        assert other.list_subscriptions()["subscriptions"] == []
        assert not other.delete(subscription_id)["deleted"]
        member = NotificationApplication(
            repository, publisher, lambda: NotificationActor("member", False), lambda: NOW,
        )
        try:
            member.capabilities()
        except PermissionError:
            pass
        else:
            raise AssertionError("a non-founder managed Founder notifications")
        try:
            other.subscribe(
                endpoint="https://web.push.apple.com/QPUSH/abc",
                p256dh=encoded(b"\x04" + b"o" * 64), auth=encoded(b"o" * 16),
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("another account adopted an existing push endpoint")
        provider.expire = True
        assert publisher.publish({**signal, "signal_id": "fs_2", "severity": "critical"}) == {"attempted": 1, "delivered": 0}
        assert api.list_subscriptions()["subscriptions"][0]["enabled"] is False
        assert api.delete(subscription_id)["deleted"] is True

        observed: list[dict] = []
        founder = FounderCommunicationApplication(
            ObjectDbFounderSignalRepository(path),
            actor=lambda: FounderCommunicationActor("owner", True),
            clock=lambda: NOW,
            notification_observer=observed.append,
        )
        command = {
            "source_event_id": "waiting:mobile:1", "signal_type": "automation.hitl.waiting",
            "summary": "执行等待回答", "guide": "进入现场回答。",
            "evidence_ref": {"label": "Task", "href": "task://1"},
            "action_ref": {"label": "进入现场", "href": "/?v=workbench"},
            "subject_refs": ("project://demo",), "occurred_at": NOW,
        }
        founder.publish("automation.prefect", **command)
        founder.publish("automation.prefect", **command)
        assert len(observed) == 1 and observed[0]["blocking"] is True

    # The notification owner must remain the final migration so deployed
    # ledgers can upgrade by appending one entry.
    migrations = registered_schemas()
    assert migrations[-1].migration_id == "notification.v1"
    with TemporaryDirectory() as directory:
        path = Path(directory) / "old-object.db"
        StorageRuntime(path=path, migrations=migrations[:-1]).initialize()
        storage_runtime(path).upgrade()
        assert storage_runtime(path).check()["migrations"] == len(migrations)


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
    asyncio.run(speech_checks())
    notification_checks()
    asyncio.run(notification_http_checks())
    print("mobile voice + push contracts: PASS")


if __name__ == "__main__":
    main()
