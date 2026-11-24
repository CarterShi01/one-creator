"""Which Agents a person has connected, read from Account's credentials.

Moved out of the composition root: the roster Work's lease views show
(``authorized_agents``), the router candidates Automation offers
(``router_candidates``), the Agent-kind aliases of the adapter catalog
(``kind_aliases``), and the calling credential's facts
(``calling_credential``) that key an Agent's sessions and self-description.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone

from contexture import current_principal

from .ports import AccountCredentials, OAuthClients

_AGENT_KINDS = frozenset({"hand", "oauth_mcp"})


def calling_credential() -> dict:
    """The calling credential's facts, reading the claims Contexture freezes.

    ``Principal.claims`` is always a read-only mapping, so this reads it as
    one; an Agent's sessions and self-description are keyed by it.
    """

    principal = current_principal()
    if principal is None:
        return {}
    claims = principal.claims if isinstance(principal.claims, Mapping) else {}
    return {
        "client_id": str(principal.client_id or ""),
        "label": str(claims.get("hand") or principal.client_id or ""),
        "kind": str(claims.get("credential_kind") or ""),
    }


def kind_aliases(agent: str) -> frozenset[str]:
    """Every id the adapter catalog gives the same Agent kind."""

    from hands.adapters.catalog import adapters

    for row in adapters():
        identifiers = frozenset({row.id, row.name, *row.aliases})
        if agent in identifiers:
            return identifiers
    return frozenset()


def _instant(value: object) -> datetime:
    parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@dataclass(slots=True)
class AgentRoster:
    credentials: AccountCredentials
    clients: OAuthClients
    #: The calling person's principal id.
    owner: Callable[[], object]
    clock: Callable[[], str]
    #: How long an OAuth authorization can still be renewed after it was issued.
    renewal_horizon_seconds: int

    def authorized_agents(self) -> list[dict]:
        """The caller's Agents that hold a live MCP authorization, one per OAuth client.

        An authorization is live while its access credential is not revoked and
        could still be renewed.  The name is the one the Agent's client gave
        when it registered itself for OAuth; no credential leaves this method.
        """

        owner = str(self.owner())
        horizon = self.renewal_horizon_seconds
        now = _instant(self.clock())
        latest: dict[str, dict] = {}
        for row in self.credentials.list_credentials(owner):
            client = str(row.get("oauth_client_id") or "")
            issued = str(row.get("issued_at") or "")
            if row.get("kind") != "oauth_mcp" or row.get("revoked") or not client or not issued:
                continue
            try:
                if (now - _instant(issued)).total_seconds() > horizon:
                    continue
            except (TypeError, ValueError):
                continue
            entry = latest.setdefault(client, {"client_id": client, "connected_at": issued,
                                               "last_seen_at": None})
            entry["connected_at"] = min(entry["connected_at"], issued)
            seen = row.get("last_seen")
            if isinstance(seen, str) and seen and (entry["last_seen_at"] is None or seen > entry["last_seen_at"]):
                entry["last_seen_at"] = seen
        for client, entry in latest.items():
            registered = self.clients.get_client(client) or {}
            # The name the person gave it wins over the one its client registered.
            renamed = str(registered.get("display_name") or "")
            entry["label"] = renamed or str(registered.get("client_name") or "")
            # The registered client name tells the roster the Agent's kind (05-F9).
            entry["client_name"] = str(registered.get("client_name") or "")
            # The kind the person picked on the consent page wins over any guess.
            if registered.get("agent_kind"):
                entry["agent_kind"] = str(registered["agent_kind"])
            if renamed:
                entry["display_name"] = renamed
        return list(latest.values())

    def router_candidates(self) -> list[dict]:
        """The caller's live Agent credentials, as router candidates."""

        rows = []
        for row in self.credentials.list_credentials(self.owner()):
            kind = str(row.get("kind") or "")
            if row.get("revoked") or kind not in _AGENT_KINDS:
                continue
            client = (str(row.get("oauth_client_id") or "") if kind == "oauth_mcp"
                      else f"oc-{kind}-{row.get('label')}")
            registered = (self.clients.get_client(client) or {}) if kind == "oauth_mcp" else {}
            label = str(registered.get("display_name") or registered.get("client_name")
                        or row.get("label") or "")
            rows.append({"client_id": client, "label": label,
                         "agent": str(registered.get("agent_kind") or row.get("engine") or ""),
                         "last_seen_at": row.get("last_seen")})
        return rows

    @staticmethod
    def kind_aliases(agent: str) -> frozenset[str]:
        return kind_aliases(agent)


__all__ = ["AgentRoster", "calling_credential", "kind_aliases"]
