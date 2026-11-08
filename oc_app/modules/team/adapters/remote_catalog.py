"""Team catalog read from the OC App's served generation (managed mode).

Out-of-process consumers (the automation worker) must not rebuild a second
Team authority from source when the managed graph is authoritative
(decision 1). This adapter reads ``GET /v1/team/roster`` with a dedicated
credential and fails closed on any transport or contract error. Hand types
remain code-declared runtime types.
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable
from typing import Any

from oc_app.modules.team.api.types import (
    HandDescriptor,
    McpBindingDescriptor,
    ProfileDescriptor,
    ProfileGraphVersion,
)

Fetch = Callable[[str, dict[str, str]], Any]


def _http_fetch(url: str, headers: dict[str, str], timeout: float = 10.0) -> Any:
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (configured URL)
        if response.status != 200:
            raise RuntimeError(f"team_source_unavailable: HTTP {response.status}")
        return json.loads(response.read(16 * 1024 * 1024))


def profile_from_row(row: dict) -> ProfileDescriptor:
    if not isinstance(row, dict) or "graph_version" not in row:
        raise RuntimeError("team_source_invalid: managed roster rows carry graph_version")
    execution = row.get("execution") or {}
    return ProfileDescriptor(
        name=str(row["name"]), hand=str(row["hand"]), project=str(row.get("project") or ""),
        division=str(row.get("division") or ""), model=str(row.get("model") or ""),
        description=str(row.get("description") or ""),
        fallback_hands=tuple(execution.get("fallback_hands") or ()),
        skills=tuple(row.get("skills") or ()), connectors=tuple(row.get("mcp") or ()),
        mcp_bindings=tuple(McpBindingDescriptor(**binding) for binding in row.get("mcp_bindings") or ()),
        plugins=tuple(row.get("plugins") or ()), is_orchestrator=bool(row.get("is_orchestrator")),
        compatible_harnesses=tuple(row.get("compatible_harnesses") or ()),
        graph_version=ProfileGraphVersion.from_dict(row["graph_version"]),
    )


class RemoteProfileCatalog:
    """``ProfileCatalog`` over the served managed Team (read-only)."""

    def __init__(self, base_url: str, token: str, *, hands: Callable[[], tuple[HandDescriptor, ...]],
                 fetch: Fetch | None = None):
        base = str(base_url or "").rstrip("/")
        if not base.startswith(("http://", "https://")) or not token:
            raise ValueError("managed Team source needs an http(s) OC App URL and a credential")
        self._url, self._token, self._hands = base + "/v1/team/roster", token, hands
        self._fetch = fetch or _http_fetch

    def profiles(self) -> tuple[ProfileDescriptor, ...]:
        try:
            value = self._fetch(self._url, {"authorization": "Bearer " + self._token,
                                            "accept": "application/json"})
        except RuntimeError:
            raise
        except Exception as error:
            raise RuntimeError("team_source_unavailable: " + type(error).__name__) from None
        rows = value.get("roles") if isinstance(value, dict) else None
        if not isinstance(rows, list):
            raise RuntimeError("team_source_invalid: roster requires roles")
        return tuple(profile_from_row(row) for row in rows)

    def hands(self) -> tuple[HandDescriptor, ...]:
        return tuple(self._hands())

    def profile_body(self, name: str) -> bytes | None:
        return None  # materials are served by the managed graph, not this adapter

    def skill_body(self, name: str) -> bytes | None:
        return None


__all__ = ["RemoteProfileCatalog", "profile_from_row"]
