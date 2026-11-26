"""Account-owned Hand and short-lived bootstrap credentials.

Only SHA-256 digests are durable.  Plaintext is returned once at issuance and
the verifier always re-checks the owning Account's live status.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from contexture import Principal
from .sql_store import current
from . import users


LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")
MACHINE_REF = re.compile(r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
ENGINES = frozenset({"cc", "codex", "mcp", "client"})
KINDS = frozenset({"hand", "architecture", "bootstrap", "client", "oauth_mcp", "app_session"})
MAX_BOOTSTRAP_TTL = 60 * 60
MAX_OAUTH_TTL = 24 * 60 * 60
#: A human OC desktop application session: one per device, individually
#: revocable, bound to the Account session epoch like a browser session.
DEFAULT_APP_SESSION_TTL = 90 * 24 * 60 * 60
MAX_APP_SESSION_TTL = 180 * 24 * 60 * 60
#: ``last_seen`` is a coarse "recently used" fact, written at most this often.
LAST_SEEN_INTERVAL = timedelta(minutes=5)


def credentials_configured(*, store=None) -> bool:
    """Configuration presence only. Missing/unactivated databases never mean anonymous."""
    return store is not None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _load() -> list[dict]:
    return current().rows('oc_account_credential')


def _save(rows: list[dict]) -> None:
    current().save('oc_account_credential', rows)


def _row(digest: str) -> dict | None:
    """One credential row by its digest (the primary key), not a table scan."""
    store = current()
    with store._read() as connection:
        store.require_active(connection)
        found = connection.execute(
            'SELECT * FROM oc_account_credential WHERE hash=?', (digest,),
        ).fetchone()
    if found is None:
        return None
    from .sql_store import decode
    return decode('oc_account_credential', dict(found))


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _expired(row: dict, now: datetime) -> bool:
    expires = row.get("expires_at")
    if not expires:
        return False
    try:
        return datetime.fromisoformat(str(expires).replace("Z", "+00:00")) <= now
    except ValueError:
        return True


def _live(row: dict) -> bool:
    """Neither revoked nor expired; the owner's status is checked by the caller."""
    return not row.get("revoked") and not _expired(row, _now())


def _oauth_display_label(row: dict) -> str:
    """Return the person's product-facing name for an OAuth Agent.

    OAuth credential labels are deliberately random revocation handles.  They
    must never become an Agent, Session, lease, or diagnostic label.  Resolve
    the live registered-client name at verification time so a person's rename
    also takes effect without rotating credentials.
    """

    client_id = str(row.get("oauth_client_id") or "")
    client = next((candidate for candidate in current().rows("oc_account_oauth_client")
                   if candidate.get("client_id") == client_id), {})
    label = " ".join(str(client.get("display_name")
                         or client.get("client_name") or "").split())
    return label[:80] or "MCP Agent"


def issue(label: str, *, owner: str, engine: str = "cc", kind: str = "hand",
          ttl_seconds: int | None = None, projects: list[str] | tuple[str, ...] | None = None,
          machine_ref: str | None = None, oauth_client_id: str | None = None,
          oauth_resource: str | None = None,
          oauth_scopes: list[str] | tuple[str, ...] | None = None) -> dict:
    name, who, adapter, credential_kind = str(label).strip(), str(owner).strip(), str(engine).lower(), str(kind).lower()
    if not LABEL.fullmatch(name): raise ValueError("invalid_label")
    if adapter not in ENGINES: raise ValueError("invalid_engine")
    if credential_kind not in KINDS: raise ValueError("invalid_credential_kind")
    # A client credential issued by device authorization names the Machine it
    # enrolled; it is that Machine's ownership evidence while it stays live.
    machine = str(machine_ref or "").strip()
    if machine and (credential_kind != "client" or not MACHINE_REF.fullmatch(machine)):
        raise ValueError("invalid_machine_ref")
    account = users.get(who)
    if not account or account.get("status") != "active": raise PermissionError("active Account owner required")
    ttl = None
    if credential_kind == "bootstrap":
        ttl = int(ttl_seconds or 900)
        if ttl < 60 or ttl > MAX_BOOTSTRAP_TTL: raise ValueError("invalid_bootstrap_ttl")
    elif credential_kind == "oauth_mcp":
        ttl = int(ttl_seconds or 3600)
        if ttl < 60 or ttl > MAX_OAUTH_TTL: raise ValueError("invalid_oauth_ttl")
        if not str(oauth_client_id or "").strip(): raise ValueError("oauth_client_id_required")
        if not str(oauth_resource or "").strip(): raise ValueError("oauth_resource_required")
        if tuple(oauth_scopes or ()) != ("oc:mcp",): raise ValueError("invalid_oauth_scopes")
    elif credential_kind == "app_session":
        ttl = int(ttl_seconds or DEFAULT_APP_SESSION_TTL)
        if ttl < 60 or ttl > MAX_APP_SESSION_TTL: raise ValueError("invalid_app_session_ttl")
        if adapter != "client": raise ValueError("app_session_requires_client_engine")
    if credential_kind != "oauth_mcp" and any(
            value is not None for value in (oauth_client_id, oauth_resource, oauth_scopes)):
        raise ValueError("oauth_metadata_requires_oauth_credential")
    if projects:
        raise ValueError("credential project claims are retired; Authorization resolves scope live")
    with current().transaction():
        now = _now()
        # A row that has expired can never verify again: drop it here, on the
        # write path, so hourly OAuth access tokens do not pile up (06-F36).
        rows = [row for row in _load() if not _expired(row, now)]
        for row in rows:
            if row.get("label") == name and row.get("owner") == who and row.get("kind") == credential_kind and not row.get("revoked"):
                row["revoked"] = True
        token = "oc_" + credential_kind + "_" + secrets.token_urlsafe(32)
        row = {"label": name, "hash": _hash(token), "owner": who, "engine": adapter,
               "kind": credential_kind, "issued_at": _iso(now),
               "expires_at": _iso(now + timedelta(seconds=ttl)) if ttl else None,
               "revoked": False}
        if machine:
            row["machine_ref"] = machine
        if credential_kind == "app_session":
            row["app_session_account_epoch"] = int(account.get("session_epoch", 1))
        if credential_kind == "oauth_mcp":
            row.update({
                "oauth_client_id": str(oauth_client_id),
                "oauth_resource": str(oauth_resource),
                "oauth_scopes": list(oauth_scopes or ()),
                "oauth_account_epoch": int(account.get("session_epoch", 1)),
            })
        rows.append(row)
        _save(rows)
    return {"ok": True, "label": name, "engine": adapter, "kind": credential_kind,
            "expires_in": ttl, "token": token}


