"""OpenAI Audio API adapter. Keys never cross this server boundary."""

from __future__ import annotations

import json
import os
import secrets
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..application import SpeechAudio, SpeechNotConfigured, SpeechUpstreamError


_EXTENSIONS = {
    "audio/aac": "aac", "audio/mp4": "m4a", "audio/mpeg": "mp3",
    "audio/ogg": "ogg", "audio/wav": "wav", "audio/webm": "webm",
    "video/mp4": "mp4",
}
_MAX_RESPONSE_BYTES = 20 * 1024 * 1024


def _timeout_from_environment() -> float:
    try:
        return float(os.environ.get("OC_SPEECH_TIMEOUT_SECONDS", "45"))
    except ValueError:
        return 0.0


def _environment_or_default(name: str, default: str) -> str:
    return os.environ.get(name, "").strip() or default


class OpenAISpeechProvider:
    def __init__(self, *, api_key: str = "", base_url: str = "https://api.openai.com",
                 transcription_model: str = "gpt-4o-transcribe",
                 tts_model: str = "gpt-4o-mini-tts", default_voice: str = "marin",
                 timeout_seconds: float = 45.0) -> None:
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.transcription_model = transcription_model.strip()
        self.tts_model = tts_model.strip()
        self.default_voice = default_voice.strip()
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_environment(cls) -> "OpenAISpeechProvider":
        provider = os.environ.get("OC_SPEECH_PROVIDER", "").strip().lower()
        key = os.environ.get("OC_SPEECH_OPENAI_API_KEY", "").strip()
        return cls(
            api_key=key if provider in {"openai", ""} else "",
            base_url=_environment_or_default(
                "OC_SPEECH_OPENAI_BASE_URL", "https://api.openai.com",
            ),
            transcription_model=_environment_or_default(
                "OC_SPEECH_TRANSCRIBE_MODEL", "gpt-4o-transcribe",
            ),
            tts_model=_environment_or_default(
                "OC_SPEECH_TTS_MODEL", "gpt-4o-mini-tts",
            ),
            default_voice=_environment_or_default("OC_SPEECH_TTS_VOICE", "marin"),
            timeout_seconds=_timeout_from_environment(),
        )

    def capabilities(self) -> dict:
        return {
            "configured": bool(
                self.api_key and self.base_url and self.transcription_model
                and self.tts_model and self.default_voice and self.timeout_seconds > 0
            ),
            "provider": "openai",
            "transcription_model": self.transcription_model,
            "tts_model": self.tts_model,
            "default_voice": self.default_voice,
        }

    def _request(self, path: str, data: bytes, content_type: str, accept: str) -> bytes:
        if not self.capabilities()["configured"]:
            raise SpeechNotConfigured("speech provider is not configured")
        endpoint = self.base_url + (path[3:] if self.base_url.endswith("/v1") and path.startswith("/v1/") else path)
        request = Request(
            endpoint, data=data, method="POST",
            headers={
                "authorization": "Bearer " + self.api_key,
                "content-type": content_type,
                "accept": accept,
                "user-agent": "one-creator-speech/1",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read(_MAX_RESPONSE_BYTES + 1)
                if len(raw) > _MAX_RESPONSE_BYTES:
                    raise SpeechUpstreamError("speech provider response is too large")
                return raw
        except HTTPError as error:
            raise SpeechUpstreamError(f"speech provider rejected request ({error.code})") from error
        except (URLError, TimeoutError, OSError) as error:
            raise SpeechUpstreamError("speech provider is unreachable") from error

    def transcribe(self, audio: bytes, *, media_type: str, language: str) -> str:
        boundary = "oc-" + secrets.token_hex(16)
        fields = [("model", self.transcription_model)]
        if language != "auto":
            fields.append(("language", language))
        parts: list[bytes] = []
        for name, value in fields:
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
            )
        extension = _EXTENSIONS.get(media_type, "audio")
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"recording.{extension}\"\r\nContent-Type: {media_type}\r\n\r\n".encode()
            + audio + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        raw = self._request(
            "/v1/audio/transcriptions", b"".join(parts),
            f"multipart/form-data; boundary={boundary}", "application/json",
        )
        try:
            value = json.loads(raw)
            text = value["text"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as error:
            raise SpeechUpstreamError("speech provider returned an invalid transcript") from error
        return str(text)

    def synthesize(self, text: str, *, voice: str, language: str) -> SpeechAudio:
        instructions = {
            "zh": "Speak naturally in Mandarin Chinese.",
            "en": "Speak naturally in English.",
        }.get(language, "Speak naturally in the language of the input text.")
        payload = json.dumps({
            "model": self.tts_model,
            "input": text,
            "voice": voice or self.default_voice,
            "instructions": instructions,
            "response_format": "aac",
        }, ensure_ascii=False, separators=(",", ":")).encode()
        return SpeechAudio(
            self._request("/v1/audio/speech", payload, "application/json", "audio/aac"),
            "audio/aac",
        )


__all__ = ["OpenAISpeechProvider"]
