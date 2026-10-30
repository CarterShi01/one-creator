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
import sqlite3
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
MAX_IDENTITY_CLAIM_TTL_DAYS = 30
MAX_USERS = policies.MAX_USERS
MIN_PASSWORD_CHARS = policies.MIN_PASSWORD_CHARS


def _bootstrap_link(cockpit_url, code):
    """Keep the one-time fragment on the exact Cockpit application route."""
    return str(cockpit_url).rstrip("/#") + "#bootstrap=" + str(code)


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


def invite_identity(
    user_id, email, display_name="", role="member", ttl_days=DEFAULT_INVITE_TTL_DAYS,
):
    """Invite a member through the sole WorkOS identity path, without a password."""
    uid = check_user_id(user_id)
    normalized = _identity_email(email)
    try:
        role = policies.validate_role(role)
        days = int(ttl_days)
    except (policies.AccountPolicyError, TypeError, ValueError) as error:
        raise UserStoreError(str(error)) from error
    if role != "member":
        raise UserStoreError("owner_role_is_not_delegable")
    if days < 1 or days > MAX_IDENTITY_CLAIM_TTL_DAYS:
        raise UserStoreError("invalid_identity_claim_ttl")
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        if user is not None and user.get("status") == "active":
            return {"ok": False, "error": "already_active"}
        if user is None and len(doc["users"]) >= MAX_USERS:
            return {"ok": False, "error": "too_many_users"}
        now = _now()
        observed = _iso(now)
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
                "created_at": observed,
                "last_login_at": None,
            }
            doc["users"].append(user)
        else:
            user["role"] = role
            if display_name:
                user["display_name"] = str(display_name)[:80]
        connection = current().connection
        assert connection is not None
        conflict = connection.execute(
            "SELECT user_id FROM oc_account_identity_claim "
            "WHERE email=? AND used_at IS NULL", (normalized,),
        ).fetchone()
        if conflict is not None and conflict["user_id"] != uid:
            return {"ok": False, "error": "identity_email_conflict"}
        linked = connection.execute(
            "SELECT user_id FROM oc_account_identity WHERE email=?", (normalized,),
        ).fetchone()
        if linked is not None and linked["user_id"] != uid:
            return {"ok": False, "error": "identity_email_conflict"}
        doc["invites"] = [entry for entry in doc["invites"] if entry.get("user_id") != uid]
        _save(doc)
        connection.execute(
            "DELETE FROM oc_account_identity_claim WHERE user_id=? OR email=?",
            (uid, normalized),
        )
        expires_at = _iso(now + timedelta(days=days))
        connection.execute(
            "INSERT INTO oc_account_identity_claim "
            "(email,user_id,issued_at,expires_at,used_at) VALUES (?,?,?,?,NULL)",
            (normalized, uid, observed, expires_at),
        )
        return {"ok": True, "user": _public(user), "email": normalized,
                "expires_at": expires_at}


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


def _identity_email(value):
    email = str(value or "").strip().lower()
    if (len(email) > 254 or email.count("@") != 1 or email.startswith("@")
            or email.endswith("@") or any(char.isspace() for char in email)):
        raise UserStoreError("invalid_identity_email")
    return email


def _identity_part(value, reason, maximum):
    result = str(value or "").strip()
    if not result or len(result) > maximum or any(ord(char) < 32 for char in result):
        raise UserStoreError(reason)
    return result


