"""Account platform user repository, the
account authority for a single-tenant, multi-member deployment.

## Must live outside every user's own home directory

Source of truth: explicitly activated OC SQL tables, a sibling of the
per-user home directories, never a descendant of one. If the user table
ever lived inside a user's own home, that user would be structurally
able to edit anyone else's account, including promoting themselves to
owner. The platform layer and the user layer are hierarchical, never
peers. A dedicated assertion pins this down as an enforced invariant,
so nobody "conveniently" moves it inside a home directory later.

## Only hashes are stored, never plaintext

Passwords go through a dedicated password module (scrypt, salted, with
tunable parameters); an invite code is stored only as a SHA-256 hash.
Plaintext appears exactly once, in the invite call's own return value,
and is never reproducible after that — the same discipline followed by
a token-generation function elsewhere.

## The id pattern is deliberately narrower than the general principal id

Only lowercase letters, digits, and hyphens. The general principal-id
pattern used on the frontend allows uppercase and dots, and both are
directory-naming traps, since an id doubles as a directory name:
uppercase is a problem because Windows and macOS are case-insensitive
by default, so two different-looking ids collide on disk; a dot is a
problem because it would make a single or double dot a legal id. A
reserved-word list is added on top: colliding with the platform
namespace's own name would let a user's home directory shadow the
platform table itself.

## Project authorization does not live here

It lives in the project declaration layer's own members field. Storing
it here too would create a second source of truth, guaranteed to drift.

"""
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone

from .sql_store import current

from ..domain import permissions, policies
from . import password as PW

SCHEMA_VERSION = 2
USERS_FILE = "users.json"
PLATFORM_DIR = "_platform"

# alphanumeric at both ends, hyphens allowed in the middle, 2 to 32
# characters. Requiring an alphanumeric ending matches the same slug
# convention used repo-wide — otherwise a trailing-hyphen variant and
# its bare form become two visually near-identical identities, and both
# end up as separate directory names
USER_ID = policies.USER_ID_PATTERN

# reserved words. The platform namespace name is a hard constraint per
# the module docstring above; the rest exist to prevent an id that
# looks like a system identity from causing misreadings in an audit log
RESERVED = policies.RESERVED_USER_IDS

ROLES = policies.ACCOUNT_ROLES
STATUSES = policies.ACCOUNT_STATUSES

DEFAULT_INVITE_TTL_DAYS = 7
DEFAULT_RESET_REQUEST_TTL_HOURS = 24
DEFAULT_RESET_TTL_MINUTES = 30
DEFAULT_BOOTSTRAP_TTL_MINUTES = 15
MAX_RECOVERY_TTL_MINUTES = 24 * 60
MAX_USERS = policies.MAX_USERS
MIN_PASSWORD_CHARS = policies.MIN_PASSWORD_CHARS


class UserStoreError(RuntimeError):
    pass


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(moment):
    return moment.isoformat().replace("+00:00", "Z")


