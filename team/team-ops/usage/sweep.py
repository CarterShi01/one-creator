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
cron(agent 容器,或宿主):见 infra/core/components.yaml 的 usage-sweep 组件。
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
# 落点为什么是 hermes-home 的 OC 台账目录,而不是 `infra/.state/`(health 那个):
# 本脚本由 cron 经 `docker exec oc-hermes-agent` 在**容器内**跑,而那个容器**没有挂 infra/**;
# hermes-home 则在 agent 与 brain-mcp/orchestrator 两侧都挂着 —— 这是唯一的公共落点。
# 与各 adapter 自己的 side-state 同目录、同一个 `oc_paths.oc_ledger` 公共门(ADR 0055)。
STATE_NAME = "usage-sweep-state.json"


def state_path(hermes_home=None, ensure_dir=False):
    return oc_paths.oc_ledger(
        hermes_home or oc_paths.resolve_hermes_home(_TEAM), STATE_NAME, ensure_dir=ensure_dir)


def write_state(results, hermes_home=None):
    """把一轮采集结果落盘。**原子替换** —— 读侧永远看不到写一半的 JSON。"""
    sp = state_path(hermes_home, ensure_dir=True)
    tmp = sp + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"at": time.time(), "results": results}, f, ensure_ascii=False)
    os.replace(tmp, sp)
    return sp


def read_state(hermes_home=None):
    """→ (results, at)。没落过盘就 (None, 0.0) —— 由调用方决定怎么表达"没有"。"""
    sp = state_path(hermes_home)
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

    chk("ADAPTERS 至少含 gateway + hermes 两探头", {a[0] for a in ADAPTERS} >= {"gateway", "hermes"})
    r = sweep()
    chk("sweep 返回每探头一条结果(不因单探头挂而抛)", set(r) == {a[0] for a in ADAPTERS})
    # 裸 host:gateway 网关不可达 → __error__ 或空;hermes 无 .usage.json → 空 dict。都不该让 sweep 抛。
    chk("单探头失败被隔离(结果里可含 __error__,但 sweep 本身不抛)",
        all(isinstance(v, dict) for v in r.values()))

    # 落盘往返 —— 用临时 HERMES_HOME,**绝不碰真台账**(selftest 污染真数据 = 比没测更糟)
    import tempfile
    h = tempfile.mkdtemp()
    chk("没落过盘时 read_state → (None, 0)", read_state(h) == (None, 0.0))
    write_state({"gateway": {"x": 1}}, h)
    got, at = read_state(h)
    chk("落盘往返拿回原样", got == {"gateway": {"x": 1}})
    chk("落盘带 at 时间戳", at > 0)
    chk("落点在 OC 台账目录下", state_path(h).startswith(oc_paths.oc_project_home(h)))
    chk("写完不留 .tmp(原子替换)", not os.path.exists(state_path(h) + ".tmp"))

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
