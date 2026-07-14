"""work_lease — work_next 的乐观领取租约(F2 修复,2026-07-14 Mode B 实测:两手并发
work_next 各自把同批卡完整重做一遍——数据层有 run-id 守卫不会脏,但执行层算力全浪费)。

机制:work_next 首次把某卡端给一只手时对该卡记一条租约(文件级,flock 原子);租约
有效期内(默认 45min,OC_WORK_LEASE_SECS 覆盖)其他 work_next 调用者看到它在
`leased`(已被别手领取中)而非 `awaiting` —— 第二只手当场知道"有人在做",不再重复劳动。

设计边界(有意为之):
- 这是**建议性乐观锁**,不是强一致 claim——bridge 仍是 run 的唯一持有者(ADR 0010 不动);
  租约只影响 work_next 的**呈现**,不写 board、不碰原生状态机。
- 租约无持有者身份(手侧无稳定 identity):同一只手断线重连后自己的卡也会显示 leased,
  响应里带 task_id/run_id,接续自己的活照常 work_signal——leased ≠ 禁止,是"先想想是不是你的"。
- TTL 过期自动回到 awaiting(手挂了不永久卡死);work_signal 任何终态即时释放。
- 存储:$HERMES_HOME/projects/<board>/work-leases.json,thin/座舱两进程共享同一文件
  (都挂 hermes-home),flock 防交错写。
"""
import fcntl
import json
import os
import time

TTL = int(os.environ.get("OC_WORK_LEASE_SECS", "2700"))   # 45min:S2 实测单卡执行 9min+,留裕量


def _path(board):
    home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    d = os.path.join(home, "projects", str(board))
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "work-leases.json")


def split_and_acquire(board, cards):
    """cards(awaiting_hand 的 awaiting 列表)→ (fresh, leased)。
    fresh = 本次调用者新领到租约的卡;leased = 租约仍鲜活的卡(别的调用已领)。
    fail-safe:任何异常 → 全部当 fresh(宁可重复劳动,不可漏派)。"""
    try:
        now = time.time()
        with open(_path(board), "a+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            try:
                leases = json.load(f)
            except Exception:
                leases = {}
            leases = {k: v for k, v in leases.items()
                      if isinstance(v, dict) and now - v.get("ts", 0) < TTL}
            fresh, leased = [], []
            for c in cards:
                tid = c.get("id")
                if not tid:
                    fresh.append(c)
                    continue
                if tid in leases:
                    leased.append({**c, "leased_ago_s": int(now - leases[tid]["ts"])})
                else:
                    leases[tid] = {"ts": now}
                    fresh.append(c)
            f.seek(0)
            f.truncate()
            json.dump(leases, f)
            return fresh, leased
    except Exception:
        return list(cards), []


def release(board, task_id):
    """work_signal 终态(done/blocked/failed)即时释放;失败静默(TTL 兜底)。"""
    try:
        with open(_path(board), "a+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            try:
                leases = json.load(f)
            except Exception:
                return
            if task_id in leases:
                del leases[task_id]
                f.seek(0)
                f.truncate()
                json.dump(leases, f)
    except Exception:
        pass
