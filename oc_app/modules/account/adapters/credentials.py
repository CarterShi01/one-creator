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
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from contexture import Principal
from oc_app.platform.persistence.atomic_file import file_lock
from oc_app.modules.project.api import ProjectAPI
from storage.api import configured as storage_configured
from storage.api import location as storage_location

from . import users


_project_api: ProjectAPI | None = None


def configure_project_api(api: ProjectAPI) -> None:
    global _project_api
    _project_api = api


def _visible_projects(account: dict, owner: str) -> set[str]:
    if _project_api is None:
        raise RuntimeError("Account credential adapter needs ProjectAPI")
    projects = _project_api.list_projects()["projects"]
    if account.get("role") == "owner":
        return {
            str(project["slug"])
            for project in projects
            if project.get("status") != "archived"
        }
    return {
        str(project["slug"])
        for project in projects
        if owner in (project.get("members") or ())
        and project.get("status") != "archived"
    }


LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")
RUNNER_ID = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._:-]{0,46}[A-Za-z0-9])?$")
ENGINES = frozenset({"cc", "codex", "hermes", "runner", "activity", "client"})
KINDS = frozenset({"hand", "architecture", "bootstrap", "runner", "activity", "client"})
MAX_BOOTSTRAP_TTL = 60 * 60


def path() -> Path:
    configured = os.environ.get("OC_ACCOUNT_CREDENTIAL_LEDGER", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    if os.environ.get("OC_PLATFORM_ROOT"):
        return Path(os.environ["OC_PLATFORM_ROOT"]).expanduser().resolve() / "credentials.json"
    if storage_configured():
        return storage_location("platform.credentials", purpose="admin").path
    raise RuntimeError("Account credential storage is not configured")


def credentials_configured() -> bool:
    """Whether an explicit ledger/test root or the Storage catalog is available."""
    try:
        path()
    except RuntimeError:
        return False
    return True


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _load(selected: Path | None = None) -> list[dict]:
    target = selected or path()
    if not target.is_file():
        return []
    value = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("schema") != "oc.account-credentials/1" or not isinstance(value.get("credentials"), list):
        raise ValueError("Account credential ledger is corrupt")
    return [dict(row) for row in value["credentials"] if isinstance(row, dict)]


def _save(rows: list[dict], selected: Path | None = None) -> None:
    target = selected or path()
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".credentials-", dir=target.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            json.dump({"schema": "oc.account-credentials/1", "credentials": rows}, stream,
                      ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try: os.unlink(temporary)
        except FileNotFoundError: pass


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
    return bool(owner and owner.get("status") == "active")


def issue(label: str, *, owner: str, engine: str = "cc", kind: str = "hand",
          ttl_seconds: int | None = None, projects: list[str] | tuple[str, ...] | None = None,
          selected: Path | None = None) -> dict:
    name, who, adapter, credential_kind = str(label).strip(), str(owner).strip(), str(engine).lower(), str(kind).lower()
    if not LABEL.fullmatch(name): raise ValueError("invalid_label")
    if adapter not in ENGINES: raise ValueError("invalid_engine")
    if credential_kind not in KINDS: raise ValueError("invalid_credential_kind")
    if credential_kind == "runner" and not RUNNER_ID.fullmatch(name):
        raise ValueError("invalid_runner_id")
    account = users.get(who)
    if not account or account.get("status") != "active": raise PermissionError("active Account owner required")
    if credential_kind == "architecture" and account.get("role") != "owner":
        raise PermissionError("architecture credential requires an owner Account")
    ttl = None
    if credential_kind == "bootstrap":
        ttl = int(ttl_seconds or 900)
        if ttl < 60 or ttl > MAX_BOOTSTRAP_TTL: raise ValueError("invalid_bootstrap_ttl")
    visible = _visible_projects(account, who)
    selected_projects = sorted(set(str(value) for value in (projects or visible) if str(value)))
    if not set(selected_projects).issubset(visible): raise PermissionError("credential project is not Account-visible")
    if credential_kind == "runner" and not selected_projects: raise ValueError("runner credential needs a project")
    target = selected or path()
    with file_lock(str(target) + ".lock"):
        rows = _load(target)
        for row in rows:
            if row.get("label") == name and row.get("owner") == who and row.get("kind") == credential_kind and not row.get("revoked"):
                row["revoked"] = True
        token = "oc_" + credential_kind + "_" + secrets.token_urlsafe(32)
        now = _now()
        rows.append({"label": name, "hash": _hash(token), "owner": who, "engine": adapter,
                     "kind": credential_kind, "issued_at": _iso(now),
                     "projects": selected_projects,
                     "expires_at": _iso(now + timedelta(seconds=ttl)) if ttl else None,
                     "revoked": False})
        _save(rows, target)
    return {"ok": True, "label": name, "engine": adapter, "kind": credential_kind,
            "projects": selected_projects,
            "expires_in": ttl, "token": token}


def register_digest(digest: str, *, label: str, owner: str, engine: str, kind: str = "hand",
                    selected: Path | None = None) -> None:
    if not re.fullmatch(r"[0-9a-f]{64}", digest): raise ValueError("invalid_digest")
    if not LABEL.fullmatch(label) or engine not in ENGINES or kind not in KINDS: raise ValueError("invalid_credential")
    if kind == "runner" and not RUNNER_ID.fullmatch(label): raise ValueError("invalid_runner_id")
    account = users.get(owner)
    if not account: raise PermissionError("Account owner does not exist")
    if kind == "architecture" and account.get("role") != "owner":
        raise PermissionError("architecture credential requires an owner Account")
    visible = _visible_projects(account, owner)
    projects = sorted(visible)
    target = selected or path()
    with file_lock(str(target) + ".lock"):
        rows = _load(target)
        hit = next((row for row in rows if row.get("hash") == digest), None)
        if hit is None:
            rows.append({"label": label, "hash": digest, "owner": owner, "engine": engine,
                         "kind": kind, "issued_at": _iso(_now()), "expires_at": None,
                         "projects": projects, "revoked": False, "migrated": True})
        else:
            hit.update({"label": label, "owner": owner, "engine": engine, "kind": kind,
                        "projects": projects, "revoked": False})
        _save(rows, target)


def register_provisioned(token: str, **facts) -> None:
    secret = str(token or "").strip()
    if not secret: raise ValueError("token_required")
    register_digest(_hash(secret), **facts)


def list_for_owner(owner: str, *, selected: Path | None = None) -> list[dict]:
    return [{key: row.get(key) for key in ("label", "engine", "kind", "issued_at", "expires_at", "last_seen", "revoked")}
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
    return {"principals": [{"h": row["hash"], "u": row["owner"], "e": row["engine"]}
                           for row in _load(selected) if _active(row)]}


def verify(token: str, *, selected: Path | None = None) -> Principal | None:
    digest = _hash(str(token or ""))
    row = next((item for item in _load(selected) if item.get("hash") == digest), None)
    if row is None or not _active(row):
        return None
    kind, owner = str(row.get("kind") or "hand"), str(row.get("owner") or "")
    account = users.get(owner)
    if not account or account.get("status") != "active":
        return None
    visible = _visible_projects(account, owner)
    projects = tuple(sorted(
        visible & set(row.get("projects") or ()) if kind == "runner" else visible
    ))
    founder = account.get("role") == "owner"
    scopes = set()
    if kind in {"hand", "bootstrap", "client"}: scopes.add("distribution:read")
    if kind == "hand": scopes.add("oc:mcp")
    if kind == "architecture": scopes.add("oc:architecture")
    if kind == "activity": scopes.add("activity:write")
    if kind == "runner": scopes.update({"runner:claim", "runner:write", "runtime:session"})
    if kind == "client": scopes.add("client:manage")
    if founder:
        scopes.add("oc:founder")
    return Principal(subject=owner, client_id=f"oc-{kind}-{row.get('label')}",
                     scopes=frozenset(scopes), claims={"credential_kind": kind,
                     "hand": row.get("label"), "engine": row.get("engine"), "roles": (kind,),
                     "projects": projects, "founder": founder,
                     "account_role": account.get("role")})


class AccountCredentialTokenVerifier:
    async def verify(self, token: str) -> Principal | None:
        try: return verify(token)
        except (OSError, RuntimeError, ValueError): return None


def reconcile_legacy(legacy: Path, *, apply: bool = False, selected: Path | None = None) -> dict:
    old = json.loads(legacy.read_text()) if legacy.is_file() else []
    current = {row.get("hash"): row for row in _load(selected)}
    report = {"live": [], "revoked": [], "orphan": [], "owner_mismatch": []}
    for row in old if isinstance(old, list) else []:
        fingerprint = str(row.get("hash") or "")[:12]
        if row.get("revoked"):
            report["revoked"].append(fingerprint); continue
        if not users.get(str(row.get("owner") or "")):
            report["orphan"].append(fingerprint); continue
        existing = current.get(row.get("hash"))
        if existing and existing.get("owner") != row.get("owner"):
            report["owner_mismatch"].append(fingerprint); continue
        report["live"].append(fingerprint)
        if apply and existing is None:
            register_digest(str(row["hash"]), label=str(row["label"]), owner=str(row["owner"]),
                            engine=str(row.get("engine") or "cc"), selected=selected)
    report["ok"] = not report["orphan"] and not report["owner_mismatch"]
    report["applied"] = bool(apply)
    return report


__all__ = ["AccountCredentialTokenVerifier", "configure_project_api", "credentials_configured", "issue", "list_for_owner", "public_admission",
           "reconcile_legacy", "register_provisioned", "revoke", "verify"]
