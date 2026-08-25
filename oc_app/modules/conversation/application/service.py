from collections.abc import Callable
from dataclasses import dataclass

from ..api import ConversationActor
from .ports import ConversationRepositoryPort


@dataclass(slots=True)
class ConversationApplication:
    repository: ConversationRepositoryPort
    actor: Callable[[], ConversationActor]

    def _principal(self) -> str: return self.actor().principal_id
    def create(self, runtime: str = "panel", anchor: dict | None = None) -> dict:
        return {"conversation": self.repository.create(self._principal(), runtime, anchor)}
    def list(self) -> dict: return self.repository.list(self._principal())
    def get(self, conversation_id: str) -> dict:
        return {"conversation": self.repository.get(self._principal(), conversation_id)}
    def append_turn(self, conversation_id: str, question: str, run_id: str,
                    flow_id: str | None = None) -> dict:
        return {"conversation": self.repository.append_turn(
            self._principal(), conversation_id, question, run_id, flow_id)}
    def delete(self, conversation_id: str) -> dict:
        self.repository.delete(self._principal(), conversation_id)
        return {"ok": True}


__all__ = ["ConversationApplication"]
