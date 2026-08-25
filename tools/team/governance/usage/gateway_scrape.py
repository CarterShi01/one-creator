#!/usr/bin/env python3
"""agentgateway MCP usage → oc_usage.

Scrapes agentgateway's Prometheus counter, aggregating tool calls by server (the
mcp resource name), and records the delta against last time into oc_usage. A
counter going down (a gateway restart) is treated as starting over from zero.
Runs periodically.

Platform neutral: every hand's leaf-mcp calls going through the gateway are
counted here. System/general-purpose mcp servers that connect directly over
stdio, never through the gateway, are not counted here at all.

Usage:
  gateway_scrape.py                 # scrape the default gateway
  gateway_scrape.py <metrics-url>
  gateway_scrape.py --selftest
"""
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = HERE
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
sys.path.insert(0, _TEAM)
_REPO = os.path.dirname(os.path.dirname(_TEAM))
if _REPO not in sys.path:
    sys.path.append(_REPO)
import usage as oc_usage  # noqa: E402
from storage import paths as oc_paths  # noqa: E402

DEFAULT_URL = os.environ.get("OC_AGENTGATEWAY_METRICS", "http://oc-agentgateway:15020/metrics")
STATE_NAME = "gateway-usage-state.json"
_LINE = re.compile(r'^agentgateway_mcp_requests_total\{(?P<labels>[^}]*)\}\s+(?P<val>[0-9.eE+]+)')


def _labels(s):
    return dict(re.findall(r'(\w+)="([^"]*)"', s))


def parse(text):
    """Prometheus text → {server: total tools/call count}."""
    agg = {}
    for line in text.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        lab = _labels(m.group("labels"))
        if lab.get("method") != "tools/call":
            continue
        server = lab.get("server")
        if not server or server == "unknown":
            continue
        try:
            agg[server] = agg.get(server, 0) + int(float(m.group("val")))
        except ValueError:
            continue
    return agg


def _fetch(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def scrape(url=None, state_path=None, hermes_home=None, text=None, usage_path=None):
    """One scrape, recording the delta into oc_usage. Returns {server: delta}, or an
    error entry when the gateway is unreachable."""
    if text is None:
        try:
            text = _fetch(url or DEFAULT_URL)
        except Exception as e:  # noqa: BLE001
            return {"__error__": f"{type(e).__name__}: {e}"}
    cur = parse(text)
    sp = state_path or oc_paths.oc_ledger(STATE_NAME, ensure_dir=True)
    last = {}
    if os.path.isfile(sp):
        try:
            last = json.load(open(sp, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            last = {}
    deltas = {}
    for server, total in cur.items():
        prev = int(last.get(server, 0))
        delta = total - prev if total >= prev else total   # a counter reset records from zero
        if delta > 0:
            oc_usage.record(server, kind="mcp", hand="*", count=delta, path=usage_path)
            deltas[server] = delta
    try:
        json.dump(cur, open(sp, "w", encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
    return deltas


def _selftest():
    import tempfile
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    txt = (
        'agentgateway_mcp_requests_total{method="initialize",server="unknown",resource="unknown"} 3\n'
        'agentgateway_mcp_requests_total{method="tools/list",server="unknown",resource="unknown"} 2\n'
        'agentgateway_mcp_requests_total{method="tools/call",server="lark",resource="im_send"} 5\n'
        'agentgateway_mcp_requests_total{method="tools/call",server="lark",resource="doc_get"} 2\n'
        'agentgateway_mcp_requests_total{method="tools/call",server="playwright",resource="browser_click"} 4\n'
    )
    chk("parse:只取 tools/call + 按 server 聚合(lark=7 playwright=4,unknown 排除)",
        parse(txt) == {"lark": 7, "playwright": 4})

    sp = os.path.join(tempfile.mkdtemp(), STATE_NAME)
    up = os.path.join(tempfile.mkdtemp(), "u.jsonl")
    json.dump({}, open(sp, "w"))
    chk("首次 delta = 全量(lark 7 playwright 4)", scrape(text=txt, state_path=sp, usage_path=up) == {"lark": 7, "playwright": 4})
    chk("再抓无变化 → delta 空", scrape(text=txt, state_path=sp, usage_path=up) == {})
    txt2 = txt.replace('resource="im_send"} 5', 'resource="im_send"} 9')   # lark im_send +4
    chk("增量:lark +4(im_send 5→9)", scrape(text=txt2, state_path=sp, usage_path=up) == {"lark": 4})
    txt3 = 'agentgateway_mcp_requests_total{method="tools/call",server="lark",resource="im_send"} 1\n'
    chk("counter reset(变小)→ 从 0 记(lark 1)", scrape(text=txt3, state_path=sp, usage_path=up) == {"lark": 1})
    chk("台账聚合正确(lark 7+4+1=12,playwright 4)", oc_usage.usage_counts(path=up) == {"lark": 12, "playwright": 4})
    chk("gateway 不可达 → 优雅返回 __error__", "__error__" in scrape(url="http://127.0.0.1:1/metrics", state_path=sp, usage_path=up))
    print("\n" + ("== gateway_scrape selftest PASS ==" if ok else "== gateway_scrape selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    arg = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None
    print(json.dumps(scrape(arg), ensure_ascii=False))
