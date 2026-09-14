"""Public speech contract exposed to human HTTP adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_SPEECH_TEXT = 4096
MEDIA_TYPES = frozenset({
    "audio/aac", "audio/mp4", "audio/mpeg", "audio/ogg", "audio/wav",
    "audio/webm", "video/mp4",
})


class SpeechError(RuntimeError):
    code = "speech_unavailable"


class SpeechNotConfigured(SpeechError):
    code = "speech_not_configured"


class SpeechUpstreamError(SpeechError):
    code = "speech_upstream_error"


@dataclass(frozen=True, slots=True)
class SpeechAudio:
    data: bytes
    media_type: str


class SpeechAPI(Protocol):
    async def capabilities(self) -> dict: ...
    async def transcribe(self, audio: bytes, *, media_type: str, language: str = "auto") -> dict: ...
    async def synthesize(self, text: str, *, voice: str = "", language: str = "auto") -> SpeechAudio: ...


__all__ = [
    "MAX_AUDIO_BYTES", "MAX_SPEECH_TEXT", "MEDIA_TYPES", "SpeechAPI",
    "SpeechAudio", "SpeechError", "SpeechNotConfigured", "SpeechUpstreamError",
]
