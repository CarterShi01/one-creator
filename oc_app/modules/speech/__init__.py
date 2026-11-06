"""Independent speech input/output capability; never an Agent-session proxy."""

from .adapters import (
    OpenAISpeechProvider, TokenHubSpeechProvider, speech_provider_from_environment,
)
from .application import SpeechActor, SpeechApplication, SpeechProvider

__all__ = [
    "OpenAISpeechProvider", "SpeechActor", "SpeechApplication", "SpeechProvider",
    "TokenHubSpeechProvider", "speech_provider_from_environment",
]