def authorize_identity(user_id, email, ttl_days=DEFAULT_INVITE_TTL_DAYS):
    """Pre-authorize one verified email to claim an existing local account.

    WorkOS owns authentication; Account continues to own membership, status,
    roles and permissions.  Matching an arbitrary email is never enough: an
    owner must create this bounded claim first.
    """
    uid = str(user_id or "").strip()
    normalized = _identity_email(email)
    try:
        days = int(ttl_days)
    except (TypeError, ValueError):
        raise UserStoreError("invalid_identity_claim_ttl") from None
    if days < 1 or days > MAX_IDENTITY_CLAIM_TTL_DAYS:
        raise UserStoreError("invalid_identity_claim_ttl")
    with file_lock(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        if user is None:
            return {"ok": False, "error": "not_found"}
        if user.get("status") == "suspended":
            return {"ok": False, "error": "not_active"}
        connection = current().connection
        assert connection is not None
        bound = connection.execute(
            "SELECT user_id FROM oc_account_identity WHERE user_id=?", (uid,),
        ).fetchone()
        if bound is not None:
            return {"ok": False, "error": "identity_already_linked"}
        conflict = connection.execute(
            "SELECT user_id FROM oc_account_identity_claim "
            "WHERE email=? AND used_at IS NULL", (normalized,),
        ).fetchone()
        if conflict is not None and conflict["user_id"] != uid:
            return {"ok": False, "error": "identity_email_conflict"}
        linked = connection.execute(
            "SELECT user_id FROM oc_account_identity WHERE email=?", (normalized,),
        ).fetchone()
        if linked is not None and linked["user_id"] != uid:
            return {"ok": False, "error": "identity_email_conflict"}
        now = _now()
        connection.execute(
            "DELETE FROM oc_account_identity_claim WHERE user_id=? OR email=?",
            (uid, normalized),
        )
        connection.execute(
            "INSERT INTO oc_account_identity_claim "
            "(email,user_id,issued_at,expires_at,used_at) VALUES (?,?,?,?,NULL)",
            (normalized, uid, _iso(now), _iso(now + timedelta(days=days))),
        )
        return {"ok": True, "user": _public(user), "email": normalized,
                "expires_at": _iso(now + timedelta(days=days))}


def authenticate_identity(issuer, subject, email, display_name=""):
    """Authenticate only a linked subject or a pre-authorized email claim."""
    normalized_issuer = _identity_part(issuer, "invalid_identity_issuer", 512).rstrip("/")
    normalized_subject = _identity_part(subject, "invalid_identity_subject", 255)
    normalized_email = _identity_email(email)
    name = str(display_name or "").strip()[:80]
    with file_lock(_lock_path()):
        now = _now()
        observed = _iso(now)
        connection = current().connection
        assert connection is not None
        identity = connection.execute(
            "SELECT user_id,email FROM oc_account_identity "
            "WHERE issuer=? AND subject=?",
            (normalized_issuer, normalized_subject),
        ).fetchone()
        if identity is None:
            claim = connection.execute(
                "SELECT user_id FROM oc_account_identity_claim "
                "WHERE email=? AND used_at IS NULL AND expires_at>?",
                (normalized_email, observed),
            ).fetchone()
            if claim is None:
                return {"ok": False, "error": "identity_not_linked"}
            uid = str(claim["user_id"])
            try:
                connection.execute(
                    "INSERT INTO oc_account_identity "
                    "(issuer,subject,user_id,email,display_name,linked_at,last_login_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (normalized_issuer, normalized_subject, uid, normalized_email,
                     name, observed, observed),
                )
            except sqlite3.IntegrityError:
                return {"ok": False, "error": "identity_conflict"}
            connection.execute(
                "UPDATE oc_account_identity_claim SET used_at=? WHERE email=?",
                (observed, normalized_email),
            )
        else:
            uid = str(identity["user_id"])
            # A provider subject is the durable key. Keep the current verified
            # email as metadata without silently remapping the local account.
            try:
                connection.execute(
                    "UPDATE oc_account_identity SET email=?,display_name=?,last_login_at=? "
                    "WHERE issuer=? AND subject=?",
                    (normalized_email, name, observed, normalized_issuer, normalized_subject),
                )
            except sqlite3.IntegrityError:
                return {"ok": False, "error": "identity_conflict"}
        doc = _load()
        user = _find(doc, uid)
        if user is not None and user.get("status") == "invited":
            user["status"] = "active"
            user["activated_at"] = observed
        if user is None or user.get("status") != "active":
            return {"ok": False, "error": "identity_not_active"}
        user["last_login_at"] = observed
        _save(doc)
        return {"ok": True, "account": _public(user)}


def list_identities(user_id):
    uid = str(user_id or "").strip()
    store = current()
    with store._read() as connection:
        store.require_active(connection)
        rows = connection.execute(
            "SELECT issuer,subject,email,display_name,linked_at,last_login_at "
            "FROM oc_account_identity WHERE user_id=? ORDER BY issuer", (uid,),
        ).fetchall()
    return [dict(row) for row in rows]


