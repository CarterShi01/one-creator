"""brain-mcp · projection/adapters/health — 系统体检只读适配器(FIELD-MAP §1.5 / §2.2)。

真相源:`infra/core/`(对象声明)+ `infra/infra-ops/doctor.py`(检查逻辑)。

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

import _repo
import egress as W

# 多久算陈。不是"到点就不给",而是"到点了要在快照里说清楚这是旧的"。
# 默认 2 小时 = 声明的刷新 cron(每小时)的两倍 —— 允许漏一拍不报陈。
# 调这个值前先确认 host-cron-doctor 声明的 cron 频率:
# 阈值比 cron 间隔短 = 永远显示过期,跟没有一样没用。
STALE_S = float(os.environ.get("OC_HEALTH_STALE_S", "7200"))


def _state_path():
    return os.path.join(_repo.REPO, "infra", ".state", "health.json")


def _resources():
    """★ 必须是 `resources()`(machines + hands + components = 43),不是 `components()`(34)。

    本模块投的是**拓扑视角**(给 doctor / 恢复用),而机器与手就是拓扑的一部分 ——
    见 `adapters/infra.py` 模块 docstring 对两个组织维度的划分(ADR 0068 §6)。

    2026-08-02 曾被误改成 `components()`,后果是 5 台机器 + 4 只手
    (core-host / windows-vps / l3-host / beijing-public-host / windows-dev ·
     cc-core / hermes-core / codex-windows-dev / codex-windows-vps)
    掉出 `components()` 与 `summary()` —— doctor 照常检它们(43),但**一台机器红了,
    `health.summary` 的红计数不会动**。它们在基建频道(infra_view,43)仍可见,
    所以不是"看不见",是"那个一眼判断的红不再包含机器与手"。

    根因不在代码:是一份 handoff 把「health components = 34」当验收判据写死了,
    而那个数字是从 `components.yaml` 行数推的、没核对运行时实际发出的 43。
    → **判据不要写字面量**,要写「与 `infra_api().resources()` 一致」。
    """
    return _repo.infra_api().resources()


def read_state(path=None):
    """→ (results, at)。没有结果就 (None, 0) —— 由调用方决定怎么表达"没有"。"""
    p = path or _state_path()
    if not os.path.isfile(p):
        return None, 0.0
    with open(p, encoding="utf-8") as f:
        doc = json.load(f) or {}
    return (doc.get("results") or {}), float(doc.get("at") or 0)


def components(path=None):
    """读最近一次体检结果,用 Infra core 元数据整形。**不跑任何 check。**

    没有结果时抛 —— `snapshot.build()` 的 `probe()` 会把它变成
    `sources.health = {ok: false, error: ...}`,面板据此显示"体检还没跑过",
    而不是显示一个空列表让人误以为"全都健康"。
    """
    results, at = read_state(path)
    if results is None:
        raise FileNotFoundError(
            "体检结果不存在 —— 先在宿主跑一次 `python3 infra/infra-ops/doctor.py`"
            "(它会写 infra/.state/health.json)")

    age = time.time() - at
    stale = age > STALE_S
    out = []
    for c in _resources():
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
    """契约测试:盯住**落盘文件的形状** —— 那才是本模块真正依赖的东西。

    ★ 原来这里测的是 `doctor.run_check` 的签名 —— 那是改成读盘**之前**的依赖。
      改完忘了跟着改,于是它一直在调一个已经不存在的 `_doctor()`。
      而它**从来没被任何入口调用过**,所以坏了也没人知道 ——
      本次一并接进 `snapshot.selftest()`。**不会跑的契约测试比没有更差**(它给假信心)。
    """
    import tempfile

    d = tempfile.mkdtemp()
    missing = os.path.join(d, "nope.json")

    # ① 没落过盘 → **抛**(不是返回空列表让面板显示"全都健康")
    try:
        components(missing)
        raise AssertionError("没有体检结果时应当抛,而不是静默返回空")
    except FileNotFoundError:
        pass

    names = [str(c.get("name")) for c in _resources()]
    assert names, "Infra core 一个对象都没读到"

    # ② 新鲜结果 → 逐组件整形,不带过期标注
    fresh = os.path.join(d, "fresh.json")
    with open(fresh, "w", encoding="utf-8") as f:
        json.dump({"at": time.time(),
                   "results": {names[0]: {"state": "red", "detail": "测试红"}}}, f)
    got = components(fresh)
    assert len(got) == len(names), "输出组件数应与 Infra core 一致"
    assert got[0]["state"] == "red" and "分钟前" not in got[0]["detail"], "新鲜结果不该标过期"
    assert summary(got)["red"] == 1, "summary 没数对红"
    # 未被本次体检覆盖的组件 → skip,而不是默认绿
    assert all(g["state"] == "skip" for g in got[1:]), "未覆盖的组件不得默认算健康"

    # ③ 过期结果 → 仍然给数,但每条都要说清楚它是旧的
    old = os.path.join(d, "old.json")
    with open(old, "w", encoding="utf-8") as f:
        json.dump({"at": time.time() - STALE_S - 60,
                   "results": {names[0]: {"state": "ok", "detail": "测试绿"}}}, f)
    assert all("分钟前" in g["detail"] for g in components(old)), "过期结果必须带时间标注"

    # ④ doctor 落盘的新键(座舱 infra 产能视角靠它)—— 上游拿掉了这里先红
    _repo.ensure_infra_ops()
    import doctor as D
    assert hasattr(D, "freshness_hours"), "doctor 不再产出 freshness_hours,infra 产能视角会空"
    # ⑤ 两处对同一个落盘文件的路径定义必须一致。
    #    本模块自己拼路径(不 import doctor,免得把 doctor 拖进请求路径),
    #    `infra/infra-ops/infra_view.py` 则直接用 `doctor.STATE_PATH` —— 同一个文件、两处定义,
    #    上游一搬家这边就静默读不到(表现为"体检从未跑过",查起来极费劲)。钉住。
    assert os.path.abspath(_state_path()) == os.path.abspath(D.STATE_PATH), \
        f"体检落盘路径漂移:health 读 {_state_path()},doctor 写 {D.STATE_PATH}"
    return True
