#!/usr/bin/env python3
"""sweep.py — 用量采集单入口(ADR 0059 定律2/§3:探头装合流点,采集一个入口)。

收敛此前三个各自求生的 scraper(其中 gateway_scrape 建好从没被调度=死件)成一条命令、一条 cron。
幂等:每个 pull-adapter 靠 side-state 记 last-seen,连跑两次第二次 delta 空。fail-soft:某探头挂
(网关不可达 / 无 hermes-home)不影响其余,返回各探头结果供 doctor/日志看。

★otel-ingest 不在此(它是 push 型 compose 服务,CC 主动推;sweep 只管 pull 型探头)。
★role 不在此(它是交易面,看板权威,读时联邦 of('role'),不采集不落账本)。

用法:
  python3 team/team-ops/usage/sweep.py            # 扫一轮所有 pull 探头(并落盘供座舱读)
  python3 team/team-ops/usage/sweep.py --selftest
cron(挂完整 Storage 根的 Brain 容器):见 infra/core/components.yaml 的 usage-sweep 组件。
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

_TEAM = HERE
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
if _TEAM not in sys.path:
    sys.path.insert(0, _TEAM)   # ADR 0055:走 materialize 公共门,不深捅内部
from materialize import api    # noqa: E402

oc_paths = api.paths

# 各 pull-adapter(合流点探头)。加一只新手 = 在此加一行 import + 一次调用(定律2 open-closed)。
import gateway_scrape        # noqa: E402  网关合流点(leaf-mcp prometheus)
import hermes_usage_scrape   # noqa: E402  脑内合流点(skills/.usage.json)

# 探头注册表:名字 → (调用, 结果是否算"有产出")。想加手/探头就往这加一条。
ADAPTERS = [
    ("gateway", lambda: gateway_scrape.scrape()),
    ("hermes",  lambda: hermes_usage_scrape.scrape()),
]


def sweep():
    """跑一轮所有 pull 探头。返回 {探头名: 结果或 {'__error__':...}}。fail-soft:一个挂不拖累其余。

    ⚠ **这不是只读操作**:每个 pull-adapter 会推进自己的 last-seen 游标(见模块开头"幂等")。
    连跑两次,第二次 delta 为空。因此它只允许由 cron 调用一次 —— 谁在请求路径上调它,
    谁就在跟记账抢增量。座舱要数据请读 `read_state()`。
    """
    out = {}
    for name, fn in ADAPTERS:
        try:
            out[name] = fn()
        except Exception as e:  # noqa: BLE001 — 采集 fail-soft,单探头挂不停整轮
            out[name] = {"__error__": f"{type(e).__name__}: {e}"}
    return out


# ── 采集结果落盘(2026-07-27)────────────────────────────────────────────────────
#
# 为什么要落盘:座舱快照的 usage 源**原本在 HTTP 请求路径上直接调 `sweep()`**。
# 而 sweep 不是只读 —— 它推进游标。后果有三层:
#   ① 自称"只读适配器"的东西在写盘(声明↔现实漂移);
#   ② 面板显示的是"自上次快照构建以来"的增量 —— 随轮询周期漂移的一个数,没有口径意义;
#   ③ 面板与记账 cron **抢同一份增量**,谁先跑谁消费掉 →
#      **用量账本可能因为有人打开了面板而少记**。这是数据正确性问题,不是性能问题。
# 现在:采集只由 cron 跑一次并把结果写在这;快照改成**读**这份结果(一次跑、两处用)。
#
# 落点只经 `oc_paths.oc_ledger` 到 Storage `ledger.usage`。生产 cron 在 Brain 容器执行，
# 因为它同时能只读 provider 探头并写
# Storage authority；Hermes Agent 只挂 provider 子树，不能借遥测脚本重新获得 OC 全根写权。
STATE_NAME = "usage-sweep-state.json"


def state_path(ensure_dir=False):
    return oc_paths.oc_ledger(STATE_NAME, ensure_dir=ensure_dir)


def write_state(results):
    """把一轮采集结果落盘。**原子替换** —— 读侧永远看不到写一半的 JSON。"""
    sp = state_path(ensure_dir=True)
    tmp = sp + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"at": time.time(), "results": results}, f, ensure_ascii=False)
    os.replace(tmp, sp)
    return sp


def read_state():
    """→ (results, at)。没落过盘就 (None, 0.0) —— 由调用方决定怎么表达"没有"。"""
    sp = state_path()
    if not os.path.isfile(sp):
        return None, 0.0
    with open(sp, encoding="utf-8") as f:
        doc = json.load(f) or {}
    return (doc.get("results") or {}), float(doc.get("at") or 0)


def _selftest():
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    import tempfile
    saved_root = os.environ.get("OC_STORAGE_ROOT")
    with tempfile.TemporaryDirectory(prefix="oc-usage-sweep-") as root:
        os.environ["OC_STORAGE_ROOT"] = root
        repo = os.path.dirname(_TEAM)
        if repo not in sys.path:
            sys.path.insert(0, repo)
        import storage
        storage.activate_scope(storage.OC_CORE_SCOPE, mode="fresh",
                               source_digest="sha256:usage-sweep-selftest")

        chk("ADAPTERS 至少含 gateway + hermes 两探头",
            {a[0] for a in ADAPTERS} >= {"gateway", "hermes"})
        result = sweep()
        chk("sweep 返回每探头一条结果(不因单探头挂而抛)",
            set(result) == {a[0] for a in ADAPTERS})
        chk("单探头失败被隔离(结果里可含 __error__,但 sweep 本身不抛)",
            all(isinstance(value, dict) for value in result.values()))

        chk("没落过盘时 read_state → (None, 0)", read_state() == (None, 0.0))
        write_state({"gateway": {"x": 1}})
        got, at = read_state()
        chk("落盘往返拿回原样", got == {"gateway": {"x": 1}})
        chk("落盘带 at 时间戳", at > 0)
        chk("落点在 Storage ledger.usage 下", state_path().startswith(
            os.path.join(root, "durable", "git", "ledgers", "usage")))
        chk("写完不留 .tmp(原子替换)", not os.path.exists(state_path() + ".tmp"))

    if saved_root is None:
        os.environ.pop("OC_STORAGE_ROOT", None)
    else:
        os.environ["OC_STORAGE_ROOT"] = saved_root

    print("\n" + ("== sweep selftest PASS ==" if ok else "== sweep selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    out = sweep()
    # 落盘失败要**响** —— 增量已经被消费掉了,静默失败会让座舱一直读到陈数据却没人知道。
    sp = write_state(out)
    print(json.dumps(out, ensure_ascii=False))
    print(f"(采集结果已落盘,座舱快照读这份:{sp})", file=sys.stderr)