def _parse_iso(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _sha256(text):
    import hashlib
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


# storage location
def root():
    return os.fspath(current().factory.path.parent)


def path():
    return os.fspath(current().factory.path)


def _lock_path():
    return current()


def file_lock(store):
    """Legacy business critical sections now own/borrow the SQL transaction."""
    return store.transaction()


def _assert_outside_user_homes(target=None):
    """Asserts the platform table never lives underneath a user's own home
    directory. See the module docstring above.

    A structural assertion, not a style check — violating it means some
    user could edit someone else's account.
    """
    parts = os.path.abspath(target or root()).replace("\\", "/").split("/")
    if "users" in parts[:-1]:
        idx = parts.index("users")
        # a path shaped like a user's own home directory means it
        # landed inside one
        if len(parts) > idx + 1:
            raise UserStoreError(
                "平台用户表不得落在用户家之下(%s);它必须是 users/ 的兄弟" % target or root())
    return True


# reads and writes
def _empty():
    return {"schema_version": SCHEMA_VERSION, "users": [], "invites": []}


def _load():
    store = current()
    with store._read() as connection:
        store.require_active(connection)
        return {'schema_version': SCHEMA_VERSION,
                'users': store.read_rows(connection, 'oc_account_user'),
                'invites': store.read_rows(connection, 'oc_account_invite')}


def _save(doc):
    current().save('oc_account_user', doc['users'])
    current().save('oc_account_invite', doc['invites'])


def _find(doc, user_id):
    for user in doc["users"]:
        if user.get("id") == user_id:
            return user
    return None


# projection — whatever goes out never carries a secret
_SECRET_KEYS = ("password", "preferences")


def _public(user):
    public = {k: v for k, v in user.items() if k not in _SECRET_KEYS}
    try:
        public.update(permissions.permission_projection(user))
    except permissions.PermissionPolicyError as error:
        raise UserStoreError(str(error)) from error
    return public


def _normalize_permission_fields(user):
    """Persist the canonical Account-owned permission fields.

    Existing schema-v1 users have no permission fields.  They are lazily
    migrated to the full-collaborator profile on the next Account write, while
    read projections already expose the same effective default.
    """
    try:
        projection = permissions.permission_projection(user)
    except permissions.PermissionPolicyError as error:
        raise UserStoreError(str(error)) from error
    user["permission_profile"] = projection["permission_profile"]
    user["permission_overrides"] = projection["permission_overrides"]
    user["permission_revision"] = projection["permission_revision"]


# validation
def check_user_id(value):
    try:
        return policies.validate_user_id(value)
    except policies.AccountPolicyError as error:
        raise UserStoreError(str(error)) from error


def check_password(value):
    try:
        return policies.validate_password(value)
    except policies.AccountPolicyError as error:
        raise UserStoreError(str(error)) from error


# actions
def invite(user_id, display_name="", role="member", ttl_days=DEFAULT_INVITE_TTL_DAYS):
    """Opens an account and produces a one-time invite code. Plaintext
    appears exactly once, in this return value.

    A nonexistent user is created in invited state; a user already
    invited gets a fresh code, a resend scenario, with the old code
    immediately invalidated; a user already active is rejected —
    resetting a password is a different action and shouldn't reuse the
    account-opening entry point.
    """
    uid = check_user_id(user_id)
    try:
        role = policies.validate_role(role)
    except policies.AccountPolicyError as error:
        raise UserStoreError(str(error)) from error
    if role != "member":
        # ``owner`` is established only by the explicit bootstrap/recovery path
        # (ensure_owner). Letting the normal invitation path create one would
        # make account.manage delegable despite the permission catalog saying it
        # is fixed and non-delegable.
        raise UserStoreError("owner_role_is_not_delegable")
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        if user is not None and user.get("status") == "active":
            return {"ok": False, "error": "already_active"}
        if user is None and len(doc["users"]) >= MAX_USERS:
            return {"ok": False, "error": "too_many_users"}

        now = _now()
        if user is None:
            user = {
                "id": uid,
                "display_name": str(display_name or uid)[:80],
                "role": role,
                "status": "invited",
                "password": None,
                "session_epoch": 1,
                "permission_profile": permissions.FULL_COLLABORATOR,
                "permission_overrides": {},
                "permission_revision": 1,
                "created_at": _iso(now),
                "last_login_at": None,
            }
            doc["users"].append(user)
        else:
            user["role"] = role
            if display_name:
                user["display_name"] = str(display_name)[:80]

        code = secrets.token_urlsafe(24)
        # the old code is invalidated — only the newest one survives
        # per user
        doc["invites"] = [i for i in doc["invites"] if i.get("user_id") != uid]
        doc["invites"].append({
            "user_id": uid,
            "code_hash": _sha256(code),
            "issued_at": _iso(now),
            "expires_at": _iso(now + timedelta(days=int(ttl_days))),
            "used_at": None,
        })
        _save(doc)
        return {"ok": True, "code": code, "user": _public(user)}


def activate(code, new_password):
    """Activates an account and sets a password using an invite code.

    A wrong code, an expired one, and an already-used one all raise the
    identical invalid-invite error. Distinguishing them would hand an
    attacker a free oracle confirming "this code exists but expired,"
    and an invite code is passed out of band already — meaning it could
    have been forwarded to someone else.
    """
    pw = check_password(new_password)
    digest = _sha256(str(code or ""))
    with file_lock(_lock_path()):
        doc = _load()
        now = _now()
        hit = None
        for entry in doc["invites"]:
            if entry.get("code_hash") != digest:
                continue
            if entry.get("used_at"):
                break                                   # already used
            expires = _parse_iso(entry.get("expires_at"))
            if expires is None or expires < now:
                break                                   # expired
            hit = entry
            break
        if hit is None:
            return {"ok": False, "error": "invalid_invite"}

        user = _find(doc, hit["user_id"])
        if user is None or user.get("status") == "suspended":
            return {"ok": False, "error": "invalid_invite"}

        user["password"] = PW.hash_password(pw)
        user["status"] = "active"
        user["activated_at"] = _iso(now)
        hit["used_at"] = _iso(now)
        _save(doc)
        return {"ok": True, "user": _public(user)}


def authenticate(user_id, plain):
    """Verifies a username and password, returning the user projection or
    None on failure.

    Both checks always run to completion and are combined afterward,
    never short-circuited — a short-circuit would make "was the
    username correct" measurable purely from response timing. When the
    user doesn't exist, a real scrypt derivation still runs against a
    dummy record, so the two failure cases take the same amount of time.
    """
    uid = str(user_id or "").strip()
    doc = _load()
    user = _find(doc, uid)

    if user is None or user.get("status") != "active" or not user.get("password"):
        # timing equivalence: a derivation with the same parameters
        # still runs, avoiding an instant return that would leak "this
        # user doesn't exist"
        PW.verify_password(str(plain or ""), _DUMMY_RECORD)
        return None
    if not PW.verify_password(plain, user["password"]):
        return None
    return _public(user)


def touch_login(user_id):
    """Records a successful login's timestamp. Fails silently — this is
observability, and shouldn't ever be able to block a login."""
    try:
        with file_lock(_lock_path()):
            doc = _load()
            user = _find(doc, str(user_id or "").strip())
            if user is None:
                return False
            user["last_login_at"] = _iso(_now())
            _save(doc)
            return True
    except Exception:  # noqa: BLE001
        return False


def get(user_id):
    user = _find(_load(), str(user_id or "").strip())
    return _public(user) if user else None


def list_users():
    return {"ok": True, "users": [_public(u) for u in _load()["users"]]}


def permission_migration_report(*, apply=False):
    """Report or materialize schema-v2 permission fields without secrets.

    The report is intentionally limited to account identity, status and the
    permission projection. Password records, preferences and invite hashes are
    never copied into migration output.
    """
    from contextlib import nullcontext
    with file_lock(_lock_path()) if apply else nullcontext():
        doc = _load()
        rows = []
        pending = 0
        for user in doc["users"]:
            materialized = all(key in user for key in (
                "permission_profile", "permission_overrides", "permission_revision",
            ))
            projection = permissions.permission_projection(user)
            if not materialized:
                pending += 1
                if apply:
                    _normalize_permission_fields(user)
            rows.append({
                "id": str(user.get("id") or ""),
                "status": str(user.get("status") or ""),
                "permission_profile": projection["permission_profile"],
                "permission_revision": projection["permission_revision"],
                "effective_permission_count": len(projection["effective_permissions"]),
                "materialized": materialized or bool(apply),
            })
        if apply and pending:
            _save(doc)
        return {
            "ok": True,
            "schema_version": SCHEMA_VERSION,
            "apply": bool(apply),
            "pending": pending,
            "users": rows,
        }


def set_permissions(
    user_id,
    permission_profile=permissions.FULL_COLLABORATOR,
    permission_overrides=None,
    expected_revision=None,
):
    """Update one account's product capabilities with optimistic locking.

    ``account.manage`` is never accepted as an override.  It remains derived
    from the immutable owner/member role boundary, so a malformed request
    cannot silently delegate account administration.
    """
    uid = str(user_id or "").strip()
    if not isinstance(expected_revision, int) or isinstance(expected_revision, bool):
        raise UserStoreError("expected_permission_revision_required")
    try:
        profile = permissions.normalize_profile(permission_profile)
        overrides = permissions.normalize_overrides(permission_overrides)
        expected = permissions.permission_revision(expected_revision)
    except permissions.PermissionPolicyError as error:
        raise UserStoreError(str(error)) from error

    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        if user is None:
            return {"ok": False, "error": "not_found"}
        try:
            current = permissions.permission_projection(user)
        except permissions.PermissionPolicyError as error:
            raise UserStoreError(str(error)) from error
        if expected != current["permission_revision"]:
            return {
                "ok": False,
                "error": "revision_conflict",
                "current": current,
            }
        if (
            profile == current["permission_profile"]
            and overrides == current["permission_overrides"]
        ):
            return {"ok": True, "changed": False, "user": _public(user)}

        user["permission_profile"] = profile
        user["permission_overrides"] = overrides
        user["permission_revision"] = current["permission_revision"] + 1
        _save(doc)
        return {"ok": True, "changed": True, "user": _public(user)}


TRIAGE_MAX_MARKS = 500
TRIAGE_SNOOZE_MS = 2 * 60 * 60 * 1000


def _triage_projection(user):
    raw = (user.get("preferences") or {}).get("cockpit_triage") or {}
    marks = raw.get("marks") if isinstance(raw.get("marks"), dict) else {}
    return {
        "ok": True,
        "revision": int(raw.get("revision") or 0),
        "marks": {
            str(key): value
            for key, value in marks.items()
            if isinstance(key, str) and _valid_message_id(key)
            and isinstance(value, dict) and value.get("state") in {"done", "snoozed"}
            and (value.get("state") != "snoozed" or isinstance(value.get("until"), int))
        },
    }


def get_cockpit_triage(user_id):
    """Return one account's bounded inbox reading state.

    This is a preference, not a business fact: only message ids, done/snoozed,
    and an expiry are stored. It is deliberately omitted from the public
    account projection and available only through the caller-bound endpoint.
    """
    user = _find(_load(), str(user_id or "").strip())
    if user is None:
        return {"ok": False, "error": "not_found"}
    return _triage_projection(user)


def update_cockpit_triage(user_id, operation, **facts):
    uid = str(user_id or "").strip()
    action = str(operation or "").strip()
    if action not in {"mark", "restore", "restore_all", "prune"}:
        raise UserStoreError("invalid_triage_operation")
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        if user is None:
            return {"ok": False, "error": "not_found"}
        preferences = user.setdefault("preferences", {})
        triage = preferences.setdefault("cockpit_triage", {"revision": 0, "marks": {}})
        marks = triage.setdefault("marks", {})
        if not isinstance(marks, dict):
            marks = {}
            triage["marks"] = marks
        before = json.dumps(marks, ensure_ascii=False, sort_keys=True)

        if action == "restore_all":
            marks.clear()
        elif action == "prune":
            live = facts.get("message_ids")
            if (not isinstance(live, list) or len(live) > TRIAGE_MAX_MARKS
                    or any(not _valid_message_id(value) for value in live)):
                raise UserStoreError("invalid_triage_message_ids")
            keep = {str(value) for value in live}
            triage["marks"] = {key: value for key, value in marks.items() if key in keep}
        else:
            message_id = str(facts.get("message_id") or "")
            if not _valid_message_id(message_id):
                raise UserStoreError("invalid_triage_message_id")
            if action == "restore":
                marks.pop(message_id, None)
            else:
                state = str(facts.get("state") or "")
                if state not in {"done", "snoozed"}:
                    raise UserStoreError("invalid_triage_state")
                if message_id not in marks and len(marks) >= TRIAGE_MAX_MARKS:
                    raise UserStoreError("too_many_triage_marks")
                mark = {"state": state}
                if state == "snoozed":
                    mark["until"] = int(datetime.now(timezone.utc).timestamp() * 1000) + TRIAGE_SNOOZE_MS
                marks[message_id] = mark

        if json.dumps(triage["marks"], ensure_ascii=False, sort_keys=True) == before:
            return _triage_projection(user)
        triage["revision"] = int(triage.get("revision") or 0) + 1
        _save(doc)
        return _triage_projection(user)


def _valid_message_id(value):
    text = str(value or "")
    return 0 < len(text) <= 200 and text.strip() == text and all(ord(char) >= 32 for char in text)


def set_status(user_id, status):
    try:
        status = policies.validate_status(status)
    except policies.AccountPolicyError as error:
        raise UserStoreError(str(error)) from error
    uid = str(user_id or "").strip()
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        if user is None:
            return {"ok": False, "error": "not_found"}
        if error := policies.status_change_error(doc["users"], user, status):
            # the last active owner can never be deactivated — that
            # would lock everyone out with no recovery path left
            return {"ok": False, "error": error}
        user["status"] = status
        if status == "suspended":
            user["session_epoch"] = int(user.get("session_epoch", 1)) + 1
        _save(doc)
        return {"ok": True, "user": _public(user)}


def revoke_sessions(user_id):
    """Kicks a user out: bumps their epoch by one, immediately invalidating
    every one of their own sessions — nobody else is affected.

    Sessions themselves remain stateless, carrying the epoch inside
    their own signature, so no session table is needed here at all.
    """
    uid = str(user_id or "").strip()
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        if user is None:
            return {"ok": False, "error": "not_found"}
        user["session_epoch"] = int(user.get("session_epoch", 1)) + 1
        _save(doc)
        return {"ok": True, "user": _public(user)}


def session_epoch(user_id):
    user = _find(_load(), str(user_id or "").strip())
    return int(user.get("session_epoch", 1)) if user else None


def _bounded_minutes(value, default):
    try:
        minutes = int(value if value is not None else default)
    except (TypeError, ValueError):
        raise UserStoreError("invalid_recovery_ttl") from None
    if minutes < 5 or minutes > MAX_RECOVERY_TTL_MINUTES:
        raise UserStoreError("invalid_recovery_ttl")
    return minutes


def request_password_reset(user_id, ttl_hours=DEFAULT_RESET_REQUEST_TTL_HOURS):
    """Record an Owner-visible recovery request without becoming an account oracle."""
    uid = str(user_id or "").strip()
    try:
        hours = int(ttl_hours)
    except (TypeError, ValueError):
        hours = DEFAULT_RESET_REQUEST_TTL_HOURS
    hours = min(max(hours, 1), 72)
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid) if USER_ID.fullmatch(uid) and uid not in RESERVED else None
        if user is not None and user.get("status") == "active":
            now = _now()
            connection = current().connection
            connection.execute(
                "UPDATE oc_account_password_reset_request SET resolved_at=? "
                "WHERE user_id=? AND resolved_at IS NULL",
                (_iso(now), uid),
            )
            connection.execute(
                "INSERT INTO oc_account_password_reset_request "
                "(id,user_id,requested_at,expires_at,resolved_at) VALUES (?,?,?,?,NULL)",
                (secrets.token_hex(16), uid, _iso(now), _iso(now + timedelta(hours=hours))),
            )
    # Always identical, including malformed, unknown, invited and suspended IDs.
    return {"ok": True, "accepted": True}


