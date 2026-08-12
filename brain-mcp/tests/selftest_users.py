"""brain-mcp · pass/fail cases for the platform user table.

Guards the boundaries of the account surface, not just "the functions run without
crashing":
  1. The table never contains any plaintext (invite codes / passwords).
  2. A wrong code, an expired code, and an already-used code all return the identical
     invalid_invite (never an oracle that distinguishes them).
  3. Invite codes are one-time use.
  4. Concurrently activating the same code succeeds exactly once (the lock is real).
  5. Suspend immediately cuts off login; revoke_sessions only affects that one user.
  6. The platform table is never nested under any user's own home directory (a
     structural assertion).
  7. The id shape is stricter than PRINCIPAL_ID's (uppercase letters, dots, and reserved
     words are all rejected).
"""
import json
import os
import shutil
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_TMP = tempfile.mkdtemp(prefix="oc-users-selftest-")
os.environ["OC_PLATFORM_ROOT"] = _TMP

import users_store as U  # noqa: E402
import password as PW  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


try:
    # -- 7. id shape ------------------------------------------------------------------
    for bad, why in [("Carter", "大写(大小写不敏感文件系统会撞目录)"),
                     ("a.b", "点(. 与 .. 会成为合法 id)"),
                     ("1abc", "数字开头"),
                     ("a", "太短"),
                     ("x" * 33, "太长"),
                     ("with_underscore", "下划线不在闭集"),
                     ("_platform", "保留字(会把平台表盖掉)"),
                     ("admin", "保留字")]:
        try:
            U.check_user_id(bad)
            ok = False
        except U.UserStoreError:
            ok = True
        check(f"id 拒绝 {bad!r} — {why}", ok)
    check("id 接受 carter", U.check_user_id("carter") == "carter")
    check("id 接受带连字符 li-hua", U.check_user_id("li-hua") == "li-hua")

    # -- 6. structural assertion on where the table lives ------------------------------
    check("平台表落点在配置的根下", os.path.abspath(U.root()) == os.path.abspath(_TMP))
    bad_root = os.path.join(_TMP, "users", "carter", "_platform")
    try:
        U._assert_outside_user_homes(bad_root)
        outside_ok = False
    except U.UserStoreError:
        outside_ok = True
    check("平台表落在 users/<id>/ 之下 → 硬拒(否则该用户能改别人账号)", outside_ok)

    # ── bootstrap owner ──────────────────────────────────────────────────
    boot = U.ensure_owner("carter", "Carter Shi", "owner-pass-1234")
    check("bootstrap 建出 active owner",
          boot["ok"] and boot["user"]["role"] == "owner" and boot["user"]["status"] == "active")
    check("ensure_owner 幂等", U.ensure_owner("carter", "Carter Shi")["ok"])
    check("owners() 列出 carter", U.owners() == ["carter"])

    # -- invite -> activation ------------------------------------------------------
    inv = U.invite("tseme", "Tseme", "member")
    check("invite 返回明文码(仅此一次)", inv["ok"] and isinstance(inv["code"], str) and len(inv["code"]) > 20)
    check("invite 后用户是 invited 态", U.get("tseme")["status"] == "invited")

    code = inv["code"]

    # 1. no plaintext ever hits disk
    raw = open(U.path(), encoding="utf-8").read()
    check("① 落盘文件里搜不到邀请码明文", code not in raw)
    check("① 落盘文件里搜不到 owner 密码明文", "owner-pass-1234" not in raw)
    check("① list_users 不含 password 字段",
          all("password" not in u for u in U.list_users()["users"]))
    check("① get() 不含 password 字段", "password" not in U.get("carter"))

    # 2. three failure modes look identical
    e1 = U.activate("totally-wrong-code", "member-pass-1234")
    check("② 错码 → invalid_invite", e1 == {"ok": False, "error": "invalid_invite"}, e1)

    # manufacture an expired code
    U.invite("expired-user", "E", "member", ttl_days=-1)
    doc = json.load(open(U.path(), encoding="utf-8"))
    expired_code = None
    # the plaintext of an expired code can no longer be reproduced -- construct
    # one directly instead: reissue a code with ttl=-1 and keep its plaintext
    again = U.invite("expired-user", "E", "member", ttl_days=-1)
    expired_code = again["code"]
    e2 = U.activate(expired_code, "member-pass-1234")
    check("② 过期码 → 同一个 invalid_invite(不泄漏『存在但过期』)",
          e2 == {"ok": False, "error": "invalid_invite"}, e2)

    # a normal activation
    act = U.activate(code, "member-pass-1234")
    check("激活成功", act["ok"] and act["user"]["status"] == "active", act)

    # 3. one-time use
    e3 = U.activate(code, "another-pass-1234")
    check("③ 同一张码不可复用 → 同一个 invalid_invite",
          e3 == {"ok": False, "error": "invalid_invite"}, e3)

    # reissuing a code invalidates the old one
    inv2 = U.invite("zed", "Zed", "member")
    old = inv2["code"]
    inv3 = U.invite("zed", "Zed", "member")
    check("重发邀请后旧码立即作废",
          U.activate(old, "zzz-pass-1234") == {"ok": False, "error": "invalid_invite"})
    check("新码可用", U.activate(inv3["code"], "zzz-pass-1234")["ok"])

    check("已 active 的用户不能再被 invite",
          U.invite("tseme")["error"] == "already_active")

    # -- login ------------------------------------------------------------------------
    check("正确密码可认证", U.authenticate("tseme", "member-pass-1234") is not None)
    check("错误密码不可认证", U.authenticate("tseme", "wrong") is None)
    check("不存在的用户返回 None(且走了等价耗时路径)",
          U.authenticate("no-such-user", "whatever") is None)
    check("invited 未激活的用户不可认证", U.authenticate("expired-user", "x") is None)
    check("认证返回的投影不含 password",
          "password" not in (U.authenticate("tseme", "member-pass-1234") or {}))

    # ── ⑤ suspend / revoke ────────────────────────────────────────────────
    before = U.session_epoch("tseme")
    rev = U.revoke_sessions("tseme")
    check("⑤ revoke_sessions 使 epoch +1",
          rev["ok"] and U.session_epoch("tseme") == before + 1)
    check("⑤ 踢人不影响别人的 epoch", U.session_epoch("carter") == 1)

    U.set_status("tseme", "suspended")
    check("⑤ suspend 后立即断登录", U.authenticate("tseme", "member-pass-1234") is None)
    check("⑤ suspend 也顶了 epoch", U.session_epoch("tseme") == before + 2)

    check("最后一个 active owner 不许停用(否则全员锁在门外)",
          U.set_status("carter", "suspended")["error"] == "last_owner")

    # -- 4. concurrently activating the same code -------------------------------------
    race = U.invite("racer", "Racer", "member")
    results = []
    barrier = threading.Barrier(8)

    def worker():
        barrier.wait()
        results.append(U.activate(race["code"], "race-pass-1234"))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wins = [r for r in results if r.get("ok")]
    check("④ 8 线程并发激活同一码 → 恰好 1 次成功", len(wins) == 1, [r.get("error") for r in results])
    check("④ 其余 7 次都是 invalid_invite",
          all(r.get("error") == "invalid_invite" for r in results if not r.get("ok")))

    # -- the password module itself -----------------------------------------------------
    check("password selftest 全绿", PW.selftest())

finally:
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nusers selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
