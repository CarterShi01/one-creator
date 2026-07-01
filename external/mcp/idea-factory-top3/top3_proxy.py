#!/usr/bin/env python3
"""idea-factory-top3 — DMZ 消毒代理(ADR: dify-integration §4a)。

跑在 L3 核心区私域机;outbound 拉北京暴露区 idea-factory 的 /api/top3(Bearer key),
**结构化消毒后**经 MCP 暴露给核心脑(→ agentgateway)。安全三条件:
  ① 提取消毒不透传:白名单字段 + 剥控制字符 + 截断长度(下面 _clean / TOP3 白名单)。
  ② 单向 outbound:本进程只对北京发 GET,不开任何 inbound 回连核心的口。
  ③ 下游 HITL:脑据 top-3 拆卡仍走人审(OC 既有硬门),此处不建卡。
真 key 走环境变量(TOP3_KEY),不进 git。
"""
import json
import os
import re
import urllib.request

from mcp.server.fastmcp import FastMCP

TOP3_URL = os.environ["TOP3_URL"]           # https://idea.enjoyapier.cloud/api/top3
TOP3_KEY = os.environ["TOP3_KEY"]           # == 北京 .env 的 IDEA_TOP3_API_KEY
HOST = os.environ.get("TOP3_PROXY_HOST", "0.0.0.0")
PORT = int(os.environ.get("TOP3_PROXY_PORT", "8100"))

mcp = FastMCP("idea-factory-top3", host=HOST, port=PORT)

_CTRL = re.compile(r"[\x00-\x1f\x7f]")       # 控制字符(含换行/回车)= 常见注入载体


def _clean(s: object, n: int = 280) -> str:
    """消毒:转字符串 → 剥控制字符 → 折叠空白 → 截断。防 prompt-injection 的第一道。"""
    txt = _CTRL.sub(" ", str(s if s is not None else ""))
    return re.sub(r"\s+", " ", txt).strip()[:n]


def _num(x: object) -> float:
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return 0.0


@mcp.tool()
def idea_factory_top3() -> dict:
    """今天来自 idea-factory 的 top-3 精选创业 idea(已消毒·结构化)。

    返回 {date, count, top3:[{rank,title,one_liner,score,riskiest_assumption,cheap_experiment}]}。
    数据源 = 北京暴露区 idea-factory 的当天筛选榜;本代理只做白名单提取 + 文本消毒,不加判断。
    """
    req = urllib.request.Request(TOP3_URL, headers={"Authorization": f"Bearer {TOP3_KEY}"})
    with urllib.request.urlopen(req, timeout=20) as r:      # noqa: S310 (固定可信 https url)
        raw = json.loads(r.read().decode("utf-8"))

    out = []
    for i, t in enumerate((raw.get("top3") or [])[:3], start=1):
        if not isinstance(t, dict):
            continue
        out.append({
            "rank": i,
            "title": _clean(t.get("title"), 120),
            "one_liner": _clean(t.get("one_liner"), 280),
            "score": _num(t.get("score")),
            "riskiest_assumption": _clean(t.get("riskiest_assumption"), 280),
            "cheap_experiment": _clean(t.get("cheap_experiment"), 280),
        })
    return {"date": _clean(raw.get("date"), 20), "count": len(out), "top3": out}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