def unlink_identity(user_id, issuer):
    uid = str(user_id or "").strip()
    normalized_issuer = _identity_part(issuer, "invalid_identity_issuer", 512).rstrip("/")
    with file_lock(_lock_path()):
        user = _find(_load(), uid)
        if user is None:
            return {"ok": False, "error": "not_found"}
        connection = current().connection
        assert connection is not None
        cursor = connection.execute(
            "DELETE FROM oc_account_identity WHERE user_id=? AND issuer=?",
            (uid, normalized_issuer),
        )
        if cursor.rowcount != 1:
            return {"ok": False, "error": "identity_not_found"}
        return {"ok": True, "user": _public(user)}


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
        connection = current().connection
        assert connection is not None
        connection.execute(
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


def bootstrap_identity_owner(
    user_id, email, display_name="", ttl_days=DEFAULT_INVITE_TTL_DAYS,
):
    """Private install-time bootstrap for the passwordless first Owner."""
    uid = check_user_id(user_id)
    normalized = _identity_email(email)
    try:
        days = int(ttl_days)
    except (TypeError, ValueError):
        raise UserStoreError("invalid_identity_claim_ttl") from None
    if days < 1 or days > MAX_IDENTITY_CLAIM_TTL_DAYS:
        raise UserStoreError("invalid_identity_claim_ttl")
    with file_lock(_lock_path()):
        doc = _load()
        if doc["users"]:
            return {"ok": False, "error": "bootstrap_closed"}
        now = _now()
        observed = _iso(now)
        user = {
            "id": uid,
            "display_name": str(display_name or uid)[:80],
            "role": "owner",
            "status": "active",
            "password": None,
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
        expires_at = _iso(now + timedelta(days=days))
        connection = current().connection
        assert connection is not None
        connection.execute(
            "INSERT INTO oc_account_identity_claim "
            "(email,user_id,issued_at,expires_at,used_at) VALUES (?,?,?,?,NULL)",
            (normalized, uid, observed, expires_at),
        )
        return {"ok": True, "user": _public(user), "email": normalized,
                "expires_at": expires_at}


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
    ap.add_argument(
        '--storage-root',
        help='已激活的 OC 实例存储根；默认使用 OC_STORAGE_ROOT',
    )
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

    identity_bootstrap = sub.add_parser(
        "bootstrap-identity", help="建立首个 passwordless Owner 并预授权邮箱",
    )
    identity_bootstrap.add_argument("id")
    identity_bootstrap.add_argument("--email", required=True)
    identity_bootstrap.add_argument("--name", default="")
    identity_bootstrap.add_argument("--ttl-days", type=int, default=DEFAULT_INVITE_TTL_DAYS)

    identity_authorize = sub.add_parser(
        "identity-authorize", help="为现有本地账号预授权一个 WorkOS 邮箱",
    )
    identity_authorize.add_argument("id")
    identity_authorize.add_argument("--email", required=True)
    identity_authorize.add_argument("--ttl-days", type=int, default=DEFAULT_INVITE_TTL_DAYS)

    identity_invite = sub.add_parser(
        "identity-invite", help="邀请 passwordless 成员并预授权邮箱",
    )
    identity_invite.add_argument("id")
    identity_invite.add_argument("--email", required=True)
    identity_invite.add_argument("--name", default="")
    identity_invite.add_argument("--ttl-days", type=int, default=DEFAULT_INVITE_TTL_DAYS)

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
    storage_root = args.storage_root or os.environ.get("OC_STORAGE_ROOT")
    _, runtime = configure_storage(path=args.database, storage_root=storage_root)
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
                print("  " + _bootstrap_link(args.cockpit_url, out["code"]))
                print("链接 %d 分钟后过期；首个账号建立后入口永久关闭。" % args.ttl_minutes)
                return 0
        elif args.cmd == "invite":
            out = invite(args.id, args.name, args.role, args.ttl_days)
            if out.get("ok"):
                print("邀请码(仅此一次可见,请带外发给对方):")
                print("  " + out["code"])
                print("对方打开座舱 → 用邀请码激活 → 自设密码。%d 天后过期。" % args.ttl_days)
                return 0
        elif args.cmd == "bootstrap-identity":
            out = bootstrap_identity_owner(
                args.id, args.email, args.name, args.ttl_days,
            )
        elif args.cmd == "identity-authorize":
            out = authorize_identity(args.id, args.email, args.ttl_days)
        elif args.cmd == "identity-invite":
            out = invite_identity(
                args.id, args.email, args.name, "member", args.ttl_days,
            )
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
