"""Tencent TokenHub speech adapter for Hy ASR and MiniMax TTS."""

from __future__ import annotations

import base64
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..application import SpeechAudio, SpeechNotConfigured, SpeechUpstreamError


_ENCODINGS_BY_MEDIA_TYPE = {
    "audio/aac": ("aac",),
    # Safari records an ISO-BMFF stream as audio/mp4. TokenHub deployments
    # differ on whether that container is named m4a or mp4, so retry the
    # alternate declaration only when the first valid response is empty.
    "audio/mp4": ("m4a", "mp4"),
    "audio/mpeg": ("mp3",),
    "audio/ogg": ("ogg",),
    "audio/wav": ("wav",),
    "audio/webm": ("webm",),
    "video/mp4": ("mp4", "m4a"),
}
_MAX_JSON_RESPONSE_BYTES = 24 * 1024 * 1024
_MAX_AUDIO_RESPONSE_BYTES = 10 * 1024 * 1024


def _timeout_from_environment() -> float:
    try:
        return float(os.environ.get("OC_SPEECH_TIMEOUT_SECONDS", "45"))
    except ValueError:
        return 0.0


def _environment_or_default(name: str, default: str) -> str:
    return os.environ.get(name, "").strip() or default


class TokenHubSpeechProvider:
    """Use TokenHub's native JSON speech endpoints, not its chat-compatible API."""

    def __init__(
        self,
        *,
        api_key: str = "",
        base_url: str = "https://tokenhub.tencentmaas.com",
        transcription_model: str = "hy-asr-3.0-preview",
        tts_model: str = "minimax-speech-2.8-turbo",
        default_voice: str = "minimax_55e81114-ce7e-4ca1",
        timeout_seconds: float = 45.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.transcription_model = transcription_model.strip()
        self.tts_model = tts_model.strip()
        self.default_voice = default_voice.strip()
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_environment(cls) -> "TokenHubSpeechProvider":
        provider = os.environ.get("OC_SPEECH_PROVIDER", "").strip().lower()
        key = os.environ.get("OC_SPEECH_TOKENHUB_API_KEY", "").strip()
        return cls(
            api_key=key if provider in {"tokenhub", "tencent", "tencent-tokenhub"} else "",
            base_url=_environment_or_default(
                "OC_SPEECH_TOKENHUB_BASE_URL", "https://tokenhub.tencentmaas.com",
            ),
            transcription_model=_environment_or_default(
                "OC_SPEECH_TRANSCRIBE_MODEL", "hy-asr-3.0-preview",
            ),
            tts_model=_environment_or_default(
                "OC_SPEECH_TTS_MODEL", "minimax-speech-2.8-turbo",
            ),
            default_voice=_environment_or_default(
                "OC_SPEECH_TTS_VOICE", "minimax_55e81114-ce7e-4ca1",
            ),
            timeout_seconds=_timeout_from_environment(),
        )

    def capabilities(self) -> dict:
        return {
            "configured": bool(
                self.api_key
                and self.base_url
                and self.transcription_model
                and self.tts_model
                and self.default_voice
                and self.timeout_seconds > 0
            ),
            "provider": "tencent-tokenhub",
            "transcription_model": self.transcription_model,
            "tts_model": self.tts_model,
            "default_voice": self.default_voice,
        }

    def _request(self, path: str, payload: dict) -> bytes:
        if not self.capabilities()["configured"]:
            raise SpeechNotConfigured("speech provider is not configured")
        endpoint = self.base_url + (
            path[3:] if self.base_url.endswith("/v1") and path.startswith("/v1/") else path
        )
        request = Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(),
            method="POST",
            headers={
                "authorization": "Bearer " + self.api_key,
                "content-type": "application/json",
                "accept": "application/json",
                "user-agent": "one-creator-speech/1",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read(_MAX_JSON_RESPONSE_BYTES + 1)
                if len(raw) > _MAX_JSON_RESPONSE_BYTES:
                    raise SpeechUpstreamError("speech provider response is too large")
                return raw
        except HTTPError as error:
            raise SpeechUpstreamError(
                f"speech provider rejected request ({error.code})",
            ) from error
        except (URLError, TimeoutError, OSError) as error:
            raise SpeechUpstreamError("speech provider is unreachable") from error

    def transcribe(self, audio: bytes, *, media_type: str, language: str) -> str:
        encoded = base64.b64encode(audio).decode("ascii")
        encodings = _ENCODINGS_BY_MEDIA_TYPE.get(media_type, ("auto",))
        text: object = ""
        for encoding in encodings:
            payload = {
                "model": self.transcription_model,
                "data": encoded,
                "voice_encode_format": encoding,
            }
            if language != "auto":
                payload["source"] = language
            raw = self._request("/v1/wand/asrproxy/sync_transcribe", payload)
            try:
                value = json.loads(raw)
                if value.get("status") not in {None, "completed"}:
                    raise KeyError("incomplete transcript")
                text = value["output"]["text"]
            except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as error:
                raise SpeechUpstreamError("speech provider returned an invalid transcript") from error
            if str(text or "").strip():
                break
        return str(text)

    def synthesize(self, text: str, *, voice: str, language: str) -> SpeechAudio:
        payload = {
            "model": self.tts_model,
            "text": text,
            "voice_setting": {
                "voice_id": voice or self.default_voice,
                "speed": 1,
                "vol": 1,
                "pitch": 0,
            },
            "audio_setting": {
                "sample_rate": 32000,
                "bitrate": 128000,
                "format": "mp3",
                "channel": 1,
            },
            "subtitle_enable": False,
            "output_format": "hex",
        }
        raw = self._request("/v1/wand/minimax-tts/sync_tts", payload)
        try:
            value = json.loads(raw)
            base_response = value.get("base_resp") or {}
            if base_response.get("status_code") not in {None, 0}:
                raise KeyError("provider status")
            data = value["data"]
            if data.get("status") not in {None, 2}:
                raise KeyError("incomplete audio")
            encoded_audio = data["audio"]
            if not isinstance(encoded_audio, str) or len(encoded_audio) > _MAX_AUDIO_RESPONSE_BYTES * 2:
                raise ValueError("audio response size")
            audio = bytes.fromhex(encoded_audio)
            if not audio:
                raise ValueError("empty audio")
        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
            KeyError,
            TypeError,
            ValueError,
        ) as error:
            raise SpeechUpstreamError("speech provider returned invalid audio") from error
        return SpeechAudio(audio, "audio/mpeg")


__all__ = ["TokenHubSpeechProvider"]
