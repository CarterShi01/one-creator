"""beancount adapter —— 骑 beancount(plain-text 复式记账)算持仓/净值/敞口。

真实链:券商导出/API → beancount ledger(*.beancount)→ 本 adapter 经 beancount.loader
读出持仓 → reduce 成 portfolio.schema。无 ledger / 无 beancount 模块时 NotConfigured。
"""
from __future__ import annotations
from .base import Adapter


class BeancountAdapter(Adapter):
    provider = "beancount"

    def collect(self, source: dict) -> dict:
        ledger = self.require_path(
            (source.get("input") or {}).get("ledger", ""), "beancount ledger"
        )
        loader = self.require_module("beancount.loader")
        getters = self.require_module("beancount.core.getters")  # noqa: F841
        entries, errors, options = loader.load_file(str(ledger))
        if errors:
            # 解析有错也照采(原始 snapshot 层不归约),把错带出去给 reflect 看
            pass
        # raw snapshot:把 entries 摘成可序列化结构(reduce 在 refresh.py 做)
        return {
            "provider": self.provider,
            "ledger": str(ledger),
            "entry_count": len(entries),
            "errors": [str(e) for e in errors[:20]],
            # 真实持仓提取在 reduce 阶段(用 beancount.query / inventory);此处占位结构
            "_note": "raw beancount load ok; reduce → portfolio.schema in refresh.py",
        }