def pending_password_resets():
    now = _iso(_now())
    store = current()
    with store._read() as connection:
        store.require_active(connection)
        rows = connection.execute(
            "SELECT r.user_id,r.requested_at,r.expires_at FROM oc_account_password_reset_request r "
            "JOIN oc_account_user u ON u.id=r.user_id "
            "WHERE r.resolved_at IS NULL AND r.expires_at>? AND u.status='active' "
            "ORDER BY r.requested_at DESC",
            (now,),
        ).fetchall()
    return {"ok": True, "requests": [dict(row) for row in rows]}


def issue_password_reset(user_id, *, issued_by, ttl_minutes=DEFAULT_RESET_TTL_MINUTES):
    uid = str(user_id or "").strip()
    issuer = str(issued_by or "").strip()
    minutes = _bounded_minutes(ttl_minutes, DEFAULT_RESET_TTL_MINUTES)
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        owner = _find(doc, issuer)
        if user is None:
            return {"ok": False, "error": "not_found"}
        if user.get("status") != "active":
            return {"ok": False, "error": "not_active"}
        if owner is None or owner.get("status") != "active" or owner.get("role") != "owner":
            return {"ok": False, "error": "issuer_not_active_owner"}
        now = _now()
        observed = _iso(now)
        connection = current().connection
        connection.execute(
            "UPDATE oc_account_password_reset_grant SET used_at=? "
            "WHERE user_id=? AND used_at IS NULL",
            (observed, uid),
        )
        connection.execute(
            "UPDATE oc_account_password_reset_request SET resolved_at=? "
            "WHERE user_id=? AND resolved_at IS NULL",
            (observed, uid),
        )
        code = "oc_reset_" + secrets.token_urlsafe(32)
        connection.execute(
            "INSERT INTO oc_account_password_reset_grant "
            "(hash,user_id,issued_by,issued_at,expires_at,used_at) VALUES (?,?,?,?,?,NULL)",
            (_sha256(code), uid, issuer, observed,
             _iso(now + timedelta(minutes=minutes))),
        )
        return {"ok": True, "code": code, "expires_in": minutes * 60,
                "user": _public(user)}


