"""Speech provider adapters and environment selection."""

from __future__ import annotations

import os

from ..application import SpeechNotConfigured
from .openai import OpenAISpeechProvider
from .tokenhub import TokenHubSpeechProvider


class UnconfiguredSpeechProvider:
    def __init__(self, provider: str) -> None:
        self.provider = provider or "unknown"

    def capabilities(self) -> dict:
        return {
            "configured": False,
            "provider": self.provider,
            "transcription_model": "",
            "tts_model": "",
            "default_voice": "",
        }

    def transcribe(self, audio: bytes, *, media_type: str, language: str) -> str:
        raise SpeechNotConfigured("speech provider is not configured")

    def synthesize(self, text: str, *, voice: str, language: str):
        raise SpeechNotConfigured("speech provider is not configured")


def speech_provider_from_environment():
    provider = os.environ.get("OC_SPEECH_PROVIDER", "").strip().lower()
    if provider in {"", "openai"}:
        return OpenAISpeechProvider.from_environment()
    if provider in {"tokenhub", "tencent", "tencent-tokenhub"}:
        return TokenHubSpeechProvider.from_environment()
    return UnconfiguredSpeechProvider(provider)


__all__ = [
    "OpenAISpeechProvider", "TokenHubSpeechProvider", "UnconfiguredSpeechProvider",
    "speech_provider_from_environment",
]
