"""brain-mcp - tenancy/users_store: the platform-level user table, the
account authority for a single-tenant, multi-member deployment.

## Must live outside every user's own home directory

Source of truth: a platform-namespaced JSON file, a sibling of the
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
import re
import secrets
import sys
import tempfile
from datetime import datetime, timedelta, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import oc_filelock  # noqa: E402
import password as PW  # noqa: E402

try:  # Direct CLI execution remains available before brain-mcp bootstrap.
    import storage_port  # noqa: E402
except ImportError:  # pragma: no cover - exercised only by standalone legacy CLI use.
    storage_port = None

SCHEMA_VERSION = 1
USERS_FILE = "users.json"
PLATFORM_DIR = "_platform"

# alphanumeric at both ends, hyphens allowed in the middle, 2 to 32
# characters. Requiring an alphanumeric ending matches the same slug
# convention used repo-wide — otherwise a trailing-hyphen variant and
# its bare form become two visually near-identical identities, and both
# end up as separate directory names
USER_ID = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")

# reserved words. The platform namespace name is a hard constraint per
# the module docstring above; the rest exist to prevent an id that
# looks like a system identity from causing misreadings in an audit log
RESERVED = frozenset({
    "_platform", "platform", "admin", "system", "root", "oc", "hermes",
    "founder", "anonymous", "public", "users", "all", "none", "null",
})

ROLES = frozenset({"owner", "member"})
STATUSES = frozenset({"invited", "active", "suspended"})

DEFAULT_INVITE_TTL_DAYS = 7
MAX_USERS = 200
MIN_PASSWORD_CHARS = 8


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
    """Platform authority container from Storage; override is test-only."""
    if storage_port is not None and storage_port.configured():
        return storage_port.container("platform.users")
    override = os.environ.get("OC_PLATFORM_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    raise UserStoreError(
        "Storage port is not configured; set OC_PLATFORM_ROOT only for an isolated test")


def path():
    if storage_port is not None and storage_port.configured():
        return storage_port.location("platform.users")
    return os.path.join(root(), USERS_FILE)


def _lock_path():
    return os.path.join(root(), ".lock")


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
    _assert_outside_user_homes()
    try:
        with open(path(), encoding="utf-8") as stream:
            doc = json.load(stream)
    except (OSError, ValueError):
        return _empty()
    if not isinstance(doc, dict):
        return _empty()
    doc.setdefault("schema_version", SCHEMA_VERSION)
    if not isinstance(doc.get("users"), list):
        doc["users"] = []
    if not isinstance(doc.get("invites"), list):
        doc["invites"] = []
    return doc


def _save(doc):
    _assert_outside_user_homes()
    directory = root()
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".users-", suffix=".json", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(doc, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path())
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _find(doc, user_id):
    for user in doc["users"]:
        if user.get("id") == user_id:
            return user
    return None


# projection — whatever goes out never carries a secret
_SECRET_KEYS = ("password",)


def _public(user):
    return {k: v for k, v in user.items() if k not in _SECRET_KEYS}


# validation
def check_user_id(value):
    text = str(value or "").strip()
    if not USER_ID.match(text):
        raise UserStoreError(
            "user id 必须匹配 ^[a-z][a-z0-9-]{1,31}$(小写字母开头,只含小写字母/数字/连字符)")
    if text in RESERVED:
        raise UserStoreError("user id 是保留字:%s" % text)
    return text


def check_password(value):
    text = str(value or "")
    if len(text) < MIN_PASSWORD_CHARS:
        raise UserStoreError("密码至少 %d 位" % MIN_PASSWORD_CHARS)
    return text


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
    if role not in ROLES:
        raise UserStoreError("role 只能是 owner / member")
    with oc_filelock.exclusive(_lock_path()):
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
    with oc_filelock.exclusive(_lock_path()):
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
        with oc_filelock.exclusive(_lock_path()):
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


def set_status(user_id, status):
    if status not in STATUSES:
        raise UserStoreError("status 只能是 invited / active / suspended")
    uid = str(user_id or "").strip()
    with oc_filelock.exclusive(_lock_path()):
        doc = _load()
        user = _find(doc, uid)
        if user is None:
            return {"ok": False, "error": "not_found"}
        if status == "suspended" and user.get("role") == "owner" \
                and len([u for u in doc["users"]
                         if u.get("role") == "owner" and u.get("status") == "active"]) <= 1:
            # the last active owner can never be deactivated — that
            # would lock everyone out with no recovery path left
            return {"ok": False, "error": "last_owner"}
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
    with oc_filelock.exclusive(_lock_path()):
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


def ensure_owner(user_id, display_name="", plain=None):
    """Bootstrap: ensures an active owner exists. Idempotent.

    For deployment use — the very first account can't be produced by an
    invite, since there's nobody yet to send one. If an active user
    already exists with the same id, only the role is filled in; the
    password is left untouched.
    """
    uid = check_user_id(user_id)
    with oc_filelock.exclusive(_lock_path()):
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
    ap.add_argument("--path", default=None, help="显式管理员/测试目录；生产默认由 Storage Catalog 解析")
    sub = ap.add_subparsers(dest="cmd")

    b = sub.add_parser("bootstrap", help="建第一个 owner(没人能给自己发邀请)")
    b.add_argument("id")
    b.add_argument("--password", required=True)
    b.add_argument("--name", default="")

    i = sub.add_parser("invite", help="开账号并产出一次性邀请码")
    i.add_argument("id")
    i.add_argument("--name", default="")
    i.add_argument("--role", default="member", choices=sorted(ROLES))
    i.add_argument("--ttl-days", type=int, default=DEFAULT_INVITE_TTL_DAYS)

    sub.add_parser("list")
    for name in ("suspend", "resume", "kick"):
        p = sub.add_parser(name)
        p.add_argument("id")

    args = ap.parse_args(argv)
    if args.path:
        os.environ["OC_PLATFORM_ROOT"] = args.path

    try:
        if args.cmd == "bootstrap":
            out = ensure_owner(args.id, args.name, args.password)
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
