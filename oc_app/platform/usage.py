"""This OC's usage ledger: which projects, Tasks and members were used, and when.

The ledger is Contexture's (ADR 026, `contexture.usage`); OC only decides three
things about it:

* where it lives: the storage layout's ``oc.usage-ledger`` (``<root>/state/usage.sqlite``,
  a cache: losing it only resets the ordering); ``OC_USAGE_LEDGER=off`` keeps none;
* who counts as whom (`oc_actor`): an Agent connected over MCP and a hosting
  computer are agents; a person in the web or desktop client is human, even
  though the desktop session carries a client id of its own;
* which subjects a client may report as "opened" (`VIEWABLE_PREFIXES`).

Both doors feed it: Tool calls through the managed runtime (each Tool declares
its subjects) and the human HTTP routes (each route declares its subjects; an
object opened in a client is reported to ``POST /v1/usage/views``). Nothing in
it ever leaves this instance.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from contexture.usage import InMemoryUsageLedger, LedgerTelemetry

#: Credential kinds that act as an Agent (see account/adapters/credentials.py).
AGENT_CREDENTIALS = frozenset({"oauth_mcp", "hand"})
#: The objects a client may report as opened: the four resource pages' objects.
VIEWABLE_PREFIXES = ("project://", "work://task/", "team://role/", "agent://")

_lock = threading.Lock()
_telemetry: LedgerTelemetry | None = None
#: Set once by the host bootstrap from the storage catalog; None keeps the ledger in memory.
_path: Path | None = None


def oc_actor(principal: Any) -> str:
    """`agent` for an MCP client or hosting computer, `human` for a person, else `system`."""

    if principal is None:
        return "system"
    claims = getattr(principal, "claims", None) or {}
    kind = str(claims.get("credential_kind") or "")
    if kind in AGENT_CREDENTIALS:
        return "agent"
    if kind == "app_session" or (getattr(principal, "subject", None) and not getattr(principal, "client_id", None)):
        return "human"
    return "system"


def configure_usage_ledger(path: str | Path | None) -> None:
    """The host bootstrap names where the ledger lives (the layout's `oc.usage-ledger`)."""

    global _path
    with _lock:
        _path = Path(path) if path is not None else None


def usage_telemetry() -> LedgerTelemetry | None:
    """The process-wide ledger, created on first use; None when switched off."""

    global _telemetry
    if os.environ.get("OC_USAGE_LEDGER", "").strip().lower() in {"off", "0", "false"}:
        return None
    with _lock:
        if _telemetry is None:
            path = _path
            if path is None:
                ledger: Any = InMemoryUsageLedger()
            else:
                from contexture.server import SqliteUsageLedger
                ledger = SqliteUsageLedger(path)
            _telemetry = LedgerTelemetry(ledger, actor_of=oc_actor)  # type: ignore[arg-type]
        return _telemetry


def reset_usage_telemetry(telemetry: LedgerTelemetry | None = None) -> None:
    """Tests: replace (or forget) the process-wide ledger."""

    global _telemetry
    with _lock:
        previous, _telemetry = _telemetry, telemetry
    close = getattr(getattr(previous, "ledger", None), "close", None) if previous is not telemetry else None
    if callable(close):
        try:
            close()
        except Exception:
            pass


def record_use(*, subjects, action: str, node: str, principal: Any, door: str = "rest") -> None:
    """Record one use from a human HTTP route; never raises."""

    telemetry = usage_telemetry()
    if telemetry is None:
        return
    try:
        telemetry.record_use(subjects=subjects, action=action, node=node, principal=principal, door=door)  # type: ignore[arg-type]
    except Exception:
        return


__all__ = ["AGENT_CREDENTIALS", "VIEWABLE_PREFIXES", "configure_usage_ledger", "oc_actor", "record_use", "reset_usage_telemetry", "usage_telemetry"]
