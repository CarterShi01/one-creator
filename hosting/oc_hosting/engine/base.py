"""The verbs every engine offers: open, send, answer, stop and look.

The driver knows nothing else about the engine, so the engine behind them can
change without touching the lease logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

#: What the driver needs to know about a session.
RUNNING, IDLE, WAITING_INPUT, FAILED, GONE = "running", "idle", "waiting_input", "failed", "gone"
STATES = (RUNNING, IDLE, WAITING_INPUT, FAILED, GONE)

#: Why a session failed: a closed set the driver and the page can word.
NEEDS_AUTH, AGENT_EXITED, PROTOCOL_ERROR, LAUNCH_FAILED = (
    "needs-auth", "agent-exited", "protocol-error", "launch-failed")
FAILURE_DETAILS = (NEEDS_AUTH, AGENT_EXITED, PROTOCOL_ERROR, LAUNCH_FAILED)


class EngineError(RuntimeError):
    """The local engine could not do what was asked."""


@dataclass(frozen=True)
class SessionSpec:
    agent: str                       # a hosting id from the Agent directory
    workspace: str                   # absolute folder on this machine
    title: str
    first_message: str
    mcp_url: str                     # OC's /mcp
    mcp_token: str                   # this machine's hosting credential
    labels: dict[str, str] = field(default_factory=dict)
    #: False only when this computer lets every action go ahead ("never").
    #: Otherwise the session is kept in the Agent's asking mode, so each
    #: request reaches hosting's own confirmation policy.
    ask_permissions: bool = True


@dataclass(frozen=True)
class SessionState:
    status: str                      # one of STATES
    activity: str = ""               # changes whenever the session does something
    detail: str = ""                 # for FAILED: one of FAILURE_DETAILS
    #: A pending permission request while WAITING_INPUT:
    #: ``{id, title, kind, locations, options: [{id, label, kind}]}``.
    request: dict | None = None


class Engine(Protocol):
    def ensure_ready(self) -> None: ...
    def open(self, spec: SessionSpec) -> str: ...
    def send(self, ref: str, text: str) -> None: ...
    def answer(self, ref: str, request_id: str, choice: str) -> None: ...
    def stop(self, ref: str) -> None: ...
    def state(self, ref: str) -> SessionState: ...
    def find(self, labels: dict[str, str]) -> str | None: ...
    def agents(self) -> dict[str, str]: ...
    def describe(self) -> dict: ...


__all__ = ["AGENT_EXITED", "Engine", "EngineError", "FAILED", "FAILURE_DETAILS", "GONE", "IDLE",
           "LAUNCH_FAILED", "NEEDS_AUTH", "PROTOCOL_ERROR", "RUNNING", "STATES", "SessionSpec",
           "SessionState", "WAITING_INPUT"]
