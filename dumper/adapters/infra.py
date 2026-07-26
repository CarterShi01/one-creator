"""dumper · adapters/infra — 能力注册表(ADR 0068)的只读适配器。

真相源:`infra/system.yaml` + `infra/ops/infra_view.py` 的**声明读面**。

**不重造读面**:infra 线已经把"五桶产能视角"做成 `infra_view.build()`(它自己复用
`doctor.run_check`,零逻辑分叉)。本模块只是 import 它当库用,再过白名单裁一遍。
一个字都不用改 infra/。

与 `adapters/health` 的关系:同一份 `system.yaml` 的**两个组织维度**(ADR 0068 §6)——
health 投拓扑视角(layer,给 doctor/恢复),infra 投产能视角(category×domain,给 cockpit)。
刻意不合并:两个读面各投各的,合并会把双组织重新塞回一棵树。

⚠ **已知的只读耦合**:`infra_view.build()` 并非声明的公开 API 之外的东西——它就是 infra 线
为 cockpit 声明的入口(brief §7)。`selftest()` 里有契约测试盯着它的返回形状。
"""
import _bootstrap
import whitelist as W


def _view():
    _bootstrap.ensure_infra_ops()
    import infra_view as V
    if not hasattr(V, "build"):
        raise RuntimeError("infra_view.build 不存在:上游读面变了,infra 适配器需跟进")
    return V


def buckets():
    """按 category 分桶的能力原子。返回白名单裁剪后的 dict。"""
    V = _view()
    view = V.build()
    return {
        cat: [W.infra_capability(a) for a in rows]
        for cat, rows in (view.get("buckets") or {}).items()
    }


def selftest():
    """契约测试:盯住 `infra_view.build()` 的返回形状。上游变了这里先红。"""
    V = _view()
    view = V.build()
    assert isinstance(view, dict) and "buckets" in view, "infra_view.build 不再返回 buckets"
    assert isinstance(view["buckets"], dict), "buckets 不是 dict"

    b = buckets()
    flat = [a for rows in b.values() for a in rows]
    assert flat, "system.yaml 一个组件都没读到"
    # 构造式白名单:多余字段出不来
    assert all(set(a) <= set(W.INFRA_KEYS) for a in flat), "白名单外的字段漏出来了"
    # 说明书 + 管理指标两组字段必须同构地存在(brief §9)
    assert all("category" in a and "health" in a for a in flat), "两组字段不同构"
    return True