def reset_password(code, new_password):
    password = check_password(new_password)
    digest = _sha256(str(code or ""))
    with file_lock(_lock_path()):
        now = _now()
        observed = _iso(now)
        connection = current().connection
        grant = connection.execute(
            "SELECT user_id,expires_at,used_at FROM oc_account_password_reset_grant WHERE hash=?",
            (digest,),
        ).fetchone()
        if grant is None or grant["used_at"] is not None or grant["expires_at"] <= observed:
            return {"ok": False, "error": "invalid_reset"}
        doc = _load()
        user = _find(doc, str(grant["user_id"]))
        if user is None or user.get("status") != "active":
            return {"ok": False, "error": "invalid_reset"}
        user["password"] = PW.hash_password(password)
        user["session_epoch"] = int(user.get("session_epoch", 1)) + 1
        _save(doc)
        connection.execute(
            "UPDATE oc_account_password_reset_grant SET used_at=? "
            "WHERE user_id=? AND used_at IS NULL",
            (observed, user["id"]),
        )
        connection.execute(
            "UPDATE oc_account_password_reset_request SET resolved_at=? "
            "WHERE user_id=? AND resolved_at IS NULL",
            (observed, user["id"]),
        )
        return {"ok": True, "user": _public(user)}


def issue_owner_bootstrap(ttl_minutes=DEFAULT_BOOTSTRAP_TTL_MINUTES):
    """Create a short-lived install-session secret; only valid while Account is empty."""
    minutes = _bounded_minutes(ttl_minutes, DEFAULT_BOOTSTRAP_TTL_MINUTES)
    with file_lock(_lock_path()):
        if _load()["users"]:
            return {"ok": False, "error": "bootstrap_closed"}
        now = _now()
        code = "oc_bootstrap_" + secrets.token_urlsafe(32)
        current().connection.execute(
            "INSERT INTO oc_account_bootstrap_grant (id,hash,issued_at,expires_at,used_at) "
            "VALUES (1,?,?,?,NULL) ON CONFLICT(id) DO UPDATE SET "
            "hash=excluded.hash,issued_at=excluded.issued_at,expires_at=excluded.expires_at,used_at=NULL",
            (_sha256(code), _iso(now), _iso(now + timedelta(minutes=minutes))),
        )
        return {"ok": True, "code": code, "expires_in": minutes * 60}


