"""Replaceable speech provider boundary."""

from typing import Protocol

from ..api import SpeechAudio


class SpeechProvider(Protocol):
    def capabilities(self) -> dict: ...
    def transcribe(self, audio: bytes, *, media_type: str, language: str) -> str: ...
    def synthesize(self, text: str, *, voice: str, language: str) -> SpeechAudio: ...


__all__ = ["SpeechProvider"]
