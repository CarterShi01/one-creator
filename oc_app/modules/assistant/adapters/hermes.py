"""OC App Provider adapter over the owner-local Hermes client."""

from __future__ import annotations

from hermes.api.assistant_client import ResidentAssistantClient


class HermesResidentAssistantProvider:
    def __init__(self, client: ResidentAssistantClient | None = None) -> None:
        self._client = client

    @property
    def client(self) -> ResidentAssistantClient:
        if self._client is None:
            self._client = ResidentAssistantClient()
        return self._client

    def capabilities(self) -> dict:
        return self.client.capabilities()

    def list_sessions(self) -> dict:
        return self.client.sessions()

    def get_session(self, session_id: str) -> dict:
        return self.client.session(session_id)

    def start_turn(self, message: str, *, session_id: str | None, metadata: dict) -> dict:
        return self.client.start_turn(message, session_id=session_id, metadata=metadata)

    def get_run(self, run_id: str) -> dict:
        return self.client.run(run_id)

    def events(self, run_id: str, *, cursor: str | None):
        return self.client.events(run_id, cursor=cursor)

    def stop(self, run_id: str) -> dict:
        return self.client.stop(run_id)

    def approve(self, run_id: str, approval_id: str, choice: str) -> dict:
        return self.client.approve(run_id, approval_id, choice)

    def clarify(self, run_id: str, clarification_id: str, response: str) -> dict:
        return self.client.clarify(run_id, clarification_id, response)

    def message(self, run_id: str, message: str, mode: str) -> dict:
        return self.client.message(run_id, message, mode)


__all__ = ["HermesResidentAssistantProvider"]
