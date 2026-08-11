"""brain-mcp · projection/adapters/infra — 能力注册表(ADR 0068)的只读适配器。

真相源:`infra/core/`(声明)+ `infra/infra-ops/doctor.py` 落的 `.state/health.json`(指标)。

**不重造读面**:infra 线已经把"五桶产能视角"做成 `infra_view.build()`。
本模块只是 import 它当库用,再过白名单裁一遍。一个字都不用改 infra/ 的逻辑。

## ★ 2026-07-27:改用 `build(live=False)` —— 快照不再实时跑体检

原来调的是 `build()`(live 默认 True),于是**每一个 `/cockpit/snapshot` 请求**都会把
Infra core 声明的全部对象现跑一遍 check(含多次 `docker ps` 与一次 `docker exec`
钻进别的容器)。那是运维探针的成本,不该压在页面请求路径上 —— 与 `adapters/health`
同一条纪律,只是那次(003)只搬了 health、漏了这条路。

**没落盘时怎么办—— 与 `adapters/health` 完全一致:抛。**
曾经想过"清单照常出、健康列标 unknown",但那要么得给快照契约新增一个值
(`egress.py` 与公网侧 `contract/snapshot.ts` 都把它钉在 `ok|red|skip`),
要么得把它压成 `skip` —— 而 `skip` 的含义是"**有意**不检"。
那就变成:体检压根没跑过 → 面板显示"全部对象无需检查",一片风平浪静。
**会撒谎的判据比没有判据更危险。** 抛一下,`sources.infra.ok=false`,面板如实说拿不到。

与 `adapters/health` 的关系:同一份 Infra core 模型的**两个组织维度**(ADR 0068 §6)——
health 投拓扑视角(layer,给 doctor/恢复),infra 投产能视角(category×domain,给 cockpit)。
刻意不合并:两个读面各投各的,合并会把双组织重新塞回一棵树。

⚠ **已知的只读耦合**:`infra_view.build()` 并非声明的公开 API 之外的东西——它就是 infra 线
为 cockpit 声明的入口(brief §7)。`selftest()` 里有契约测试盯着它的返回形状。
"""
import _repo
import egress as W


def _view():
    _repo.ensure_infra_ops()
    import infra_view as V
    if not hasattr(V, "build"):
        raise RuntimeError("infra_view.build 不存在:上游读面变了,infra 适配器需跟进")
    return V


def buckets():
    """按 category 分桶的能力原子。返回白名单裁剪后的 dict。

    `live=False`:**只读 doctor 落的盘,绝不在请求路径上探测**(见模块 docstring)。
    """
    V = _view()
    view = V.build(live=False)
    return {
        cat: [W.infra_capability(a) for a in rows]
        for cat, rows in (view.get("buckets") or {}).items()
    }


def findings():
    """结构性问题 —— **与运行时的红分开**。

    doctor 的红是"**服务**有病"(去重启);这些是"**声明**有病"(去改 YAML)。
    修的地方完全不同,混在一条异常带里人会分不清该去哪儿。它也不属于任何单个对象
    (`declared_in` 指到不存在的路径、`transport:http` 的能力落不到组件……),
    所以在 infra 节点顶层而不在原子里。

    ⚠️ **只读声明,不探测** —— 与 `buckets()` 同一条纪律:它是 HTTP 请求路径。
    `graph_findings()` 恰好不需要 `jsonschema`,也不跑任何 probe。
    """
    V = _view()
    if not hasattr(V, "findings"):
        raise RuntimeError("infra_view.findings 不存在:上游读面变了,infra 适配器需跟进")
    return [str(line)[:300] for line in (V.findings() or [])][:64]


def selftest():
    """契约测试:盯住返回形状 + **读盘模式下不许探测** + 没落盘时的降级。上游变了这里先红。"""
    import inspect
    import json
    import os
    import tempfile

    V = _view()
    import doctor as D

    # 上游必须仍然支持 live 开关 —— 没有它就等于又回到"每请求全量探测"
    assert "live" in inspect.signature(V.build).parameters, \
        "infra_view.build 不再接受 live 参数:快照会退回每请求实时探测,必须跟进"

    d = tempfile.mkdtemp()
    orig_state, orig_check = D.STATE_PATH, D.run_check
    called = []
    try:
        # ① 没落盘 → **抛**(不允许把"体检没跑过"显示成"全部无需检查")
        D.STATE_PATH = os.path.join(d, "nope.json")
        try:
            buckets()
            raise AssertionError("没有体检落盘时应当抛,而不是给一份全 skip 的清单")
        except FileNotFoundError:
            pass

        # ② 有落盘 → 清单出得来,且全程**不得探测**。
        #    打桩而不是读代码:2026-07-27 的教训是**注释写对了、实现照错的写**。
        #    判据要能自动执行,否则等于没有。
        D.STATE_PATH = os.path.join(d, "health.json")
        with open(D.STATE_PATH, "w", encoding="utf-8") as f:
            json.dump({"at": 0, "results": {}}, f)
        D.run_check = lambda *a, **kw: (called.append(a), ("ok", "stub"))[1]
        view = V.build(live=False)
        b = buckets()
    finally:
        D.STATE_PATH, D.run_check = orig_state, orig_check

    assert not called, \
        f"读盘模式仍在探测(run_check 被调了 {len(called)} 次)—— 探测又回到请求路径了"
    assert isinstance(view, dict) and "buckets" in view, "infra_view.build 不再返回 buckets"
    assert isinstance(view["buckets"], dict), "buckets 不是 dict"

    flat = [a for rows in b.values() for a in rows]
    assert flat, "Infra core 一个对象都没读到"
    # 构造式白名单:多余字段出不来
    assert all(set(a) <= set(W.INFRA_KEYS) for a in flat), "白名单外的字段漏出来了"
    # 说明书 + 管理指标两组字段必须同构地存在(brief §9)
    assert all("category" in a and "health" in a for a in flat), "两组字段不同构"
    assert "machine" in b and "hand" in b and "agent" not in b, \
        "Infra 快照必须使用 Machine/Hand,不得复活 agent 能力桶"
    assert all(item.get("ref", "").startswith("machine://")
               for item in b["machine"]), "Machine ref 未穿过 egress"
    assert all(item.get("ref", "").startswith("hand://")
               and item.get("engine") and item.get("machine_ref", "").startswith("machine://")
               for item in b["hand"]), "Hand engine/machine_ref 未穿过 egress"
    # 值域必须落在快照契约内(egress / contract/snapshot.ts 两处都钉了这三个)
    assert all(a["health"] in ("ok", "red", "skip") for a in flat), "health 出现契约外的值"
    return True
