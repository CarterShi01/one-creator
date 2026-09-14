"""Transport-neutral speech capability with a replaceable provider."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from ..api import (
    MAX_AUDIO_BYTES, MAX_SPEECH_TEXT, MEDIA_TYPES, SpeechAudio,
    SpeechUpstreamError,
)
from ..domain import SpeechActor, require_speech
from .ports import SpeechProvider


@dataclass(slots=True)
class SpeechApplication:
    provider: SpeechProvider
    actor: Callable[[], SpeechActor]

    def _authorize(self) -> None:
        require_speech(self.actor())

    async def capabilities(self) -> dict:
        self._authorize()
        value = await asyncio.to_thread(self.provider.capabilities)
        return {
            "ok": True,
            "configured": bool(value.get("configured")),
            "provider": str(value.get("provider") or "unknown"),
            "transcription_model": str(value.get("transcription_model") or ""),
            "tts_model": str(value.get("tts_model") or ""),
            "default_voice": str(value.get("default_voice") or ""),
            "max_audio_bytes": MAX_AUDIO_BYTES,
            "max_text_chars": MAX_SPEECH_TEXT,
            "media_types": sorted(MEDIA_TYPES),
        }

    async def transcribe(self, audio: bytes, *, media_type: str, language: str = "auto") -> dict:
        self._authorize()
        selected_type = str(media_type or "").split(";", 1)[0].strip().lower()
        if selected_type not in MEDIA_TYPES:
            raise ValueError("unsupported audio media type")
        if not audio:
            raise ValueError("audio is required")
        if len(audio) > MAX_AUDIO_BYTES:
            raise OverflowError("audio_too_large")
        selected_language = _language(language)
        text = await asyncio.to_thread(
            self.provider.transcribe, bytes(audio),
            media_type=selected_type, language=selected_language,
        )
        transcript = str(text or "").strip()
        if not transcript:
            raise SpeechUpstreamError("speech provider returned an empty transcript")
        return {"ok": True, "text": transcript, "language": selected_language}

    async def synthesize(self, text: str, *, voice: str = "", language: str = "auto") -> SpeechAudio:
        self._authorize()
        selected_text = str(text or "").strip()
        if not selected_text:
            raise ValueError("text is required")
        if len(selected_text) > MAX_SPEECH_TEXT:
            raise OverflowError("speech_text_too_large")
        return await asyncio.to_thread(
            self.provider.synthesize, selected_text,
            voice=str(voice or "").strip(), language=_language(language),
        )


def _language(value: str) -> str:
    selected = str(value or "auto").strip().lower().replace("_", "-")
    aliases = {"auto": "auto", "zh": "zh", "zh-cn": "zh", "en": "en", "en-us": "en"}
    if selected not in aliases:
        raise ValueError("language must be auto, zh or en")
    return aliases[selected]


__all__ = [
    "MAX_AUDIO_BYTES", "MAX_SPEECH_TEXT", "MEDIA_TYPES", "SpeechApplication",
    "SpeechAudio", "SpeechProvider", "SpeechUpstreamError",
]
