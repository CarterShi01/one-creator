#!/usr/bin/env python3
"""OC 上下文门(gate-B,#1)。判据 = ① 当前目录是不是 OC 项目(有锚?`oc_project`,§3)→ **没锚硬静默**;
② 是 OC 项目时,默认看 board 有没有【活卡】(todo/ready/running/blocked),广播模式(OC_GATE_ANY_PROJECT)锚在即激活。
exit 0 = 激活(有活卡 / 广播模式锚在 / OC_SESSION=1);exit 1 = 静默。
供 4 个 hook 当门:gate-B 一旦失败,hook 直接退出 → 在非 OC / 已消费完的目录里和原生 CC 一样安静。
因为 session-start 也门控在此,所以"空队列彻底闭嘴"是 gate-B 的天然结果,不用额外逻辑。

- **opt-in / slug:锚驱动**(`oc_project.oc_slug`:OC_PROJECT env > `.oc/project` 锚 > 非 OC 项目)。
  没锚 = 硬静默(不查脑)。**不回落 git-remote/basename**(消除撞名误激活;docs/design/onboarding.md §3/§6)。
- 只读查 brain-mcp recall_board(view=list, slug),免费、无 LLM;**短超时(默认 3s)**,brain 不在也不拖慢启动。
  (注:recall_board 整板视图是 cockpit-only;founder 默认连 :8932 座舱即可。手面 :8930 取不到则 live=None→静默,可接受。)
- **TTL 缓存**(默认 60s,按 slug):多数启动一次文件读即返回,不每次都查。
- 测试:OC_GATE_FIXTURE=<json 文件>(内容同 recall_board 返回 {"cards":[{status}]})跳过真查询。
- env:OC_SESSION=1 显式覆盖激活;OC_GATE_TTL 缓存秒数;OC_GATE_TIMEOUT 查询超时秒数。
"""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oc_project import oc_slug, oc_dir  # noqa: E402 — 锚驱动判据,与 squad_gate 共用(docs/design/onboarding.md §3)

LIVE = {"todo", "ready", "running", "blocked"}


def _brain_url():
    try:
        cfg = json.load(open(os.path.expanduser("~/.claude.json"), encoding="utf-8"))
        return cfg.get("mcpServers", {}).get("brain-mcp", {}).get("url", "")
    except Exception:
        return ""


def _mcp_recall_board(url, slug, timeout):
    """极简 streamable-HTTP MCP 调用 recall_board(view=list, project=slug)。返回 dict 或 None。"""
    def post(payload, sid=None):
        hdr = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if sid:
            hdr["mcp-session-id"] = sid
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=hdr, method="POST")
        r = urllib.request.urlopen(req, timeout=timeout)
        sid2 = r.headers.get("mcp-session-id")
        ctype = (r.headers.get("Content-Type") or "").lower()
        msg = None
        if "text/event-stream" in ctype:
            for ln in r:
                ln = ln.decode("utf-8", "replace").strip()
                if ln.startswith("data:"):
                    c = ln[5:].strip()
                    if c and c != "[DONE]":
                        try:
                            msg = json.loads(c)
                            break
                        except Exception:
                            pass
        else:
            try:
                msg = json.loads(r.read().decode("utf-8", "replace"))
            except Exception:
                msg = None
        r.close()
        return sid2, msg
    try:
        sid, _ = post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                       "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                                  "clientInfo": {"name": "oc-gate", "version": "1"}}})
        try:
            post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, sid)
        except Exception:
            pass
        _, m = post({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                     "params": {"name": "recall_board", "arguments": {"view": "list", "project": slug}}}, sid)
    except Exception:
        return None
    if not m or "result" not in m:
        return None
    txt = "".join(c.get("text", "") for c in m["result"].get("content", []) if c.get("type") == "text")
    try:
        return json.loads(txt)
    except Exception:
        return None


def _live_count(slug, timeout):
    fx = os.environ.get("OC_GATE_FIXTURE")
    if fx:
        try:
            data = json.load(open(fx, encoding="utf-8"))
        except Exception:
            return None
    else:
        url = _brain_url()
        if not url:
            return None
        data = _mcp_recall_board(url, slug, timeout)
        if data is None:
            return None
    return sum(1 for c in data.get("cards", []) if c.get("status") in LIVE)


def main():
    if os.environ.get("OC_SESSION") == "1":
        return 0
    # opt-in = 锚存在(docs/design/onboarding.md §3)。没锚 = 非 OC 项目 → 硬静默:
    # 不解析 slug 启发式、不查脑、不注入。彻底消除"撞名误激活"与非 OC 目录的脑往返。
    slug = oc_slug()
    if not slug:
        return 1
    # OC_GATE_ANY_PROJECT=1:广播模式 —— 锚在即激活,**不查板**(学习回流"日常非卡也提醒"用它)。
    if os.environ.get("OC_GATE_ANY_PROJECT") == "1":
        return 0
    # 默认模式:锚在 + 看本项目有没有活卡(查板)→ 有则激活,空队列/板不可达则静默。
    ttl = int(os.environ.get("OC_GATE_TTL", "60"))
    timeout = float(os.environ.get("OC_GATE_TIMEOUT", "3"))
    now = int(time.time())
    _ocd = oc_dir(slug)                                       # ADR 0041:per-project 缓存住 <repo>/.oc/
    cache = os.path.join(_ocd, "gate.json") if _ocd else None  # None=无匹配锚 → 不缓存(读写 try/except 已容 None)
    if not os.environ.get("OC_GATE_FIXTURE"):
        try:
            c = json.load(open(cache, encoding="utf-8"))
            if now - int(c.get("ts", 0)) < ttl:  # 缓存存在 = 上次板可达
                return 0 if int(c.get("live", 0)) > 0 else 1
        except Exception:
            pass
    live = _live_count(slug, timeout)
    if live is None:
        return 1  # brain 够不到 / 板不存在 → 静默,绝不拖垮/挡住 plain CC
    try:
        json.dump({"ts": now, "live": live}, open(cache, "w", encoding="utf-8"))
    except Exception:
        pass
    return 0 if live > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
