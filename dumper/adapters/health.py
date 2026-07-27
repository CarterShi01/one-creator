"""dumper · adapters/health — 系统体检只读适配器(FIELD-MAP §1.5 / §2.2)。

真相源:`infra/system.yaml`(组件声明)+ `infra/ops/doctor.py`(检查逻辑)。

## ★ 2026-07-27:本模块**不再自己跑体检**,改成读 doctor 落的盘

原来是逐组件调 `doctor.run_check` —— 也就是说**每一个 `/cockpit/snapshot` 请求**
都会在服务端跑完 38 个 check(12 次 `docker ps`、一次 `docker exec` 钻进别的容器)。
后果有两层:

1. **昂贵**:那是运维探针的成本,不该压在页面请求路径上。而 `_TTL=20s` 比面板轮询
   间隔 120s 还短 → 缓存**一次都命中不了** → 每次轮询都全量重跑。
2. **递归**:`cockpit-data-endpoint` 那条 check 当时写成裸跑 `cockpit_routes.py`,
   而那个模块的 `__main__` 是完整 selftest → `snapshot.build()` → 回到这里 → 再跑一遍。
   实测打到 **1763 PIDs / 5.44GiB / 159% CPU**。

现在:`doctor.py` 跑完把结果写 `infra/.state/health.json`,本模块只**读**它。
一次跑、两处用;而且 snapshot 不再调用 doctor —— 那条环**从结构上不存在了**,
不是靠一条字符串断言拦着。

⚠ **代价要说清**:体检结果的新鲜度 = doctor 上次跑的时间。所以每条结果都带
`checked_at`,过期就在 `sources.health` 里如实说,**不假装是实时的**。
拿不到就报拿不到 —— 同 `snapshot.py` 的立场:陈数据比报错危险。
"""
import json
import os
import time

import _bootstrap
import whitelist as W

# 多久算陈。不是"到点就不给",而是"到点了要在快照里说清楚这是旧的"。
# 默认 30 分钟 = 声明的刷新 cron(*/15)的两倍 —— 允许漏一拍不报陈。
# 调这个值前先确认 cron 频率(`infra/system.yaml` 的 host-cron-doctor):
# 阈值比 cron 间隔短 = 永远显示过期,跟没有一样没用。
STALE_S = float(os.environ.get("OC_HEALTH_STALE_S", "1800"))


def _state_path():
    return os.path.join(_bootstrap.REPO, "infra", ".state", "health.json")


def _components():
    import yaml
    with open(_bootstrap.system_yaml(), encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("components", []) or []


def read_state():
    """→ (results, at)。没有结果就 (None, 0) —— 由调用方决定怎么表达"没有"。"""
    p = _state_path()
    if not os.path.isfile(p):
        return None, 0.0
    with open(p, encoding="utf-8") as f:
        doc = json.load(f) or {}
    return (doc.get("results") or {}), float(doc.get("at") or 0)


def components():
    """读最近一次体检结果,用 system.yaml 的元数据整形。**不跑任何 check。**

    没有结果时抛 —— `snapshot.build()` 的 `probe()` 会把它变成
    `sources.health = {ok: false, error: ...}`,面板据此显示"体检还没跑过",
    而不是显示一个空列表让人误以为"全都健康"。
    """
    results, at = read_state()
    if results is None:
        raise FileNotFoundError(
            "体检结果不存在 —— 先在宿主跑一次 `python3 infra/ops/doctor.py`"
            "(它会写 infra/.state/health.json)")

    age = time.time() - at
    stale = age > STALE_S
    out = []
    for c in _components():
        name = str(c.get("name"))
        r = results.get(name) or {}
        state = r.get("state") or "skip"
        detail = r.get("detail") or "本次体检未覆盖该组件"
        if stale:
            detail = f"[{age / 60:.0f} 分钟前] {detail}"
        out.append(W.health_component(name, c, state, detail))
    return out


def summary(comps):
    reds = [c for c in comps if c["state"] == "red"]
    return {
        "total": len(comps),
        "red": len(reds),
        "critical_red": len([c for c in reds if c["critical"]]),
    }


def selftest():
    """契约测试:盯住 `doctor.run_check` 的签名与返回值。上游变了这里先红。"""
    D = _doctor()
    state, _detail = D.run_check("path:infra/system.yaml")
    assert state in ("ok", "red", "skip"), f"run_check 返回了未知 state: {state}"
    assert state == "ok", "path:infra/system.yaml 应当命中"
    return True
