"""Transport-neutral public contracts of the Automation module."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from .producer import MessageSink


@dataclass(frozen=True, slots=True)
class AutomationActor:
    """Who is calling, and through which connection."""

    principal_id: str
    #: The credential's client id; empty for a person's own session.
    client_id: str = ""
    label: str = ""
    #: ``person`` for a signed-in person, ``agent`` for any connected Agent.
    kind: str = "person"

    @property
    def ref(self) -> str:
        return (self.principal_id if self.principal_id.startswith("principal://")
                else f"principal://{self.principal_id}")


class AutomationConflict(RuntimeError):
    """A revision moved under the caller."""


class AutomationAPI(Protocol):
    # A person, over HTTP.
    def overview(self) -> dict: ...
    def attention(self) -> dict: ...
    def list_messages(self, filter: str = "you", type: str = "", limit: int = 200) -> dict: ...
    def get_message(self, message_ref: str) -> dict: ...
    def mark_seen(self, subject_ref: str) -> dict: ...
    def set_seat(self, client_id: str, label: str = "", agent: str = "") -> dict: ...
    def set_seat_state(self, state: str) -> dict: ...
    def remove_seat(self) -> dict: ...
    def get_definition(self, version: int | None = None) -> dict: ...
    def list_definitions(self, limit: int = 50) -> dict: ...
    def save_definition(self, base_version: int, direction: str = "", talk: str = "",
                        notes: str = "", autonomy: str = "relay",
                        types: list[dict] | None = None) -> dict: ...
    def restore_definition(self, version: int) -> dict: ...
    def confirm_work(self, decision_id: str, approve: bool = True) -> dict: ...
    def task_origin(self, task_ref: str) -> dict: ...
    # The router, over MCP.
    def check_in(self) -> dict: ...
    def inbox(self, limit: int = 20) -> dict: ...
    def decide(self, decisions: list[dict]) -> dict: ...
    def open_work(self, title: str, brief: str = "", acceptance: list[str] | None = None,
                  project: str = "", agent: str = "", machine: str = "",
                  message_ref: str = "", strength: str = "explicit", quote: str = "",
                  note: str = "") -> dict: ...
    def status(self) -> dict: ...
    def relay_answer(self, task: str, answer: str, quote: str,
                     question_id: str = "") -> dict: ...
    def control(self, task: str, action: str, note: str = "", quote: str = "") -> dict: ...
    def recall(self, ref: str, byte_budget: int = 4000) -> dict: ...
    def definition_for_router(self) -> dict: ...


class AutomationModule(Protocol):
    """What the composition root holds of Automation (built by ``assembly``)."""

    #: The Inbox component's API (``InboxAPI``), for its HTTP and MCP adapters.
    inbox: object

    def message_sink(self, producer_id: str,
                     recipient: Literal["caller"] | None = None) -> MessageSink:
        """A sink bound to one producer.

        ``recipient=None`` addresses the deployment-configured recipient
        (``OC_MESSAGE_RECIPIENT_REF``); ``"caller"`` addresses whoever is making
        the current request.
        """
        ...


__all__ = ["AutomationAPI", "AutomationActor", "AutomationConflict", "AutomationModule"]