def list_for_owner(owner: str) -> list[dict]:
    return [{key: row.get(key) for key in ("label", "engine", "kind", "issued_at", "expires_at", "last_seen", "revoked", "machine_ref", "oauth_client_id")}
            for row in _load() if row.get("owner") == owner]


def revoke(label: str, *, owner: str, kind: str | None = None) -> bool:
    with current().transaction():
        rows, found = _load(), False
        for row in rows:
            if (row.get("label") == label and row.get("owner") == owner
                    and (kind is None or row.get("kind") == kind) and not row.get("revoked")):
                row["revoked"] = True; found = True
        if found: _save(rows)
    return found


def revoke_oauth_client(client_id: str, *, owner: str) -> int:
    """Revoke every live access credential one OAuth client holds for ``owner``."""
    with current().transaction():
        rows, count = _load(), 0
        for row in rows:
            if (row.get("kind") == "oauth_mcp" and row.get("owner") == owner
                    and row.get("oauth_client_id") == client_id and not row.get("revoked")):
                row["revoked"] = True
                count += 1
        if count:
            _save(rows)
    return count


def verify(token: str, *, project_api=None,
           expected_resource: str | None = None) -> Principal | None:
    principal, _ = _verify(token, expected_resource=expected_resource)
    return principal


def _verify(token: str, *, expected_resource: str | None = None) -> tuple[Principal | None, dict | None]:
    row = _row(_hash(str(token or "")))
    if row is None or not _live(row):
        return None, None
    kind, owner = str(row.get("kind") or "hand"), str(row.get("owner") or "")
    account = users.get(owner)
    if not account or account.get("status") != "active":
        return None, None
    scopes = set()
    if kind in {"hand", "bootstrap", "client"}: scopes.add("distribution:read")
    if kind == "hand": scopes.add("oc:mcp")
    if kind == "oauth_mcp":
        if not expected_resource or row.get("oauth_resource") != expected_resource:
            return None, None
        if row.get("oauth_scopes") != ["oc:mcp"] or not row.get("oauth_client_id"):
            return None, None
        if row.get("oauth_account_epoch") != account.get("session_epoch"):
            return None, None
        scopes.add("oc:mcp")
    if kind == "app_session" and row.get("app_session_account_epoch") != account.get("session_epoch"):
        return None, None
    if kind == "architecture": scopes.add("oc:architecture")
    if kind == "client": scopes.add("client:manage")
    # A machine Client has exactly the infrastructure capability needed by its
    # dedicated Host-link route.  It still has no oc:mcp scope and cannot enter
    # human business routes; bootstrap credentials remain capability-free.
    client_id = (str(row.get("oauth_client_id")) if kind == "oauth_mcp"
                 else f"oc-{kind}-{row.get('label')}")
    display_label = (_oauth_display_label(row) if kind == "oauth_mcp"
                     else str(row.get("label") or ""))
    return Principal(subject=owner, client_id=client_id,
                     scopes=frozenset(scopes), claims={"credential_kind": kind,
                     "hand": display_label, "engine": row.get("engine"), "roles": (kind,),
                     "account_epoch": int(account.get("session_epoch", 1))}), row


def _seen_recently(row: dict, now: datetime) -> bool:
    seen = row.get("last_seen")
    if not seen:
        return False
    try:
        return datetime.fromisoformat(str(seen).replace("Z", "+00:00")) > now - LAST_SEEN_INTERVAL
    except ValueError:
        return False


class AccountCredentialTokenVerifier:
    def __init__(self, *, store, project_api=None, expected_resource: str | None = None):
        self.store = store
        self.project_api = store.projects(project_api)
        self.expected_resource = expected_resource

    async def verify(self, token: str) -> Principal | None:
        # Storage failure propagates: a later migration verifier must not bypass it.
        with self.store.authentication_read():
            principal, row = _verify(token, expected_resource=self.expected_resource)
        if principal is not None and row is not None:
            self._touch(row)
        return principal

    def _touch(self, row: dict) -> None:
        """Record "recently used" at most every few minutes (06-F33); never fail a request."""
        now = _now()
        if _seen_recently(row, now):
            return
        try:
            with self.store._write() as connection:
                connection.execute(
                    "UPDATE oc_account_credential SET last_seen=? WHERE hash=?",
                    (_iso(now), row["hash"]),
                )
        except Exception:  # read-only mount, busy database: the fact is best-effort
            return

    def owns(self, token: str) -> bool:
        """A revoked provisioned token is a tombstone, not a legacy fallback."""
        with self.store.authentication_read():
            return _row(_hash(token)) is not None


__all__ = ["AccountCredentialTokenVerifier", "credentials_configured", "issue", "list_for_owner",
           "revoke", "revoke_oauth_client", "verify"]
