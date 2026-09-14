"""Speech input/output capability surrounding, but not replacing, Hermes."""

from .adapters import OpenAISpeechProvider
from .application import SpeechActor, SpeechApplication, SpeechProvider

__all__ = ["OpenAISpeechProvider", "SpeechActor", "SpeechApplication", "SpeechProvider"]
