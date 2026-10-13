"""Speech input/output capability surrounding, but not replacing, Hermes."""

from .adapters import (
    OpenAISpeechProvider, TokenHubSpeechProvider, speech_provider_from_environment,
)
from .application import SpeechActor, SpeechApplication, SpeechProvider

__all__ = [
    "OpenAISpeechProvider", "SpeechActor", "SpeechApplication", "SpeechProvider",
    "TokenHubSpeechProvider", "speech_provider_from_environment",
]
