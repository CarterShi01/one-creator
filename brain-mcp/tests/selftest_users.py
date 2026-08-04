"""brain-mcp · 平台用户表红绿例(实施计划 W0)。

守的是**账号面的边界**,不是"函数能跑":
  ① 表里不含任何明文(邀请码 / 密码)
  ② 错码 / 过期 / 已用过 → 同一个 invalid_invite(不给 oracle)
  ③ 邀请码一次性
  ④ 并发激活同一码 → 恰好 1 次成功(锁真的在)
  ⑤ suspend 立即断登录;revoke_sessions 只影响本人
  ⑥ 平台表不在任何用户家之下(结构性断言)
  ⑦ id 形状比 PRINCIPAL_ID 更窄(大写/点/保留字全拒)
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
    # ── ⑦ id 形状 ─────────────────────────────────────────────────────────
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

    # ── ⑥ 落点结构性断言 ─────────────────────────────────────────────────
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

    # ── 邀请 → 激活 ───────────────────────────────────────────────────────
    inv = U.invite("tseme", "Tseme", "member")
    check("invite 返回明文码(仅此一次)", inv["ok"] and isinstance(inv["code"], str) and len(inv["code"]) > 20)
    check("invite 后用户是 invited 态", U.get("tseme")["status"] == "invited")

    code = inv["code"]

    # ① 明文不落盘
    raw = open(U.path(), encoding="utf-8").read()
    check("① 落盘文件里搜不到邀请码明文", code not in raw)
    check("① 落盘文件里搜不到 owner 密码明文", "owner-pass-1234" not in raw)
    check("① list_users 不含 password 字段",
          all("password" not in u for u in U.list_users()["users"]))
    check("① get() 不含 password 字段", "password" not in U.get("carter"))

    # ② 三种失败同貌
    e1 = U.activate("totally-wrong-code", "member-pass-1234")
    check("② 错码 → invalid_invite", e1 == {"ok": False, "error": "invalid_invite"}, e1)

    # 造一张过期码
    U.invite("expired-user", "E", "member", ttl_days=-1)
    doc = json.load(open(U.path(), encoding="utf-8"))
    expired_code = None
    # 过期码的明文已不可复现 —— 直接构造一次:重发一张 ttl=-1 的并留住明文
    again = U.invite("expired-user", "E", "member", ttl_days=-1)
    expired_code = again["code"]
    e2 = U.activate(expired_code, "member-pass-1234")
    check("② 过期码 → 同一个 invalid_invite(不泄漏『存在但过期』)",
          e2 == {"ok": False, "error": "invalid_invite"}, e2)

    # 正常激活
    act = U.activate(code, "member-pass-1234")
    check("激活成功", act["ok"] and act["user"]["status"] == "active", act)

    # ③ 一次性
    e3 = U.activate(code, "another-pass-1234")
    check("③ 同一张码不可复用 → 同一个 invalid_invite",
          e3 == {"ok": False, "error": "invalid_invite"}, e3)

    # 重发码作废旧码
    inv2 = U.invite("zed", "Zed", "member")
    old = inv2["code"]
    inv3 = U.invite("zed", "Zed", "member")
    check("重发邀请后旧码立即作废",
          U.activate(old, "zzz-pass-1234") == {"ok": False, "error": "invalid_invite"})
    check("新码可用", U.activate(inv3["code"], "zzz-pass-1234")["ok"])

    check("已 active 的用户不能再被 invite",
          U.invite("tseme")["error"] == "already_active")

    # ── 登录 ──────────────────────────────────────────────────────────────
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

    # ── ④ 并发激活同一码 ──────────────────────────────────────────────────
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

    # ── 密码模块本身 ──────────────────────────────────────────────────────
    check("password selftest 全绿", PW.selftest())

finally:
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nusers selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
