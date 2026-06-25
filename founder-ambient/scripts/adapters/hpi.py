"""hpi adapter —— 骑 karlicoss/HPI(Human Programming Interface),通用人生数据底座。

HPI 把散落各处的个人数据(位置/健康/阅读/浏览…)暴露成 Python `import my.<source>`。
本 adapter 按 source.modules 动态 import 对应 my.* 模块取迭代器 → reduce。
HPI 未安装或对应模块未配 config 时 NotConfigured(HPI 自己抛 ImportError/配置缺失)。
"""
from __future__ import annotations
from .base import Adapter


class HPIAdapter(Adapter):
    provider = "hpi"

    def collect(self, source: dict) -> dict:
        modules = (source.get("input") or {}).get("modules", [])
        if not modules:
            from _lib import NotConfigured
            raise NotConfigured("hpi source 未声明 modules(如 my.location.google)")
        out = {}
        for mod in modules:
            m = self.require_module(mod)        # 如 'my.location.google'
            # HPI 模块惯例:暴露一个返回 Iterable 的同名函数;取计数当 raw 快照证据
            fn = getattr(m, mod.rsplit(".", 1)[-1], None)
            try:
                out[mod] = {"available": True, "sample": fn and sum(1 for _ in fn())}
            except Exception as e:  # noqa: BLE001 - HPI 各模块异常面太广,降级记录
                out[mod] = {"available": True, "error": str(e)}
        return {"provider": self.provider, "modules": out}
