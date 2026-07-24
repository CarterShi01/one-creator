"""dumper · adapters/usage — 成本/用量只读适配器(FIELD-MAP §1.4)。

真相源:usage 探头合流(`team/team-ops/usage/sweep.py`)。

`sweep()` 的形态与本项目的 `sources.<name>.ok` 设计天然同构——它**逐探头**捕获异常、
失败的填 `{"__error__": ...}` 而不让整体抛。"可用性不做乘法"这条在底层本来就是这么做的,
这里只是把它映射上来。

⚠ `gateway_scrape` 正是 ADR 0059 记载的死件,不能假设它有数据。
"""
import _bootstrap


def sweep():
    """返回 `{探头名: 结果}`;失败的探头自带 `__error__`。数值化裁剪交给 whitelist。"""
    _bootstrap.ensure_usage()
    import sweep as S
    return S.sweep()


def probe_status(sweep_out):
    """把 sweep 的逐探头成败翻成 sources 风格的小结:`{探头名: bool}`。"""
    out = {}
    for name, res in (sweep_out or {}).items():
        out[name] = not (isinstance(res, dict) and "__error__" in res)
    return out
