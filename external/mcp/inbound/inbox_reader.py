"""inbound · inbox_reader — 入站感知的【只读读取器】(ADR 0042,IM-无关)。

LangBot 哑管前门(及未来任何 IM connector)把转发进来的素材写成 `<msg_id>.json` 落进共享 inbox;
消费者落卡后把它**归档**到 `_processed/`(不删)。于是 inbox + _processed 天然是一份**留存的入站日志**。
本模块只读地查它,供上层 MCP 工具回答「某个 IM 群最近有什么消息」——把单向 push 管线补上 pull 召回面。

承重墙 = connector 写的 plain-JSON,工具/IM 无关;本模块零模型、纯 stdlib、只读(不落卡、不改文件)。
落卡仍是 oc_inbox_consume.py 的事(push 路径),本模块只回看历史(pull 路径),两者互不耦合。

为什么不在 brain-mcp 里:brain-mcp 是【外部手 + 创始人座舱】的面(ADR 0009:Hermes 不消费它)。要让
**Hermes(脑)本体**在对话里感知入站,得是一个 Hermes 可注册、手也可配的【外围 MCP】(同 lark/asr-tts)。

inbox JSON 约定(connector 写,见 external/mcp/langbot/):
  {"msg_id","text","sender","chat_id","is_group","links":[...],"ts": <epoch int>}
"""
import glob
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))

# 共享给 push 消费者(oc_inbox_consume)与 pull 服务(server):URL 抽取一处定义。
URL_RE = re.compile(r"https?://[^\s<>\"'，。、]+")


def first_url(item):
    """从一条 inbox item 抽第一个链接:优先 links[0],回退正文里第一个 URL。"""
    if item.get("links"):
        return item["links"][0]
    m = URL_RE.search(item.get("text") or "")
    return m.group(0) if m else ""


def inbox_dir():
    base = os.environ.get("OC_LARK_INBOX")
    if not base:
        base = ("/one-creator-inbox" if os.path.isdir("/one-creator-inbox")
                else os.path.join(HERE, "..", "langbot", "inbox"))
    return os.path.abspath(os.path.expanduser(base))


def _iter_items(d):
    """产出 (status, item dict)。pending = 还没落卡;processed = 已落卡归档。两者都算入站历史。"""
    for status, pat in (("pending", os.path.join(d, "*.json")),
                        ("processed", os.path.join(d, "_processed", "*.json"))):
        for path in glob.glob(pat):
            try:
                with open(path, encoding="utf-8") as f:
                    item = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(item, dict):
                yield status, item


def _iso(ts):
    try:
        ts = int(ts or 0)
    except (TypeError, ValueError):
        ts = 0
    if ts <= 0:
        return ""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def _shape(status, item):
    return {
        "ts": int(item.get("ts") or 0),
        "when": _iso(item.get("ts")),
        "group": str(item.get("chat_id") or ""),
        "sender": str(item.get("sender") or ""),
        "text": (item.get("text") or "")[:500],
        "links": item.get("links") or [],
        "msg_id": str(item.get("msg_id") or ""),
        "status": status,  # pending=未落卡 / processed=已落卡分析
    }


def recent(group=None, since_hours=None, query=None, limit=30):
    """某个 IM 群(或全部)最近的入站素材,按时间倒序。
    group: connector 的群 id(飞书 chat_id;留空=所有群)· since_hours: 只看近 N 小时
    · query: 文本子串过滤 · limit: 上限。
    """
    d = inbox_dir()
    if not os.path.isdir(d):
        return {"error": "inbox-not-mounted", "root": d,
                "hint": "本服务需挂 LangBot inbox 卷(OC_LARK_INBOX);见 ADR 0042 / README 部署节。"}
    g = (group or "").strip()
    q = (query or "").strip().lower()
    cutoff = None
    if since_hours:
        try:
            cutoff = time.time() - float(since_hours) * 3600
        except (TypeError, ValueError):
            cutoff = None
    rows = []
    for status, item in _iter_items(d):
        r = _shape(status, item)
        if g and r["group"] != g:
            continue
        if cutoff is not None and r["ts"] > 0 and r["ts"] < cutoff:
            continue
        if q and q not in r["text"].lower():
            continue
        rows.append(r)
    rows.sort(key=lambda r: r["ts"], reverse=True)
    total = len(rows)
    rows = rows[: int(limit or 30)]
    return {"root": d, "group": g or "(all)", "count": len(rows), "total_matched": total,
            "items": rows}


def groups(limit=50):
    """入站日志按群汇总:每个群 id 的条数 + 最近一条时间。回答「哪些群有动静」。"""
    d = inbox_dir()
    if not os.path.isdir(d):
        return {"error": "inbox-not-mounted", "root": d,
                "hint": "本服务需挂 LangBot inbox 卷(OC_LARK_INBOX);见 ADR 0042 / README 部署节。"}
    agg = {}
    for status, item in _iter_items(d):
        gid = str(item.get("chat_id") or "")
        ts = int(item.get("ts") or 0)
        a = agg.setdefault(gid, {"group": gid, "count": 0, "latest_ts": 0})
        a["count"] += 1
        if ts > a["latest_ts"]:
            a["latest_ts"] = ts
    out = sorted(agg.values(), key=lambda a: a["latest_ts"], reverse=True)[: int(limit or 50)]
    for a in out:
        a["latest"] = _iso(a["latest_ts"])
    return {"root": d, "count": len(out), "groups": out}
