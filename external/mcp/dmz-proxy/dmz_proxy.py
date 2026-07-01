#!/usr/bin/env python3
"""oc-dmz-proxy — 核心区 DMZ 消毒代理(ADR: dify-integration §4a)。

**一个容器,挂 N 个工具**:每个工具从暴露区(北京公网)拉运行期数据 → 结构化消毒 → 经 MCP 暴露给核心脑。
**加一个北京工具 = 在下面加一个 `@mcp.tool()` + 一份 SCHEMA 白名单,不加容器。**(见 §4a 的 N×M 反模式)

安全边界(为什么这么写,详见 memory「DMZ消毒proxy的安全边界」):
  本代理**不是安全主力**,只是纵深栈里的**中间减面层**。真正扛住"北京被攻陷"的是两头 ——
    L1 网络单向隔离(北京绝不能回连核心;core-zone-firewall-baseline + 硬门⑦)+ L5 下游 HITL(top-3 只能提案不能自执行)。
  本文件负责三件:
    ① 提取消毒不透传:每工具白名单字段 + 剥控制字符 + 折叠空白 + 截断(_clean / SCHEMA)。挡畸形 payload;
       **挡不住语义注入**(恶意指令可藏进合法 title 字段过白名单)—— 故必须靠 L5 兜底。
    ② outbound 硬化(北京 = 敌区,响应完全不可信):见 _pull —— 禁跟随重定向(防 SSRF pivot 到核心内部/云 metadata)
       + pin host + 限 scheme=https + 响应大小上限(防超大响应 OOM)+ socket timeout。
    ③ 单向:只对北京发 GET,不开任何 inbound 回连核心的口。
真 key 走环境变量(*_KEY),不进 git。
"""
import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from mcp.server.fastmcp import FastMCP

HOST = os.environ.get("DMZ_PROXY_HOST", "0.0.0.0")
PORT = int(os.environ.get("DMZ_PROXY_PORT", "8100"))
MAX_BYTES = int(os.environ.get("DMZ_MAX_BYTES", "1000000"))   # 响应大小上限(默认 1MB),防敌区超大响应 OOM
TIMEOUT = int(os.environ.get("DMZ_TIMEOUT", "20"))

mcp = FastMCP("oc-dmz-proxy", host=HOST, port=PORT)

_CTRL = re.compile(r"[\x00-\x1f\x7f]")       # 控制字符(含换行/回车)= 常见注入载体


# ── outbound 硬化:禁重定向 + pin host + 限 https + 大小上限 ──────────────────────────
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """禁止跟随重定向:被攻陷的北京若回 30x → 拒绝,而非替它去打核心内部地址(SSRF pivot)。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"重定向已拒绝 → {newurl}", headers, fp)


_opener = urllib.request.build_opener(_NoRedirect)


def _pull(url: str, key: str) -> dict:
    """从暴露区固定 https URL 拉一份 JSON —— 硬化过的 outbound。返回解析后的 dict。"""
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ValueError(f"只允许 https,收到 {parts.scheme!r}")
    expect_host = parts.hostname               # pin 死:即便配置被改也只打这个 host
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    with _opener.open(req, timeout=TIMEOUT) as r:
        if urlsplit(r.geturl()).hostname != expect_host:   # 双保险:确认最终 host 没被换
            raise ValueError("响应 host 与预期不符")
        data = r.read(MAX_BYTES + 1)            # 至多读 MAX_BYTES+1,超出即判过大
    if len(data) > MAX_BYTES:
        raise ValueError(f"响应过大(> {MAX_BYTES} bytes),已拒绝")
    return json.loads(data.decode("utf-8"))


# ── 消毒原语:每工具复用 ─────────────────────────────────────────────────────────────
def _clean(s: object, n: int = 280) -> str:
    """消毒:转字符串 → 剥控制字符 → 折叠空白 → 截断。防 prompt-injection 的第一道(减面,非免疫)。"""
    txt = _CTRL.sub(" ", str(s if s is not None else ""))
    return re.sub(r"\s+", " ", txt).strip()[:n]


def _num(x: object) -> float:
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return 0.0


def _sanitize_rows(items: object, fields: dict, limit: int) -> list:
    """白名单提取 + 消毒一组行。fields = {字段名: ('text', 最长) | ('num', _)}。非 dict 行丢弃。"""
    rows = []
    for i, t in enumerate((items or [])[:limit], start=1):
        if not isinstance(t, dict):
            continue
        row = {"rank": i}
        for name, (kind, n) in fields.items():
            row[name] = _num(t.get(name)) if kind == "num" else _clean(t.get(name), n)
        rows.append(row)
    return rows


# ═══════════════════════════════════════════════════════════════════════════════════
# 工具区:加一个北京工具 = 复制一段(端点常量 + SCHEMA + @mcp.tool 函数)。不加容器。
# ═══════════════════════════════════════════════════════════════════════════════════

# ── 工具 1:idea-factory 当天 top-3 ──
TOP3_URL = os.environ["TOP3_URL"]            # https://idea.enjoyapier.cloud/api/top3
TOP3_KEY = os.environ["TOP3_KEY"]            # == 北京 .env 的 IDEA_TOP3_API_KEY
TOP3_FIELDS = {
    "title": ("text", 120),
    "one_liner": ("text", 280),
    "score": ("num", 0),
    "riskiest_assumption": ("text", 280),
    "cheap_experiment": ("text", 280),
}


@mcp.tool()
def idea_factory_top3() -> dict:
    """今天来自 idea-factory 的 top-3 精选创业 idea(已消毒·结构化)。

    返回 {date, count, top3:[{rank,title,one_liner,score,riskiest_assumption,cheap_experiment}]}。
    数据源 = 北京暴露区 idea-factory 的当天筛选榜;本代理只做白名单提取 + 文本消毒,不加判断。
    """
    raw = _pull(TOP3_URL, TOP3_KEY)
    top3 = _sanitize_rows(raw.get("top3"), TOP3_FIELDS, limit=3)
    return {"date": _clean(raw.get("date"), 20), "count": len(top3), "top3": top3}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