def owner_bootstrap_status(code):
    digest = _sha256(str(code or ""))
    now = _iso(_now())
    store = current()
    with store._read() as connection:
        store.require_active(connection)
        users_count = int(connection.execute("SELECT count(*) FROM oc_account_user").fetchone()[0])
        grant = connection.execute(
            "SELECT expires_at,used_at FROM oc_account_bootstrap_grant WHERE id=1 AND hash=?",
            (digest,),
        ).fetchone()
    available = users_count == 0 and grant is not None and grant["used_at"] is None and grant["expires_at"] > now
    return {"ok": True, "state": "available" if available else "closed"}


def activate_owner_bootstrap(code, user_id, display_name, new_password):
    uid = check_user_id(user_id)
    password = check_password(new_password)
    digest = _sha256(str(code or ""))
    with file_lock(_lock_path()):
        doc = _load()
        now = _now()
        observed = _iso(now)
        connection = current().connection
        grant = connection.execute(
            "SELECT expires_at,used_at FROM oc_account_bootstrap_grant WHERE id=1 AND hash=?",
            (digest,),
        ).fetchone()
        if doc["users"] or grant is None or grant["used_at"] is not None or grant["expires_at"] <= observed:
            return {"ok": False, "error": "invalid_bootstrap"}
        user = {
            "id": uid,
            "display_name": str(display_name or uid)[:80],
            "role": "owner",
            "status": "active",
            "password": PW.hash_password(password),
            "session_epoch": 1,
            "permission_profile": permissions.FULL_COLLABORATOR,
            "permission_overrides": {},
            "permission_revision": 1,
            "created_at": observed,
            "activated_at": observed,
            "last_login_at": None,
        }
        doc["users"].append(user)
        _save(doc)
        connection.execute("UPDATE oc_account_bootstrap_grant SET used_at=? WHERE id=1", (observed,))
        return {"ok": True, "user": _public(user)}


