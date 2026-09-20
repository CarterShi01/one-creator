#!/usr/bin/env python3
"""Pure-stdlib checks for RSS item mapping and Hermes submission."""

import io
import json
import os
import sys
import tempfile
import time
from xml.etree import ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import poller as P  # noqa: E402

_fails = []


def check(condition, message):
    print(("✓ " if condition else "✗ ") + message)
    if not condition:
        _fails.append(message)


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><item>
  <title>新视频：聊聊一人公司的 AI 操作系统</title>
  <link>https://www.bilibili.com/video/BV1xx411c7mD</link>
  <guid>https://www.bilibili.com/video/BV1xx411c7mD</guid>
  <description>&lt;p&gt;本期讲系统设计，也参考 https://example.com/ref &lt;/p&gt;</description>
</item><item><title>短</title><description>x</description></item></channel></rss>"""


def entries():
    result = []
    for element in ET.fromstring(SAMPLE_RSS).iter("item"):
        def text(tag):
            child = element.find(tag)
            return child.text if child is not None and child.text else ""
        result.append({
            "title": text("title"), "link": text("link"),
            "guid": text("guid"), "summary": text("description"),
            "published_parsed": time.strptime("2026-06-23 08:00:00", "%Y-%m-%d %H:%M:%S"),
        })
    return result


class Response(io.BytesIO):
    status = 202

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


def test_mapping_and_envelope():
    guid, item = P.map_entry(entries()[0], "bilibili-某UP主")
    check(guid == "https://www.bilibili.com/video/BV1xx411c7mD", "feed guid 保持稳定")
    check(item["msg_id"].startswith("rss-") and len(item["msg_id"]) == 24, "生成稳定 transport event id")
    check("聊聊一人公司" in item["text"] and "本期讲" in item["text"], "标题和摘要完成规范化")
    check(item["links"][0].startswith("https://www.bilibili.com"), "保留原始证据链接")
    envelope = P.transport_envelope(item)
    check(envelope["transport"] == "rsshub" and envelope["event_type"] == "feed_item", "构造 RSSHub transport envelope")
    check(envelope["transport_event_id"] == item["msg_id"] and envelope["payload"] == item, "原始 payload 完整交给 Officer")
    check(envelope["occurred_at"].endswith("+00:00"), "事件时间使用 UTC ISO-8601")


def test_submission_contract():
    _, item = P.map_entry(entries()[0], "feed-a")
    captured = []

    def open_request(request, timeout):
        captured.append((request, timeout))
        return Response(b'{"accepted":true,"envelope_id":"inbound_123"}')

    result = P.submit_item(item, endpoint="http://information:8646", api_key="secret", opener=open_request)
    request, timeout = captured[0]
    body = json.loads(request.data)
    check(result["envelope_id"] == "inbound_123", "只在 Hermes 返回 durable acceptance 后成功")
    check(request.full_url == "http://information:8646/information/inbound", "请求 Information Hermes transport endpoint")
    check(request.headers["Authorization"] == "Bearer secret" and timeout == 15, "使用独立凭据和有界超时")
    check(body["transport"] == "rsshub" and "information_event_id" not in body, "连接器不创建 OC Information Event")


def test_state_and_parser():
    check(P.configured_state_dir({"RSSHUB_STATE_DIR": "/state"}) == "/state",
          "生产状态目录可与只读代码挂载分离")
    _, short = P.map_entry(entries()[1], "feed-a")
    check(not P.is_processable(short), "无链接短内容不会进入 Hermes")
    raw = """feeds:\n  - name: bili\n    url: http://rsshub:1200/bilibili/user/dynamic/123\n  - name: reddit\n    url: 'http://rsshub:1200/reddit/r/LocalLLaMA'\n"""
    check(P._parse_feeds_minimal(raw) == [
        ("bili", "http://rsshub:1200/bilibili/user/dynamic/123"),
        ("reddit", "http://rsshub:1200/reddit/r/LocalLLaMA"),
    ], "无 PyYAML 时仍可解析 feed 配置")
    with tempfile.TemporaryDirectory() as root:
        old_dir, old_path = P.STATE_DIR, P.SEEN_PATH
        P.STATE_DIR, P.SEEN_PATH = os.path.join(root, ".state"), os.path.join(root, ".state", "seen.json")
        try:
            P.save_seen({"g1", "g2"})
            check(P.load_seen() == {"g1", "g2"}, "接受成功后的 seen 状态可恢复")
        finally:
            P.STATE_DIR, P.SEEN_PATH = old_dir, old_path


def main():
    test_mapping_and_envelope()
    test_submission_contract()
    test_state_and_parser()
    if _fails:
        print(f"❌ {len(_fails)} 项失败")
        return 1
    print("✅ RSSHub → Information Hermes contract PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
