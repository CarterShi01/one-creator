"""brain-mcp · projection/adapters/usage — 成本/用量只读适配器(FIELD-MAP §1.4)。

真相源:usage 探头合流(`team/team-ops/usage/sweep.py`)**落的盘**,不是探头本身。

## ★ 2026-07-27:本模块不再跑 sweep,改成读 cron 落的盘

原来是每次快照直接调 `sweep.sweep()`。问题不在慢,在**它不是只读** ——
每个 pull-adapter 会推进自己的 last-seen 游标(`sweep.py` 开头的"幂等:连跑两次
第二次 delta 空")。把它放在 HTTP 请求路径上,后果有三层:

1. **声明↔现实漂移**:一个自称"只读适配器"的模块在写盘。
2. **口径没有意义**:面板显示的是"自上一次快照构建以来"的增量 —— 随轮询周期漂移的数,
   不是任何人想看的口径。
3. **和记账 cron 抢增量**:谁先跑谁消费掉,另一方看到空。
   **用量账本可能因为有人打开了面板而少记。** 这是数据正确性问题,不是性能问题。

现在:采集只由 cron 跑(`infra/core/components.yaml` 的 `usage-sweep`),结果落在 hermes-home 的
OC 台账目录;本模块只**读**。游标只被推进一次,面板显示的是"上一次采集周期"的口径。

⚠ **代价要说清**:数字的新鲜度 = 上次采集时间,故一并输出 `at`/`stale`,
**不假装是实时的**。读不到就抛 → `sources.usage.ok=false`,面板显示"拿不到",
而不是给一堆 0 让人误以为"这周期没有消耗"。同 `adapters/health` 的立场:陈数据比报错危险。

⚠ `gateway_scrape` 正是 ADR 0059 记载的死件,不能假设它有数据。
"""
import os
import time

import _repo

# 多久算陈。默认 2 天 = usage-sweep cron(每日 09:45)的两倍 —— 允许漏一拍不报陈。
# 调这个值前先确认 cron 频率(`infra/core/components.yaml` 的 usage-sweep 组件):
# 阈值比 cron 间隔短 = 永远显示过期,跟没有一样没用。
STALE_S = float(os.environ.get("OC_USAGE_STALE_S", "172800"))


def _sweep_mod():
    """只为拿它的 `read_state`。**永不调用它的 `sweep()`** —— 那会推进游标(见模块 docstring)。"""
    _repo.ensure_usage()
    import sweep as S
    return S


def read():
    """读最近一次采集结果。**不跑任何探头,不推进任何游标。**

    → `{"at": epoch, "results": {...}, "age_s": …, "stale": bool}`

    没落过盘时抛 —— `snapshot.build()` 的 `probe()` 会把它变成
    `sources.usage = {ok: false, error: ...}`,面板据此显示"用量还没采集过"。
    """
    S = _sweep_mod()
    results, at = S.read_state()
    if results is None:
        raise FileNotFoundError(
            "用量采集结果不存在 —— 先跑一次 `python3 team/team-ops/usage/sweep.py`"
            "(它会落盘到 hermes-home 的 OC 台账目录)")
    age = time.time() - at
    return {"at": at, "results": results, "age_s": age, "stale": age > STALE_S}


def probe_status(results):
    """把逐探头成败翻成 sources 风格的小结:`{探头名: bool}`。"""
    out = {}
    for name, res in (results or {}).items():
        out[name] = not (isinstance(res, dict) and "__error__" in res)
    return out


def selftest():
    """契约测试:盯住 `sweep` 的**落盘读面**。上游变了这里先红。"""
    S = _sweep_mod()
    for fn in ("read_state", "write_state", "state_path"):
        assert hasattr(S, fn), f"sweep.{fn} 不存在:上游落盘读面变了,usage 适配器需跟进"
    return True

