"""Authenticated binary HTTP routes for speech input and output."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any
from urllib.parse import parse_qs

from contexture.core.principal import bound

from oc_app.modules.speech.api import (
    MAX_AUDIO_BYTES, SpeechAPI, SpeechError, SpeechNotConfigured,
)
from oc_app.platform.http import BearerAuthenticator, headers, send_json, web_request


logger = logging.getLogger(__name__)


async def _body(receive: Any, limit: int) -> bytes:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") == "http.disconnect":
            raise asyncio.CancelledError
        if message.get("type") != "http.request":
            continue
        chunk = message.get("body") or b""
        if len(raw) + len(chunk) > limit:
            raise OverflowError("body_too_large")
        raw.extend(chunk)
        if not message.get("more_body"):
            return bytes(raw)


async def _audio(send: Any, status: int, data: bytes, media_type: str) -> None:
    await send({
        "type": "http.response.start", "status": status,
        "headers": [
            (b"content-type", media_type.encode("ascii")),
            (b"content-length", str(len(data)).encode("ascii")),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ],
    })
    await send({"type": "http.response.body", "body": data})


class SpeechHttpApplication:
    route_prefix = "/v1/speech"

    def __init__(self, authenticate: BearerAuthenticator, api: SpeechAPI) -> None:
        self.authenticate = authenticate
        self.api = api

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path != self.route_prefix and not path.startswith(self.route_prefix + "/"):
            return False
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        method = str(scope.get("method") or "GET").upper()
        try:
            with bound(principal):
                if method == "GET" and path == self.route_prefix + "/capabilities":
                    value = await self.api.capabilities()
                    await send_json(send, 200, value)
                    return True
                if method == "POST" and path == self.route_prefix + "/transcriptions":
                    raw = await _body(receive, MAX_AUDIO_BYTES)
                    query = parse_qs(bytes(scope.get("query_string") or b"").decode())
                    media_type = headers(scope).get("content-type", "")
                    language = (query.get("language") or ["auto"])[0]
                    logger.info(
                        "speech transcription received media_type=%s bytes=%d language=%s",
                        media_type, len(raw), language,
                    )
                    try:
                        value = await self.api.transcribe(
                            raw, media_type=media_type, language=language,
                        )
                    except SpeechError:
                        logger.warning(
                            "speech transcription failed media_type=%s bytes=%d language=%s",
                            media_type, len(raw), language,
                        )
                        raise
                    logger.info(
                        "speech transcription completed media_type=%s bytes=%d chars=%d",
                        media_type, len(raw), len(str(value.get("text") or "")),
                    )
                    await send_json(send, 200, value)
                    return True
                if method == "POST" and path == self.route_prefix + "/synthesis":
                    raw = await _body(receive, 16 * 1024)
                    try:
                        body = json.loads(raw or b"{}")
                    except (UnicodeDecodeError, json.JSONDecodeError) as error:
                        raise ValueError("invalid_body") from error
                    if not isinstance(body, dict):
                        raise ValueError("invalid_body")
                    result = await self.api.synthesize(
                        body.get("text", ""), voice=body.get("voice", ""),
                        language=body.get("language", "auto"),
                    )
                    await _audio(send, 200, result.data, result.media_type)
                    return True
                await send_json(send, 404, {"error": "not_found"})
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
        except PermissionError as error:
            await send_json(send, 403, {"error": "forbidden", "detail": str(error)})
        except SpeechNotConfigured as error:
            await send_json(send, 503, {"error": error.code, "detail": "语音服务尚未配置"})
        except SpeechError as error:
            await send_json(send, 502, {"error": error.code, "detail": str(error)})
        except (TypeError, ValueError) as error:
            await send_json(send, 422, {"error": "speech_invalid", "detail": str(error)})
        return True


__all__ = ["SpeechHttpApplication"]
