"""Speech authorization without coupling to any external Agent internals."""

from dataclasses import dataclass

from oc_app.kernel.permissions import require_permission


@dataclass(frozen=True, slots=True)
class SpeechActor:
    ref: str
    permissions: frozenset[str] = frozenset()


def require_speech(actor: SpeechActor) -> str:
    require_permission(actor.permissions, "assistant.use")
    return actor.ref


__all__ = ["SpeechActor", "require_speech"]
