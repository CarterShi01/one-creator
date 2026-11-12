"""Four verbs every engine offers: open, send, stop and look.

The driver knows nothing else about the engine, so the engine behind them
can change (Omnigent today) without touching the lease logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

#: What the driver needs to know about a session.
RUNNING, IDLE, WAITING_INPUT, FAILED, GONE = "running", "idle", "waiting_input", "failed", "gone"
STATES = (RUNNING, IDLE, WAITING_INPUT, FAILED, GONE)


class EngineError(RuntimeError):
    """The local engine could not do what was asked."""


@dataclass(frozen=True)
class SessionSpec:
    agent: str                       # claude | codex
    workspace: str                   # absolute folder on this machine
    title: str
    first_message: str
    mcp_url: str                     # OC's /mcp
    mcp_token: str                   # the Agent kind's hand credential
    labels: dict[str, str] = field(default_factory=dict)
    # Kept for source compatibility with older callers. Engines deliberately
    # ignore it: the driver owns local worktree creation and passes the exact
    # workspace path, because bundle-session APIs do not accept Git metadata.
    branch: str = ""


@dataclass(frozen=True)
class SessionState:
    status: str                      # one of STATES
    activity: str = ""               # changes whenever the session does something
    detail: str = ""


class Engine(Protocol):
    def ensure_ready(self) -> None: ...
    def open(self, spec: SessionSpec) -> str: ...
    def send(self, ref: str, text: str) -> None: ...
    def stop(self, ref: str) -> None: ...
    def state(self, ref: str) -> SessionState: ...
    def find(self, labels: dict[str, str]) -> str | None: ...
    def describe(self) -> dict: ...


__all__ = ["Engine", "EngineError", "FAILED", "GONE", "IDLE", "RUNNING", "STATES",
           "SessionSpec", "SessionState", "WAITING_INPUT"]
