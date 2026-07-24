"""dumper · adapters/health — 系统体检只读适配器(FIELD-MAP §1.5 / §2.2)。

真相源:`infra/system.yaml`(组件声明)+ `infra/ops/doctor.py`(检查逻辑)。

**不改 doctor.py**:它内部已有结构化的 `run_check(check) → (state, detail)`,
只是 `main()` 只 print 文本。本模块 **import 它当库用**,自己读 system.yaml 后逐组件调
`run_check`,拿到 `state ∈ ok|red|skip`。一个字都不用改它。

⚠ **已知的只读耦合**:`run_check` 并非声明的公开 API,它变了本模块会坏。
`selftest()` 里有一条契约测试盯着它——签名/返回值变了会立刻红。
"""
import _bootstrap
import whitelist as W


def _doctor():
    _bootstrap.ensure_infra_ops()
    import doctor as D
    if not hasattr(D, "run_check"):
        raise RuntimeError("doctor.run_check 不存在:上游 API 变了,health 适配器需跟进")
    return D


def _components():
    import yaml
    with open(_bootstrap.system_yaml(), encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("components", []) or []


def components():
    """逐组件体检。返回白名单裁剪后的列表。"""
    D = _doctor()
    out = []
    for c in _components():
        check = (c.get("doctor") or {}).get("check")
        try:
            state, detail = D.run_check(check)
        except Exception as e:                      # 单个组件炸不该带倒整份体检
            state, detail = "skip", f"{type(e).__name__}: {e}"
        out.append(W.health_component(c.get("name"), c, state, detail))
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