def ensure_owner(user_id, display_name="", plain=None):
    """Bootstrap: ensures an active owner exists. Idempotent.

    For deployment use — the very first account can't be produced by an
    invite, since there's nobody yet to send one. If an active user
    already exists with the same id, only the role is filled in; the
    password is left untouched.
    """
    uid = check_user_id(user_id)
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        now = _now()
        if user is None:
            if plain is None:
                return {"ok": False, "error": "password_required"}
            user = {
                "id": uid,
                "display_name": str(display_name or uid)[:80],
                "role": "owner",
                "status": "active",
                "password": PW.hash_password(check_password(plain)),
                "session_epoch": 1,
                "permission_profile": permissions.FULL_COLLABORATOR,
                "permission_overrides": {},
                "permission_revision": 1,
                "created_at": _iso(now),
                "activated_at": _iso(now),
                "last_login_at": None,
            }
            doc["users"].append(user)
        else:
            user["role"] = "owner"
            if user.get("status") != "active" and user.get("password"):
                user["status"] = "active"
        _save(doc)
        return {"ok": True, "user": _public(user)}


def owners():
    return [u["id"] for u in _load()["users"]
            if u.get("role") == "owner" and u.get("status") == "active"]


def active_ids():
    return [u["id"] for u in _load()["users"] if u.get("status") == "active"]


