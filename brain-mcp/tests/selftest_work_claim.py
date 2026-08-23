"""Test work lease concurrent acquire, crash recovery, and late completion rejection.

Verifies: (3) concurrent acquire yields exactly one winner;
(4) expired lease can be reclaimed; late complete is rejected;
(8) presentation and authority layers use same table (single source of truth).
"""
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

from oc_app.domains.work_execution.infrastructure import lease as L  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


H1 = {"user": "u1", "hand": "cc-a"}
H2 = {"user": "u1", "hand": "cc-b"}      # Same user, different hand
H3 = {"user": "u2", "hand": "cc-a"}      # Different user, same hand name


def main():
    tmp = tempfile.mkdtemp(prefix="oc-claim-")
    os.environ["OC_LEASE_DB"] = os.path.join(tmp, "oc.db")

    # Test 3: Concurrent acquire yields exactly one winner (not sequential).
    # Use threads + barrier to verify BEGIN IMMEDIATE locking semantics.
    winners, lock, barrier = [], threading.Lock(), threading.Barrier(8)

    def race(i):
        barrier.wait()
        r = L.acquire("b1", "card-1", {"user": "u%d" % i, "hand": "h%d" % i}, run_id=i)
        if r.get("ok"):
            with lock:
                winners.append(i)

    threads = [threading.Thread(target=race, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    check("[3] 8 只手并发领同一张卡 → 恰好 1 只拿到", len(winners) == 1, "winners=%s" % winners)

    won = winners[0] if winners else None
    holder_won = {"user": "u%d" % won, "hand": "h%d" % won}
    check("[3] 赢家能通过写闸", L.verify("b1", "card-1", holder_won, won).get("ok"))
    loser = next(i for i in range(8) if i != won)
    v = L.verify("b1", "card-1", {"user": "u%d" % loser, "hand": "h%d" % loser}, loser)
    check("[3] 输家过不了写闸(拿不到租约就不许写)", not v.get("ok"), v.get("reason"))

    # ── 同一个人的两台机器算不同 holder;两个人机器同名也算不同 holder ────────
    L.release("b2", "card-2")
    check("[身份] H1 领到", L.acquire("b2", "card-2", H1, run_id=1).get("ok"))
    check("[身份] 同一个人的第二台机器领不到(user/hand 才是键)",
          not L.acquire("b2", "card-2", H2, run_id=2).get("ok"))
    check("[身份] 另一个人的同名机器也领不到(不能只用 hand 判)",
          not L.acquire("b2", "card-2", H3, run_id=3).get("ok"))

    # ── 4:崩溃 → TTL 过期 → 别人 reclaim → 迟到的 complete 被拒 ──────────────
    # 用 TTL=0 模拟"租约已过期",不用 sleep 45 分钟。
    ttl_backup = L.TTL
    L.release("b3", "card-3")
    try:
        L.TTL = 0                                  # 手1 的租约写下去就是过期的
        a1 = L.acquire("b3", "card-3", H1, run_id=101)
        check("[4] 手1 领到(run 101)", a1.get("ok"))
        # 手1 在这里崩溃:既不 release,也不再续租。
    finally:
        L.TTL = ttl_backup                          # ★ 手2 必须拿到一条**鲜活**租约
    a2 = L.acquire("b3", "card-3", H2, run_id=202)
    check("[4] 租约过期后 手2 可以 reclaim", a2.get("ok"), a2.get("reason"))

    late = L.verify("b3", "card-3", H1, 101)
    # 这里要的拒绝理由必须是"**别人持有**",而不是"已过期" —— 两者都会拒,但只有前者
    # 证明了 reclaim 之后的接管是生效的。若断言只写 `not ok`,TTL 忘了恢复也会绿。
    check("[4] ★ 手1 迟到的 complete 被拒,且理由是**手2 持有**(不是'已过期')",
          not late.get("ok") and "持有" in str(late.get("reason")), late.get("reason"))
    check("[4] 手2 拿着鲜活租约,写闸放行", L.verify("b3", "card-3", H2, 202).get("ok"))

    # ── 同一 holder 换 run:算续租,但旧 run 立即失效 ──────────────────────────
    L.release("b4", "card-4")
    L.acquire("b4", "card-4", H1, run_id=1)
    r2 = L.acquire("b4", "card-4", H1, run_id=2)
    check("[续租] 同一 holder 起新 run → 续租成功", r2.get("ok") and r2.get("reason") == "renewed")
    check("[续租] ★ 旧 run 立即失效(崩溃重连后旧 run 的迟到写必须被拒)",
          not L.verify("b4", "card-4", H1, 1).get("ok"))
    check("[续租] 新 run 可写", L.verify("b4", "card-4", H1, 2).get("ok"))

    # ── 显式 heartbeat:只有同 holder + 同 run 才能延长 ─────────────────────
    before_renew = L.held_by("b4", "card-4")
    renewed = L.renew("b4", "card-4", H1, 2)
    check("[续租] work_renew 同 holder + 同 run 成功",
          renewed.get("ok") and renewed.get("reason") == "renewed", renewed)
    check("[续租] 别的 holder 不能续", not L.renew("b4", "card-4", H2, 2).get("ok"))
    check("[续租] 旧 run 不能续", not L.renew("b4", "card-4", H1, 1).get("ok"))
    after_renew = L.held_by("b4", "card-4")
    check("[续租] heartbeat 保持/延长倒计时",
          before_renew and after_renew
          and after_renew["expires_in_s"] >= before_renew["expires_in_s"])

    # ── verify 只读、不续租 ─────────────────────────────────────────────────
    # 否则一只挂死的手靠反复 verify 就能把租约永久续下去,别的手永远接不了管。
    before = L.held_by("b4", "card-4")
    for _ in range(3):
        L.verify("b4", "card-4", H1, 2)
    after = L.held_by("b4", "card-4")
    check("[写闸] verify 不续租(挂死的手不能靠重试永久占住)",
          before and after and after["expires_in_s"] <= before["expires_in_s"])

    # ── held_by:座舱要的 holder + 倒计时(Backlog 没有 lease 概念,只能由这里出)──
    h = L.held_by("b4", "card-4")
    check("[投影] held_by 给出 holder / run_id / 倒计时",
          h and h["holder"] == "u1/cc-a" and str(h["run_id"]) == "2" and h["expires_in_s"] > 0, h)
    check("[投影] 无租约 → None", L.held_by("b4", "card-nonexistent") is None)

    # ── 过期判据走 expires_at:改 TTL 不追溯改已有租约(S3-2 顺修)──────────────
    L.release("b5", "card-5")
    L.acquire("b5", "card-5", H1, run_id=1)          # 以当前 TTL 钉住 expires_at
    try:
        L.TTL = 0                                     # 事后把 TTL 改成 0
        check("[过期] 已有租约按写入时钉住的 expires_at 判,不被新 TTL 追溯作废",
              L.verify("b5", "card-5", H1, 1).get("ok"))
    finally:
        L.TTL = ttl_backup

    # ── fail-closed:租约层不可用 → 既领不到也写不了 ─────────────────────────
    bad = os.environ["OC_LEASE_DB"]
    try:
        os.environ["OC_LEASE_DB"] = "/proc/nonexistent-dir/oc.db"   # 必然打不开
        check("[fail-closed] 租约层不可用 → acquire 拒绝(不是放行)",
              not L.acquire("bx", "cx", H1, run_id=1).get("ok"))
        check("[fail-closed] 租约层不可用 → verify 拒绝(不是放行)",
              not L.verify("bx", "cx", H1, 1).get("ok"))
    finally:
        os.environ["OC_LEASE_DB"] = bad

    # ── 8:呈现层与权威层共用同一张表,不是第二条路径 ─────────────────────────
    L.release("b6", "card-6")
    L.acquire("b6", "card-6", H1, run_id=7)
    fresh, leased = L.split_and_acquire("b6", [{"id": "card-6"}], holder=H2)
    check("[8] 权威层领走的卡,呈现层对别的手显示 leased(同一张表,无第二条路径)",
          not fresh and len(leased) == 1, "fresh=%s leased=%s" % (len(fresh), len(leased)))
    fresh_self, _ = L.split_and_acquire("b6", [{"id": "card-6"}], holder=H1)
    check("[8] 自己的卡在呈现层仍是 fresh(续租语义一致)", len(fresh_self) == 1)
    prioritized = L.prioritize_owned_multi(
        [{"id": "new-card", "board": "b6"}, {"id": "card-6", "board": "b6"}],
        holder=H1)
    check("[恢复] 容量截断前自有鲜活租约排在新卡前",
          [card["id"] for card in prioritized] == ["card-6", "new-card"], prioritized)
    other_order = L.prioritize_owned_multi(
        [{"id": "new-card", "board": "b6"}, {"id": "card-6", "board": "b6"}],
        holder=H2)
    check("[恢复] 别的 Runner 不能借此改变队列顺序",
          [card["id"] for card in other_order] == ["new-card", "card-6"], other_order)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ S1:权威 claim 语义正确 —— 并发唯一、崩溃可 reclaim、迟到被拒、"
          "verify 只读、fail-closed、呈现层与权威层同源。")


if __name__ == "__main__":
    main()
