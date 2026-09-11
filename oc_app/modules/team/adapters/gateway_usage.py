#!/usr/bin/env python3
"""AgentGateway MCP metrics adapter for Team usage.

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
import math
import sys
import urllib.request

from . import usage as oc_usage

DEFAULT_URL = "http://oc-agentgateway:15020/metrics"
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
        value = float(m.group('val'))
        if not math.isfinite(value) or value < 0 or not value.is_integer():
            raise ValueError('invalid gateway counter')
        agg[server] = agg.get(server, 0) + int(value)
    return agg


def _fetch(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def scrape(url=None, *, store, source=None, text=None):
    """Fetch outside transaction, then commit delta+cursor with pre-fetch CAS."""
    try:
        if not source or (text is None and not url):
            raise ValueError('gateway stable source/endpoint not configured')
        observed = store.cursor(source)
        current = parse(_fetch(url) if text is None else text)
        return store.counters(source=source, observed=observed, current=current, kind='mcp', hand='*')
    except Exception:
        store.warning(replayable=True)
        return {'__error__': 'gateway collection failed; cursor retained'}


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

    from oc_app.tests.team_sql_fixture import fixture
    with fixture() as runtime:
        store = oc_usage.UsageStore(factory=runtime.relational)
        chk("首次 delta = 全量(lark 7 playwright 4)", scrape(text=txt, store=store, source='gateway:test') == {"lark": 7, "playwright": 4})
        chk("再抓无变化 → delta 空", scrape(text=txt, store=store, source='gateway:test') == {})
        txt2 = txt.replace('resource="im_send"} 5', 'resource="im_send"} 9')
        chk("增量:lark +4(im_send 5→9)", scrape(text=txt2, store=store, source='gateway:test') == {"lark": 4})
        txt3 = 'agentgateway_mcp_requests_total{method="tools/call",server="lark",resource="im_send"} 1\n'
        chk("counter reset(变小)→ 从 0 记(lark 1)", scrape(text=txt3, store=store, source='gateway:test') == {"lark": 1})
        chk("台账聚合正确(lark 7+4+1=12,playwright 4)", store.usage_counts() == {"lark": 12, "playwright": 4})
        from unittest.mock import patch
        with patch(__name__ + '._fetch', side_effect=OSError('offline fixture')):
            chk("gateway 不可达 → 优雅返回 __error__", "__error__" in scrape(store=store, source='gateway:test', url=DEFAULT_URL))
    print("\n" + ("== gateway_scrape selftest PASS ==" if ok else "== gateway_scrape selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    raise SystemExit('Use the configured oc_app.hosts.workers.team_usage host')
