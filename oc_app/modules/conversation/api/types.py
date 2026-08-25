from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConversationActor:
    principal_id: str


__all__ = ["ConversationActor"]
