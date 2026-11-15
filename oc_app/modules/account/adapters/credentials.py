"""Account-owned Hand and short-lived bootstrap credentials.

Only SHA-256 digests are durable.  Plaintext is returned once at issuance and
the verifier always re-checks the owning Account's live status.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from contexture import Principal
from .sql_store import current
from . import users


def configure_project_api(api: object) -> None:
    raise RuntimeError('inject project_api into AccountStore; global configuration is retired')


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



def path() -> Path:
    return current().factory.path


def file_lock(_target):
    return current().transaction()


def credentials_configured(*, store=None) -> bool:
    """Configuration presence only. Missing/unactivated databases never mean anonymous."""
    return store is not None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _load(selected: Path | None = None) -> list[dict]:
    if selected is not None and selected != path():
        raise ValueError('legacy JSON target is retired')
    return current().rows('oc_account_credential')


def _save(rows: list[dict], selected: Path | None = None) -> None:
    current().save('oc_account_credential', rows)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _active(row: dict, now: datetime | None = None) -> bool:
    if row.get("revoked"):
        return False
    expires = row.get("expires_at")
    if expires:
        try:
            if datetime.fromisoformat(str(expires).replace("Z", "+00:00")) <= (now or _now()):
                return False
        except ValueError:
            return False
    owner = users.get(str(row.get("owner") or ""))
    if not owner or owner.get("status") != "active":
        return False
    return True


def issue(label: str, *, owner: str, engine: str = "cc", kind: str = "hand",
          ttl_seconds: int | None = None, projects: list[str] | tuple[str, ...] | None = None,
          machine_ref: str | None = None, oauth_client_id: str | None = None,
          oauth_resource: str | None = None,
          oauth_scopes: list[str] | tuple[str, ...] | None = None,
          selected: Path | None = None) -> dict:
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
    selected_projects: list[str] = []
    target = selected or path()
    with file_lock(str(target) + ".lock"):
        rows = _load(target)
        for row in rows:
            if row.get("label") == name and row.get("owner") == who and row.get("kind") == credential_kind and not row.get("revoked"):
                row["revoked"] = True
        token = "oc_" + credential_kind + "_" + secrets.token_urlsafe(32)
        now = _now()
        row = {"label": name, "hash": _hash(token), "owner": who, "engine": adapter,
               "kind": credential_kind, "issued_at": _iso(now),
               "projects": selected_projects,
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
        _save(rows, target)
    return {"ok": True, "label": name, "engine": adapter, "kind": credential_kind,
            "projects": selected_projects,
            "expires_in": ttl, "token": token}


def register_digest(digest: str, *, label: str, owner: str, engine: str, kind: str = "hand",
                    selected: Path | None = None) -> None:
    if not re.fullmatch(r"[0-9a-f]{64}", digest): raise ValueError("invalid_digest")
    if not LABEL.fullmatch(label) or engine not in ENGINES or kind not in KINDS: raise ValueError("invalid_credential")
    account = users.get(owner)
    if not account: raise PermissionError("Account owner does not exist")
    projects: list[str] = []
    target = selected or path()
    with file_lock(str(target) + ".lock"):
        rows = _load(target)
        hit = next((row for row in rows if row.get("hash") == digest), None)
        if hit is None:
            rows.append({"label": label, "hash": digest, "owner": owner, "engine": engine,
                         "kind": kind, "issued_at": _iso(_now()), "expires_at": None,
                         "projects": projects, "revoked": False, "migrated": True})
        else:
            if hit.get('revoked') or any(hit.get(k)!=v for k,v in {
                'label':label, 'owner':owner, 'engine':engine, 'kind':kind,
            }.items()):
                raise ValueError('credential digest conflict; revoked material cannot be reactivated')
        _save(rows, target)


def register_provisioned(token: str, **facts) -> None:
    secret = str(token or "").strip()
    if not secret: raise ValueError("token_required")
    register_digest(_hash(secret), **facts)


def list_for_owner(owner: str, *, selected: Path | None = None) -> list[dict]:
    return [{key: row.get(key) for key in ("label", "engine", "kind", "issued_at", "expires_at", "last_seen", "revoked", "machine_ref", "oauth_client_id")}
            for row in _load(selected) if row.get("owner") == owner]


def revoke(label: str, *, owner: str, kind: str | None = None,
           selected: Path | None = None) -> bool:
    target = selected or path()
    with file_lock(str(target) + ".lock"):
        rows, found = _load(target), False
        for row in rows:
            if (row.get("label") == label and row.get("owner") == owner
                    and (kind is None or row.get("kind") == kind) and not row.get("revoked")):
                row["revoked"] = True; found = True
        if found: _save(rows, target)
    return found


def public_admission(*, selected: Path | None = None) -> dict:
    # Desktop application sessions are human credentials, not machine
    # admission: they never enter the hash list consumed by machine routes.
    return {"principals": [{"h": row["hash"], "u": row["owner"], "e": row["engine"]}
                           for row in _load(selected)
                           if _active(row) and row.get("kind") != "app_session"]}


def verify(token: str, *, selected: Path | None = None, project_api=None,
           expected_resource: str | None = None) -> Principal | None:
    digest = _hash(str(token or ""))
    row = next((item for item in _load(selected) if item.get("hash") == digest), None)
    if row is None or not _active(row):
        return None
    kind, owner = str(row.get("kind") or "hand"), str(row.get("owner") or "")
    account = users.get(owner)
    if not account or account.get("status") != "active":
        return None
    scopes = set()
    if kind in {"hand", "bootstrap", "client"}: scopes.add("distribution:read")
    if kind == "hand": scopes.add("oc:mcp")
    if kind == "oauth_mcp":
        if not expected_resource or row.get("oauth_resource") != expected_resource:
            return None
        if row.get("oauth_scopes") != ["oc:mcp"] or not row.get("oauth_client_id"):
            return None
        if row.get("oauth_account_epoch") != account.get("session_epoch"):
            return None
        scopes.add("oc:mcp")
    if kind == "app_session" and row.get("app_session_account_epoch") != account.get("session_epoch"):
        return None
    if kind == "architecture": scopes.add("oc:architecture")
    if kind == "client": scopes.add("client:manage")
    # A machine Client has exactly the infrastructure capability needed by its
    # dedicated Host-link route.  It still has no oc:mcp scope and cannot enter
    # human business routes; bootstrap credentials remain capability-free.
    client_id = (str(row.get("oauth_client_id")) if kind == "oauth_mcp"
                 else f"oc-{kind}-{row.get('label')}")
    return Principal(subject=owner, client_id=client_id,
                     scopes=frozenset(scopes), claims={"credential_kind": kind,
                     "hand": row.get("label"), "engine": row.get("engine"), "roles": (kind,),
                     "account_epoch": int(account.get("session_epoch", 1))})


class AccountCredentialTokenVerifier:
    def __init__(self, *, store, project_api=None, expected_resource: str | None = None):
        self.store = store
        self.project_api = store.projects(project_api)
        self.expected_resource = expected_resource

    async def verify(self, token: str) -> Principal | None:
        # Storage failure propagates: a later migration verifier must not bypass it.
        with self.store.authentication_read():
            return verify(token, project_api=self.project_api,
                          expected_resource=self.expected_resource)

    def owns(self, token: str) -> bool:
        """A revoked provisioned token is a tombstone, not a legacy fallback."""
        with self.store.authentication_read():
            return any(row['hash']==_hash(token) for row in self.store.rows('oc_account_credential'))


def reconcile_legacy(legacy: Path, *, apply: bool = False, selected: Path | None = None) -> dict:
    from oc_app.bootstrap.owner_import import strict_json
    old = strict_json(legacy.read_bytes())
    if not isinstance(old,list) or any(not isinstance(row,dict) for row in old):
        raise ValueError('invalid legacy admission rows')
    existing_rows = {row.get("hash"): row for row in _load(selected)}
    report = {"live": [], "revoked": [], "orphan": [], "owner_mismatch": []}
    for row in old if isinstance(old, list) else []:
        if not re.fullmatch('[0-9a-f]{64}', str(row.get('hash',''))):
            raise ValueError('invalid legacy credential digest')
        fingerprint = len(report['live']) + len(report['revoked']) + len(report['orphan']) + len(report['owner_mismatch'])
        if row.get("revoked"):
            report["revoked"].append(fingerprint); continue
        if not users.get(str(row.get("owner") or "")):
            report["orphan"].append(fingerprint); continue
        existing = existing_rows.get(row.get("hash"))
        if existing and existing.get("owner") != row.get("owner"):
            report["owner_mismatch"].append(fingerprint); continue
        report["live"].append(fingerprint)
        if apply:
            raise ValueError('legacy admission apply retired; use reviewed Account owner import')
    report["ok"] = not report["orphan"] and not report["owner_mismatch"]
    report["applied"] = bool(apply)
    return report


__all__ = ["AccountCredentialTokenVerifier", "configure_project_api", "credentials_configured", "issue", "list_for_owner", "public_admission",
           "reconcile_legacy", "register_provisioned", "revoke", "verify"]
