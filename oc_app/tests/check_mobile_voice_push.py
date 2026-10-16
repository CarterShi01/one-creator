#!/usr/bin/env python3
"""Focused contracts for speech wrapping and account-scoped Web Push."""

from __future__ import annotations

import asyncio
import base64
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from contexture import Principal
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from mcp.server.transport_security import (
    TransportSecurityMiddleware, TransportSecuritySettings,
)

from oc_app.bootstrap.storage import registered_schemas, storage_runtime
from oc_app.hosts.service.application import ServiceHost
from oc_app.http_api.notifications import NotificationHttpApplication
from oc_app.http_api.speech import SpeechHttpApplication
from oc_app.modules.message import MessageActor, MessageApplication, ObjectDbMessageRepository
from oc_app.modules.notifications import (
    NotificationActor, NotificationApplication, NotificationPublisher,
    ObjectDbNotificationRepository, PyWebPushProvider,
)
from oc_app.modules.notifications import PushDeliveryError
from oc_app.modules.speech.application import SpeechActor, SpeechApplication, SpeechAudio
from oc_app.modules.speech.adapters import (
    OpenAISpeechProvider, TokenHubSpeechProvider, speech_provider_from_environment,
)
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


class CapturingTokenHub(TokenHubSpeechProvider):
    def __init__(self) -> None:
        super().__init__(api_key="server-secret")
        self.requests: list[tuple[str, dict]] = []
        self.empty_transcriptions = 0

    def _request(self, path: str, payload: dict) -> bytes:
        self.requests.append((path, payload))
        if path.endswith("sync_transcribe"):
            if self.empty_transcriptions:
                self.empty_transcriptions -= 1
                return b'{"status":"completed","output":{"text":""}}'
            return b'{"status":"completed","output":{"text":"tokenhub transcript"}}'
        return json.dumps({
            "data": {"audio": b"mp3-audio".hex(), "status": 2},
            "base_resp": {"status_code": 0, "status_msg": "success"},
        }).encode()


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


async def request_host(app, method: str, path: str, *, raw: bytes, content_type: str):
    route, _, query = path.partition("?")
    incoming = iter(({"type": "http.request", "body": raw, "more_body": False},))
    sent: list[dict] = []
    await app(
        {"type": "http", "method": method, "path": route,
         "query_string": query.encode(),
         "headers": [(b"authorization", b"Bearer owner-token"),
                     (b"content-type", content_type.encode())]},
        lambda: asyncio.sleep(0, result=next(incoming)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    status = next(item["status"] for item in sent if item["type"] == "http.response.start")
    body = b"".join(item.get("body", b"") for item in sent if item["type"] == "http.response.body")
    return status, body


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

    # MCP's transport middleware must retain Host/Origin protection for the
    # shared facade without imposing MCP's JSON-only POST rule on binary APIs.
    host = ServiceHost(
        compiled=None, server=None, mcp=None, http=http, authenticate=Auth(),
        security=TransportSecurityMiddleware(TransportSecuritySettings(
            enable_dns_rebinding_protection=False,
        )),
    )
    status, body = await request_host(
        host, "POST", "/v1/speech/transcriptions?language=zh",
        raw=b"host-voice", content_type="audio/mpeg",
    )
    assert status == 200 and json.loads(body)["text"] == "这是可编辑的转写"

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

    tokenhub = CapturingTokenHub()
    assert tokenhub.transcribe(b"iphone-audio", media_type="audio/mp4", language="zh") == "tokenhub transcript"
    path, body = tokenhub.requests[-1]
    assert path == "/v1/wand/asrproxy/sync_transcribe"
    assert body == {
        "model": "hy-asr-3.0-preview",
        "data": base64.b64encode(b"iphone-audio").decode("ascii"),
        "voice_encode_format": "m4a",
        "source": "zh",
    }
    tokenhub.empty_transcriptions = 1
    assert tokenhub.transcribe(
        b"iphone-audio", media_type="audio/mp4", language="auto",
    ) == "tokenhub transcript"
    assert [body["voice_encode_format"] for _, body in tokenhub.requests[-2:]] == [
        "m4a", "mp4",
    ]
    audio = tokenhub.synthesize("Hermes reply", voice="", language="zh")
    path, body = tokenhub.requests[-1]
    assert path == "/v1/wand/minimax-tts/sync_tts"
    assert body["model"] == "minimax-speech-2.8-turbo"
    assert body["voice_setting"]["voice_id"] == "minimax_55e81114-ce7e-4ca1"
    assert body["audio_setting"]["format"] == "mp3" and "language_boost" not in body
    assert audio.data == b"mp3-audio" and audio.media_type == "audio/mpeg"

    tokenhub_environment = {
        "OC_SPEECH_PROVIDER": "tokenhub",
        "OC_SPEECH_TOKENHUB_API_KEY": "server-secret",
    }
    with patch.dict(os.environ, tokenhub_environment, clear=True):
        selected = speech_provider_from_environment()
        assert isinstance(selected, TokenHubSpeechProvider)
        assert selected.capabilities()["configured"]
    with patch.dict(os.environ, {
        "OC_SPEECH_PROVIDER": "openai",
        "OC_SPEECH_OPENAI_API_KEY": "server-secret",
        "OC_SPEECH_TRANSCRIBE_MODEL": "",
        "OC_SPEECH_TTS_MODEL": "",
        "OC_SPEECH_TTS_VOICE": "",
    }, clear=True):
        selected = speech_provider_from_environment()
        assert isinstance(selected, OpenAISpeechProvider)
        assert selected.capabilities() == {
            "configured": True,
            "provider": "openai",
            "transcription_model": "gpt-4o-transcribe",
            "tts_model": "gpt-4o-mini-tts",
            "default_voice": "marin",
        }
    with patch.dict(os.environ, {"OC_SPEECH_PROVIDER": "retired-provider"}, clear=True):
        selected = speech_provider_from_environment()
        assert selected.capabilities() == {
            "configured": False,
            "provider": "retired-provider",
            "transcription_model": "",
            "tts_model": "",
            "default_voice": "",
        }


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
    asyncio.run(speech_checks())
    notification_checks()
    asyncio.run(notification_http_checks())
    print("mobile voice + push contracts: PASS")


if __name__ == "__main__":
    main()