# a dummy record used for timing equivalence, a module-level constant
# — computing it fresh each time would introduce its own timing
# variance
_DUMMY_RECORD = None


def _init_dummy():
    global _DUMMY_RECORD
    if _DUMMY_RECORD is None:
        try:
            _DUMMY_RECORD = PW.hash_password("x" * 32)
        except PW.ScryptUnavailable:
            _DUMMY_RECORD = {"algo": PW.ALGO, "salt": "00", "hash": "00"}
    return _DUMMY_RECORD


_init_dummy()


# CLI: the owner's own account-opening entry point, private-side only
#
# why account-opening is a command line or private-console action
# rather than a public-facing console page: see the comment sitting
# above a related persona constant elsewhere. In one sentence: a
# compromised public panel might be able to forge a session, a
# recoverable situation — but it should never be able to open a new
# account, since that's persistent and equally valid on the private
# side too
def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="OC 平台用户表(owner 私域面)")
    ap.add_argument('--database', required=True, help='显式已初始化并激活的 OC SQL 数据库')
    sub = ap.add_subparsers(dest="cmd")

    b = sub.add_parser("bootstrap", help="建第一个 owner(没人能给自己发邀请)")
    b.add_argument("id")
    b.add_argument("--password", required=True)
    b.add_argument("--name", default="")

    link = sub.add_parser("bootstrap-link", help="为首个 owner 签发短期、单次 Web 安装链接")
    link.add_argument("--ttl-minutes", type=int, default=DEFAULT_BOOTSTRAP_TTL_MINUTES)
    link.add_argument("--cockpit-url", default="http://127.0.0.1:4173/")

    i = sub.add_parser("invite", help="开账号并产出一次性邀请码")
    i.add_argument("id")
    i.add_argument("--name", default="")
    i.add_argument("--role", default="member", choices=("member",))
    i.add_argument("--ttl-days", type=int, default=DEFAULT_INVITE_TTL_DAYS)

    sub.add_parser("list")
    migration = sub.add_parser(
        "permissions-migration",
        help="审计旧账号权限字段；默认 dry-run",
    )
    migration.add_argument("--apply", action="store_true")
    for name in ("suspend", "resume", "kick"):
        p = sub.add_parser(name)
        p.add_argument("id")

    args = ap.parse_args(argv)
    from oc_app.bootstrap.storage import configure_storage
    from .sql_store import AccountStore, bind
    _, runtime = configure_storage(path=args.database)
    runtime.check()
    store = AccountStore(factory=runtime.relational)
    with bind(store):
        return _run_command(args, ap)


