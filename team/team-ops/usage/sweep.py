#!/usr/bin/env python3
"""sweep.py — 用量采集单入口(ADR 0059 定律2/§3:探头装合流点,采集一个入口)。

收敛此前三个各自求生的 scraper(其中 gateway_scrape 建好从没被调度=死件)成一条命令、一条 cron。
幂等:每个 pull-adapter 靠 side-state 记 last-seen,连跑两次第二次 delta 空。fail-soft:某探头挂
(网关不可达 / 无 hermes-home)不影响其余,返回各探头结果供 doctor/日志看。

★otel-ingest 不在此(它是 push 型 compose 服务,CC 主动推;sweep 只管 pull 型探头)。
★role 不在此(它是交易面,看板权威,读时联邦 of('role'),不采集不落账本)。

用法:
  python3 team/team-ops/usage/sweep.py            # 扫一轮所有 pull 探头
  python3 team/team-ops/usage/sweep.py --selftest
cron(agent 容器,或宿主):见 infra/system.yaml 的 usage-sweep 组件。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 各 pull-adapter(合流点探头)。加一只新手 = 在此加一行 import + 一次调用(定律2 open-closed)。
import gateway_scrape        # noqa: E402  网关合流点(leaf-mcp prometheus)
import hermes_usage_scrape   # noqa: E402  脑内合流点(skills/.usage.json)

# 探头注册表:名字 → (调用, 结果是否算"有产出")。想加手/探头就往这加一条。
ADAPTERS = [
    ("gateway", lambda: gateway_scrape.scrape()),
    ("hermes",  lambda: hermes_usage_scrape.scrape()),
]


def sweep():
    """跑一轮所有 pull 探头。返回 {探头名: 结果或 {'__error__':...}}。fail-soft:一个挂不拖累其余。"""
    out = {}
    for name, fn in ADAPTERS:
        try:
            out[name] = fn()
        except Exception as e:  # noqa: BLE001 — 采集 fail-soft,单探头挂不停整轮
            out[name] = {"__error__": f"{type(e).__name__}: {e}"}
    return out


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
    print("\n" + ("== sweep selftest PASS ==" if ok else "== sweep selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    print(json.dumps(sweep(), ensure_ascii=False))
