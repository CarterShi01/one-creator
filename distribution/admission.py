"""Distribution-owned admission ledger for installed Hands.

The ledger stores hashes only.  Plaintext is returned exactly once by
``issue`` and never written to disk.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")
_ENGINES = frozenset(("cc", "codex", "hermes"))


def default_path() -> Path:
    configured = os.environ.get("OC_ADMISSION_LEDGER", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    root = os.environ.get("OC_STORAGE_ROOT", "").strip()
    if not root:
        raise RuntimeError("OC_ADMISSION_LEDGER or OC_STORAGE_ROOT is required")
    return Path(root).resolve() / "system" / "distribution" / "admission-keys.json"


def _hash(token: str) -> str: return hashlib.sha256(token.encode("utf-8")).hexdigest()
def _load(path: Path) -> list[dict]:
    if not path.is_file(): return []
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list): raise ValueError("admission ledger is corrupt")
    return [row for row in value if isinstance(row, dict)]
def _save(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(temp, 0o600); temp.replace(path)


def issue(label: str, *, owner: str, engine: str = "cc", path: Path | None = None) -> dict:
    name, kind, who = str(label).strip(), str(engine).strip().lower(), str(owner).strip()
    if not _LABEL.fullmatch(name): raise ValueError("invalid_label")
    if kind not in _ENGINES: raise ValueError("invalid_engine")
    if not who: raise PermissionError("authenticated owner required")
    ledger = path or default_path(); rows = _load(ledger)
    for row in rows:
        if row.get("label") == name and row.get("owner") == who and not row.get("revoked"):
            row["revoked"] = True
    token = secrets.token_urlsafe(32)
    rows.append({"label": name, "hash": _hash(token), "owner": who, "engine": kind,
                 "issued_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "revoked": False})
    _save(ledger, rows)
    return {"ok": True, "label": name, "engine": kind, "token": token}


def register_provisioned(token: str, *, label: str, owner: str,
                         engine: str = "cc", path: Path | None = None) -> None:
    """Register a deployment-custodied token without persisting plaintext.

    Contexture and the public Gateway must authenticate the same bootstrap
    principal during deployment. This imports that already-provisioned token
    into Distribution's hash-only identity ledger and is idempotent across
    releases and token rotation.
    """

    secret, name = str(token).strip(), str(label).strip()
    kind, who = str(engine).strip().lower(), str(owner).strip()
    if not secret: raise ValueError("token_required")
    if not _LABEL.fullmatch(name): raise ValueError("invalid_label")
    if kind not in _ENGINES: raise ValueError("invalid_engine")
    if not who: raise PermissionError("authenticated owner required")
    ledger = path or default_path(); rows = _load(ledger); digest = _hash(secret)
    matching = next((row for row in rows if row.get("hash") == digest), None)
    for row in rows:
        if (row is not matching and row.get("label") == name
                and row.get("owner") == who and not row.get("revoked")):
            row["revoked"] = True
    if matching is None:
        rows.append({"label": name, "hash": digest, "owner": who, "engine": kind,
                     "issued_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                     "revoked": False})
    else:
        matching.update({"label": name, "owner": who, "engine": kind, "revoked": False})
    _save(ledger, rows)


def list_for_owner(owner: str, *, path: Path | None = None) -> list[dict]:
    return [{key: row.get(key) for key in ("label", "engine", "issued_at", "last_seen", "revoked")}
            for row in _load(path or default_path()) if row.get("owner") == owner]


def revoke_for_owner(label: str, *, owner: str, path: Path | None = None) -> bool:
    ledger = path or default_path(); rows, hit = _load(ledger), False
    for row in rows:
        if row.get("label") == label and row.get("owner") == owner and not row.get("revoked"):
            row["revoked"] = True; hit = True
    if hit: _save(ledger, rows)
    return hit


def export_public(*, path: Path | None = None) -> dict:
    # A fresh Distribution instance has no issued Hands yet.  Read-only
    # publication must represent that as an empty ledger, not turn a normal
    # gateway refresh into a dropped HTTP connection merely because storage
    # activation has not happened before the first issuance.
    try:
        rows = _load(path or default_path())
    except RuntimeError:
        rows = []
    live = [row for row in rows if not row.get("revoked")]
    return {"principals": [{"h": row["hash"], "u": row["owner"], "e": row["engine"]} for row in live]}