def _run_command(args, ap):
    try:
        if args.cmd == "bootstrap":
            out = ensure_owner(args.id, args.name, args.password)
        elif args.cmd == "bootstrap-link":
            out = issue_owner_bootstrap(args.ttl_minutes)
            if out.get("ok"):
                print("首个 Owner 安装链接(仅此一次可见,请只在可信浏览器打开):")
                print("  " + str(args.cockpit_url).rstrip("/#") + "/#bootstrap=" + out["code"])
                print("链接 %d 分钟后过期；首个账号建立后入口永久关闭。" % args.ttl_minutes)
                return 0
        elif args.cmd == "invite":
            out = invite(args.id, args.name, args.role, args.ttl_days)
            if out.get("ok"):
                print("邀请码(仅此一次可见,请带外发给对方):")
                print("  " + out["code"])
                print("对方打开座舱 → 用邀请码激活 → 自设密码。%d 天后过期。" % args.ttl_days)
                return 0
        elif args.cmd == "list":
            for user in list_users()["users"]:
                print("%-20s %-8s %-10s %s" % (user["id"], user["role"], user["status"],
                                               user.get("display_name", "")))
            return 0
        elif args.cmd == "permissions-migration":
            print(json.dumps(
                permission_migration_report(apply=args.apply),
                ensure_ascii=False, indent=2, sort_keys=True,
            ))
            return 0
        elif args.cmd in ("suspend", "resume"):
            out = set_status(args.id, "suspended" if args.cmd == "suspend" else "active")
        elif args.cmd == "kick":
            out = revoke_sessions(args.id)
        else:
            ap.print_help()
            return 2
    except UserStoreError as error:
        print("✗ %s" % error)
        return 1

    if not out.get("ok"):
        print("✗ %s" % out.get("error"))
        return 1
    print("✓ %s" % json.dumps(out.get("user", out), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
