"""brain-mcp · tenancy/users_store — 平台级用户表(单租户多成员的账号权威)。

设计见 `docs/briefs/user-dimension-account-and-onboarding-spec-and-plan.md` §2.1 / §6.1,
实施见 `docs/briefs/user-dimension-implementation-plan.md` §2。

## 落点必须在任何用户家之外

真相源 `$HERMES_HOME/_platform/users.json`。**它是 `users/<id>/` 的兄弟,不是子孙** ——
用户表若落在某个用户家里,那个用户就结构性地能改别人的账号(包括把自己提成 owner)。
平台层与用户层是上下级,不是平级。`_assert_outside_user_homes()` 把这条钉成断言,
免得日后有人"顺手"把它挪进 home 里。

## 只存 hash,不存明文

- 密码 → `tenancy/password.py`(scrypt,带盐带参数);
- 邀请码 → 只落 sha256。**明文只在 `invite()` 的返回值里出现这一次**,
  之后不可复现 —— 与 `kernel/boundary/admission.py::generate()` 同一条纪律。

## id 的形状比 `PRINCIPAL_ID` 更窄(刻意)

`^[a-z][a-z0-9-]{1,31}$`。`cockpit/panel/src/principal.ts` 的 `PRINCIPAL_ID` 允许大写与点,
两个都是**目录名**的坑(W6 之后 id 就是目录名):
  · 大写 —— Windows/macOS 大小写不敏感,`Carter` 与 `carter` 是同一个目录;
  · 点   —— 让 `.` 与 `..` 成为合法 id。
另加保留字表:`_platform` 撞名 = 用户家把平台表盖掉。

## 授权项目**不在这里**

在 project 声明层的 `members:`(见实施计划 W5)。存在这里就是第二份真相,必然漂移。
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

# 首字母、尾字母数字、中间可带连字符;2–32 字符。
# **必须以字母数字结尾**这条与全仓 slug 约定一致(见 `project/core/project.schema.json`
# 的 `^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$`)—— 否则 `carter-` 与 `carter`
# 会成为两个肉眼难分的身份,而它们最终是两个目录名。
USER_ID = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")

# 保留字。`_platform` 是硬的(见 docstring);其余是防"看起来像系统身份"的 id
# 出现在审计行里造成误读。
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


# ── 落点 ────────────────────────────────────────────────────────────────────
def root():
    """Platform authority container from Storage, or the pre-cutover root."""
    if storage_port is not None and storage_port.configured():
        return storage_port.container("platform.users")
    override = os.environ.get("OC_PLATFORM_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    home = os.environ.get("HERMES_HOME")
    if not home:
        # brain-mcp/tenancy → brain-mcp → repo
        repo = os.path.dirname(os.path.dirname(_HERE))
        home = os.path.join(repo, "hermes-home")
    return os.path.join(os.path.abspath(os.path.expanduser(home)), PLATFORM_DIR)


def path():
    if storage_port is not None and storage_port.configured():
        return storage_port.location("platform.users")
    return os.path.join(root(), USERS_FILE)


def _lock_path():
    return os.path.join(root(), ".lock")


def _assert_outside_user_homes(target=None):
    """平台表**不得**落在 `.../users/<id>/...` 之下。见模块 docstring。

    这是一条结构性断言,不是风格检查:破了它 = 某个用户能改别人的账号。
    """
    parts = os.path.abspath(target or root()).replace("\\", "/").split("/")
    if "users" in parts[:-1]:
        idx = parts.index("users")
        # `.../users/<something>/...` = 落进了某个用户家
        if len(parts) > idx + 1:
            raise UserStoreError(
                "平台用户表不得落在用户家之下(%s);它必须是 users/ 的兄弟" % target or root())
    return True


# ── 读写 ────────────────────────────────────────────────────────────────────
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


# ── 投影(出去的东西恒不含秘密)────────────────────────────────────────────
_SECRET_KEYS = ("password",)


def _public(user):
    return {k: v for k, v in user.items() if k not in _SECRET_KEYS}


# ── 校验 ────────────────────────────────────────────────────────────────────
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


# ── 动作 ────────────────────────────────────────────────────────────────────
def invite(user_id, display_name="", role="member", ttl_days=DEFAULT_INVITE_TTL_DAYS):
    """开一个账号并产出**一次性邀请码**。明文只在返回值里出现这一次。

    · 用户不存在 → 建成 `invited`;
    · 已是 `invited` → 换一张新码(重发场景),旧码立即作废;
    · 已是 `active` → 拒绝(要重置密码是另一件事,不该复用开户口)。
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
        # 旧码作废:同一 user 只留最新一张。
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
    """用邀请码激活并设密码。

    ★ 错码 / 过期 / 已用过 → **同一个** `invalid_invite`。区分了就是白送一个
    "这张码存在但过期了"的 oracle,而邀请码是带外传递的、本就可能被转发。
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
                break                                   # 已用过
            expires = _parse_iso(entry.get("expires_at"))
            if expires is None or expires < now:
                break                                   # 过期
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
    """用户名 + 密码 → 用户投影,失败 None。

    ★ **两项都比完再合并**,不 `&&` 短路 —— 短路会让"用户名对不对"从耗时上可测。
    用户不存在时也走一次真实的 scrypt(拿一份假记录),让耗时不区分两种失败。
    """
    uid = str(user_id or "").strip()
    doc = _load()
    user = _find(doc, uid)

    if user is None or user.get("status") != "active" or not user.get("password"):
        # 时序等价:仍然做一次同参数的派生,避免"用户不存在"秒回。
        PW.verify_password(str(plain or ""), _DUMMY_RECORD)
        return None
    if not PW.verify_password(plain, user["password"]):
        return None
    return _public(user)


def touch_login(user_id):
    """记一次成功登录的时间。失败静默 —— 它是可观测性,不该带停登录。"""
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
            # 最后一个 active owner 不许停用 —— 那会把所有人锁在门外,且没有恢复入口。
            return {"ok": False, "error": "last_owner"}
        user["status"] = status
        if status == "suspended":
            user["session_epoch"] = int(user.get("session_epoch", 1)) + 1
        _save(doc)
        return {"ok": True, "user": _public(user)}


def revoke_sessions(user_id):
    """踢人 —— epoch+1,该用户所有会话立即失效,**别人不受影响**。

    会话本身仍是零状态的(签名里带 epoch),所以这里不需要任何会话表。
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
    """Bootstrap:确保存在一个 active owner。幂等。

    给部署用 —— 第一个账号没法靠邀请产生(没人能发邀请)。
    已存在同 id 的 active 用户 → 只补 role,不动密码。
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


# 时序等价用的假记录(模块级常量:每次现算会引入额外耗时差)。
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


# ── CLI —— owner 的开户入口(私域面)────────────────────────────────────────
#
# 为什么开户是命令行/私域座舱而不是公网座舱页面:见 `kernel/boundary/persona.py` 里
# `USER_ADMIN` 上方那段。一句话:panel 被攻陷时能伪造会话(可整改),
# 但不该能**开账号**(持久化,且对私域面同样有效)。
def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="OC 平台用户表(owner 私域面)")
    ap.add_argument("--path", default=None, help="覆盖平台目录(默认由 Storage/legacy adapter 解析)")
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
