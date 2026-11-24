"""Account-owned OAuth grants for external MCP clients.

This is an identity-boundary adapter, not an Agent runtime.  Clients, one-time
codes, refresh tokens and access credentials are all tied to the live Account;
only SHA-256 digests of bearer material are durable.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from . import credentials, users
from .sql_store import current


AUTHORIZATION_TTL_SECONDS = 5 * 60
ACCESS_TTL_SECONDS = 60 * 60
REFRESH_TTL_SECONDS = 30 * 24 * 60 * 60
MAX_CLIENTS = 2_000
MAX_PENDING_CODES = 2_000
SCOPE = "oc:mcp"
CODE_CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{43}$")
CODE_VERIFIER = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse(value: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _redirect_uri(value: object) -> str:
    raw = str(value or "").strip()
    if (not raw or len(raw) > 2_048
            or any(ord(char) < 32 or ord(char) == 127 for char in raw)):
        raise ValueError("invalid_redirect_uri")
    try:
        parsed = urlsplit(raw)
        port = parsed.port
    except ValueError as error:
        raise ValueError("invalid_redirect_uri") from error
    loopback = parsed.hostname in {"127.0.0.1", "::1", "localhost"}
    if (parsed.scheme != "https" and not (parsed.scheme == "http" and loopback)):
        raise ValueError("invalid_redirect_uri")
    if not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("invalid_redirect_uri")
    if port is not None and not 1 <= port <= 65_535:
        raise ValueError("invalid_redirect_uri")
    return raw


def _client_rows() -> list[dict]:
    return current().rows("oc_account_oauth_client")


def _code_rows() -> list[dict]:
    return current().rows("oc_account_oauth_code")


def _refresh_rows() -> list[dict]:
    return current().rows("oc_account_oauth_refresh")


def register_client(*, client_name: str, redirect_uris: list[str] | tuple[str, ...],
                    grant_types: list[str] | tuple[str, ...] | None = None,
                    token_endpoint_auth_method: str = "none") -> dict:
    name = str(client_name or "").strip()
    if not name or len(name) > 100 or any(ord(char) < 32 for char in name):
        raise ValueError("invalid_client_metadata")
    redirects = tuple(dict.fromkeys(_redirect_uri(value) for value in redirect_uris))
    if not redirects or len(redirects) > 10:
        raise ValueError("invalid_redirect_uri")
    grants = tuple(grant_types or ("authorization_code", "refresh_token"))
    if set(grants) - {"authorization_code", "refresh_token"} or "authorization_code" not in grants:
        raise ValueError("invalid_client_metadata")
    if token_endpoint_auth_method != "none":
        raise ValueError("invalid_client_metadata")
    with current().transaction():
        rows = _client_rows()
        if len(rows) >= MAX_CLIENTS:
            raise RuntimeError("oauth_client_capacity_reached")
        client_id = "oc_" + secrets.token_urlsafe(24)
        created = _now()
        row = {
            "client_id": client_id,
            "client_name": name,
            "redirect_uris": list(redirects),
            "grant_types": list(grants),
            "token_endpoint_auth_method": "none",
            "created_at": _iso(created),
            "revoked": False,
        }
        rows.append(row)
        current().save("oc_account_oauth_client", rows)
    return {
        "client_id": client_id,
        "client_id_issued_at": int(created.timestamp()),
        "client_name": name,
        "redirect_uris": list(redirects),
        "grant_types": list(grants),
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }


def get_client(client_id: str) -> dict | None:
    key = str(client_id or "")
    row = next((item for item in _client_rows() if item.get("client_id") == key), None)
    return dict(row) if row is not None and not row.get("revoked") else None


def authorize(*, client_id: str, owner: str, redirect_uri: str, scopes: list[str],
              resource: str, code_challenge: str) -> dict:
    client = get_client(client_id)
    if client is None:
        raise ValueError("unauthorized_client")
    if redirect_uri not in client["redirect_uris"]:
        raise ValueError("invalid_redirect_uri")
    if scopes != [SCOPE]:
        raise ValueError("invalid_scope")
    if not resource:
        raise ValueError("invalid_target")
    if not CODE_CHALLENGE.fullmatch(str(code_challenge or "")):
        raise ValueError("invalid_request")
    account = users.get(str(owner or ""))
    if not account or account.get("status") != "active":
        raise PermissionError("active_account_required")
    now = _now()
    with current().transaction():
        rows = [row for row in _code_rows() if (_parse(row.get("expires_at")) or now) > now
                and not row.get("consumed_at")]
        if len(rows) >= MAX_PENDING_CODES:
            raise RuntimeError("oauth_authorization_capacity_reached")
        code = "oc_code_" + secrets.token_urlsafe(32)
        rows.append({
            "hash": _hash(code), "client_id": client_id, "owner": owner,
            "redirect_uri": redirect_uri, "scopes": scopes, "resource": resource,
            "code_challenge": code_challenge, "created_at": _iso(now),
            "expires_at": _iso(now + timedelta(seconds=AUTHORIZATION_TTL_SECONDS)),
            "consumed_at": None, "account_epoch": int(account.get("session_epoch", 1)),
        })
        current().save("oc_account_oauth_code", rows)
    return {"code": code, "expires_in": AUTHORIZATION_TTL_SECONDS}


def _issue_access(*, client_id: str, owner: str, resource: str, scopes: list[str]) -> dict:
    label = "oauth-" + secrets.token_hex(12)
    return credentials.issue(
        label, owner=owner, engine="mcp", kind="oauth_mcp",
        ttl_seconds=ACCESS_TTL_SECONDS, oauth_client_id=client_id,
        oauth_resource=resource, oauth_scopes=scopes,
    )


def _new_refresh(*, client_id: str, owner: str, scopes: list[str], resource: str,
                 access_label: str, account_epoch: int,
                 now: datetime) -> tuple[str, dict]:
    token = "oc_refresh_" + secrets.token_urlsafe(32)
    return token, {
        "hash": _hash(token), "client_id": client_id, "owner": owner,
        "scopes": scopes, "resource": resource, "access_label": access_label,
        "created_at": _iso(now),
        "expires_at": _iso(now + timedelta(seconds=REFRESH_TTL_SECONDS)),
        "revoked": False, "rotated_at": None, "account_epoch": account_epoch,
    }


def _unexpired(rows: list[dict], now: datetime) -> list[dict]:
    """Drop refresh rows that can never be used again (06-F36); writes keep the table bounded."""
    return [row for row in rows if (_parse(row.get("expires_at")) or now) > now]


def _token_result(access: dict, refresh_token: str) -> dict:
    return {
        "access_token": access["token"], "token_type": "Bearer",
        "expires_in": ACCESS_TTL_SECONDS, "scope": SCOPE,
        "refresh_token": refresh_token,
    }


def exchange_code(*, code: str, client_id: str, redirect_uri: str,
                  code_verifier: str, resource: str) -> dict:
    verifier = str(code_verifier or "")
    if not CODE_VERIFIER.fullmatch(verifier):
        raise ValueError("invalid_grant")
    now = _now()
    with current().transaction():
        rows = _code_rows()
        row = next((item for item in rows if item.get("hash") == _hash(str(code or ""))), None)
        expires = _parse(row.get("expires_at")) if row else None
        if (row is None or row.get("consumed_at") or expires is None or expires <= now
                or row.get("client_id") != client_id
                or row.get("redirect_uri") != redirect_uri
                or row.get("resource") != resource
                or not hmac.compare_digest(str(row.get("code_challenge") or ""),
                                           _challenge(verifier))):
            raise ValueError("invalid_grant")
        if get_client(client_id) is None:
            raise ValueError("invalid_client")
        owner, scopes = str(row["owner"]), list(row["scopes"])
        account = users.get(owner)
        if (not account or account.get("status") != "active"
                or row.get("account_epoch") != account.get("session_epoch")):
            raise ValueError("invalid_grant")
        account_epoch = int(account["session_epoch"])
        access = _issue_access(
            client_id=client_id, owner=owner, resource=resource, scopes=scopes,
        )
        refresh_token, refresh = _new_refresh(
            client_id=client_id, owner=owner, scopes=scopes, resource=resource,
            access_label=access["label"], account_epoch=account_epoch, now=now,
        )
        refresh_rows = _unexpired(_refresh_rows(), now)
        refresh_rows.append(refresh)
        current().save("oc_account_oauth_refresh", refresh_rows)
        row["consumed_at"] = _iso(now)
        current().save("oc_account_oauth_code", rows)
        return _token_result(access, refresh_token)


def exchange_refresh(*, refresh_token: str, client_id: str, scopes: list[str],
                     resource: str) -> dict:
    now = _now()
    digest = _hash(str(refresh_token or ""))
    with current().transaction():
        rows = _refresh_rows()
        row = next((item for item in rows if item.get("hash") == digest), None)
        expires = _parse(row.get("expires_at")) if row else None
        if (row is None or row.get("revoked") or expires is None or expires <= now
                or row.get("client_id") != client_id or row.get("resource") != resource):
            raise ValueError("invalid_grant")
        granted = list(row["scopes"])
        requested = scopes or granted
        if requested != granted:
            raise ValueError("invalid_scope")
        if get_client(client_id) is None:
            raise ValueError("invalid_client")
        owner = str(row["owner"])
        account = users.get(owner)
        if (not account or account.get("status") != "active"
                or row.get("account_epoch") != account.get("session_epoch")):
            raise ValueError("invalid_grant")
        account_epoch = int(account["session_epoch"])
        credentials.revoke(
            str(row["access_label"]), owner=owner, kind="oauth_mcp",
        )
        access = _issue_access(
            client_id=client_id, owner=owner, resource=resource, scopes=granted,
        )
        replacement_token, replacement = _new_refresh(
            client_id=client_id, owner=owner, scopes=granted, resource=resource,
            access_label=access["label"], account_epoch=account_epoch, now=now,
        )
        row["revoked"] = True
        row["rotated_at"] = _iso(now)
        rows = _unexpired(rows, now)
        rows.append(replacement)
        current().save("oc_account_oauth_refresh", rows)
        return _token_result(access, replacement_token)


def _owns_client(client_id: str, owner: str) -> bool:
    """The person has (or had) an authorization from this client."""
    return (any(row.get("client_id") == client_id and row.get("owner") == owner
                for row in _refresh_rows())
            or any(row.get("kind") == "oauth_mcp" and row.get("owner") == owner
                   and row.get("oauth_client_id") == client_id
                   for row in current().rows("oc_account_credential")))


def revoke_client(client_id: str, *, owner: str) -> dict:
    """Disconnect one Agent: every access and refresh token its client holds for
    ``owner`` stops working, and the client is retired once nobody else uses it.

    The Account epoch is untouched, so the person's other Agents and devices
    keep working (06-F3 / CN-N3).
    """
    key, who = str(client_id or ""), str(owner or "")
    with current().transaction():
        rows = _client_rows()
        client = next((row for row in rows if row.get("client_id") == key), None)
        if client is None or not _owns_client(key, who):
            return {"ok": False, "error": "not_found"}
        refreshes = _refresh_rows()
        others = False
        for row in refreshes:
            if row.get("client_id") != key or row.get("revoked"):
                continue
            if row.get("owner") == who:
                row["revoked"] = True
            else:
                others = True
        current().save("oc_account_oauth_refresh", refreshes)
        revoked = credentials.revoke_oauth_client(key, owner=who)
        if not others and not client.get("revoked"):
            client["revoked"] = True
            current().save("oc_account_oauth_client", rows)
    return {"ok": True, "client_id": key, "revoked_access": revoked}


def rename_client(client_id: str, *, owner: str, name: str) -> dict:
    """The name the person gave this Agent; kept in the client row (no new column)."""
    key, who = str(client_id or ""), str(owner or "")
    label = " ".join(str(name or "").split())
    if len(label) > 80 or any(ord(char) < 32 for char in label):
        raise ValueError("invalid_agent_name")
    with current().transaction():
        rows = _client_rows()
        client = next((row for row in rows if row.get("client_id") == key), None)
        if client is None or client.get("revoked") or not _owns_client(key, who):
            return {"ok": False, "error": "not_found"}
        if label:
            client["display_name"] = label
        else:
            client.pop("display_name", None)  # empty: back to the name the Agent registered
        current().save("oc_account_oauth_client", rows)
    return {"ok": True, "client_id": key, "label": label or str(client.get("client_name") or "")}


def set_client_agent(client_id: str, *, agent: str) -> dict:
    """The Agent kind the person picked for this client on the consent page."""
    key = str(client_id or "")
    kind = str(agent or "").strip().lower()
    if len(kind) > 64 or any(not (char.isalnum() or char == "-") for char in kind):
        raise ValueError("invalid_agent_kind")
    with current().transaction():
        rows = _client_rows()
        client = next((row for row in rows if row.get("client_id") == key), None)
        if client is None or client.get("revoked"):
            return {"ok": False, "error": "not_found"}
        if kind:
            client["agent_kind"] = kind
        else:
            client.pop("agent_kind", None)
        current().save("oc_account_oauth_client", rows)
    return {"ok": True, "client_id": key, "agent_kind": kind}


def revoke_token(token: str) -> None:
    """Revoke access/refresh material without revealing whether it existed."""
    raw = str(token or "")
    digest = _hash(raw)
    with current().transaction():
        refreshes = _refresh_rows()
        refresh = next((row for row in refreshes if row.get("hash") == digest), None)
        access_label = None
        owner = None
        if refresh is not None:
            refresh["revoked"] = True
            access_label, owner = refresh.get("access_label"), refresh.get("owner")
        else:
            credential = next((row for row in current().rows("oc_account_credential")
                               if row.get("hash") == digest and row.get("kind") == "oauth_mcp"), None)
            if credential is not None:
                access_label, owner = credential.get("label"), credential.get("owner")
                for row in refreshes:
                    if row.get("access_label") == access_label:
                        row["revoked"] = True
        if access_label and owner:
            credentials.revoke(str(access_label), owner=str(owner), kind="oauth_mcp")
        if refresh is not None or access_label:
            current().save("oc_account_oauth_refresh", refreshes)


__all__ = [
    "ACCESS_TTL_SECONDS", "AUTHORIZATION_TTL_SECONDS", "REFRESH_TTL_SECONDS",
    "SCOPE", "authorize", "exchange_code", "exchange_refresh", "get_client",
    "register_client", "rename_client", "revoke_client", "revoke_token",
]
