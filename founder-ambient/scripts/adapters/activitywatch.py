"""activitywatch adapter —— 骑 ActivityWatch 本地 lifelog(REST :5600)取活动/AFK。

真实链:ActivityWatch 守护进程在本机跑 → 本 adapter GET aw-server REST → 摘出当前活跃
窗口/项目/在席状态 → reduce 进 workspace.schema 或 person.context。无守护进程时 NotConfigured。
"""
from __future__ import annotations
import json
import urllib.request
import urllib.error
from .base import Adapter
from _lib import NotConfigured


class ActivityWatchAdapter(Adapter):
    provider = "activitywatch"

    def collect(self, source: dict) -> dict:
        base = (source.get("input") or {}).get("url", "http://localhost:5600")
        try:
            with urllib.request.urlopen(f"{base}/api/0/buckets/", timeout=3) as r:
                buckets = json.loads(r.read())
        except (urllib.error.URLError, OSError) as e:
            raise NotConfigured(f"ActivityWatch 守护进程未在 {base}(本机装 aw-server)") from e
        return {"provider": self.provider, "buckets": list(buckets.keys())}
