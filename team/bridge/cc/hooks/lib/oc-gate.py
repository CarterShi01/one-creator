#!/usr/bin/env python3
"""OC 上下文门(gate-B,#1)。判据 = 当前目录解析出的 board 有没有【活卡】
(todo/ready/running/blocked)。exit 0 = 激活(有活卡,或 OC_SESSION=1);exit 1 = 静默。
供 4 个 hook 当门:gate-B 一旦失败,hook 直接退出 → 在非 OC / 已消费完的目录里和原生 CC 一样安静。
因为 session-start 也门控在此,所以"空队列彻底闭嘴"是 gate-B 的天然结果,不用额外逻辑。

- slug 解析:.oc-project marker > git remote 仓名 > cwd basename(脑侧 project.py 是权威;这里够用的启发式)。
- 只读查 brain-mcp recall_board(view=list, slug),免费、无 LLM;**短超时(默认 3s)**,brain 不在也不拖慢启动。
  (注:recall_board 整板视图是 cockpit-only;founder 默认连 :8932 座舱即可。手面 :8930 取不到则 live=None→静默,可接受。)
- **TTL 缓存**(默认 60s,按 slug):多数启动一次文件读即返回,不每次都查。
- 测试:OC_GATE_FIXTURE=<json 文件>(内容同 recall_board 返回 {"cards":[{status}]})跳过真查询。
- env:OC_SESSION=1 显式覆盖激活;OC_GATE_TTL 缓存秒数;OC_GATE_TIMEOUT 查询超时秒数。
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

LIVE = {"todo", "ready", "running", "blocked"}


def _slug():
    d = os.getcwd().rstrip("/") or "/"
    marker = os.path.join(d, ".oc-project")
    if os.path.isfile(marker):
        try:
            v = open(marker, encoding="utf-8").read().strip().splitlines()
            if v and v[0].strip():
                return v[0].strip()
        except Exception:
            pass
    try:  # git remote 仓名(对齐 project.py 的 remote 档)
        o = subprocess.run(["git", "config", "--get", "remote.origin.url"],
                           capture_output=True, text=True, timeout=2)
        url = (o.stdout or "").strip()
        if url:
            name = url.rstrip("/").split("/")[-1]
            if name.endswith(".git"):
                name = name[:-4]
            if name:
                return name
    except Exception:
        pass
    return os.path.basename(d) or ""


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
    slug = _slug()
    if not slug:
        return 1
    # OC_GATE_ANY_PROJECT=1:广播模式 —— 只要这是个 OC 项目(board 可达)就激活,**不要求有活卡**。
    # 学习回流的"日常非卡也提醒"用它;默认仍是"有活卡才激活"(板可达 + live>0),非 OC 目录静默。
    any_proj = os.environ.get("OC_GATE_ANY_PROJECT") == "1"
    ttl = int(os.environ.get("OC_GATE_TTL", "60"))
    timeout = float(os.environ.get("OC_GATE_TIMEOUT", "3"))
    now = int(time.time())
    cache = os.path.expanduser(f"~/.oc-gate-{slug}.json")
    if not os.environ.get("OC_GATE_FIXTURE"):
        try:
            c = json.load(open(cache, encoding="utf-8"))
            if now - int(c.get("ts", 0)) < ttl:  # 缓存存在 = 上次板可达
                return 0 if (any_proj or int(c.get("live", 0)) > 0) else 1
        except Exception:
            pass
    live = _live_count(slug, timeout)
    if live is None:
        return 1  # brain 够不到 / 板不存在 → 静默,绝不拖垮/挡住 plain CC
    try:
        json.dump({"ts": now, "live": live}, open(cache, "w", encoding="utf-8"))
    except Exception:
        pass
    return 0 if (any_proj or live > 0) else 1


if __name__ == "__main__":
    sys.exit(main())
