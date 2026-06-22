#!/usr/bin/env python3
"""selftest_inbound — inbox_reader(入站只读召回,ADR 0042)单测,纯 stdlib、临时目录。

守:① recent 按时间倒序 + group/since/query 过滤;② groups 汇总;③ inbox 不存在→优雅报错;
④ pending 与 _processed 都算入站历史;⑤ 坏 JSON 跳过不崩。
注:server.py 的 MCP wiring 不在此测(需 mcp 包);本测覆盖全部读取/过滤逻辑(MCP 工具只是薄包装)。
"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inbox_reader as R  # noqa: E402

_results = []


def check(name, ok, detail=""):
    _results.append(bool(ok))
    print(("✅" if ok else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _write(d, name, obj, sub=None):
    path = os.path.join(d, sub, name) if sub else os.path.join(d, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


def main():
    now = int(time.time())
    with tempfile.TemporaryDirectory() as d:
        os.environ["OC_LARK_INBOX"] = d
        _write(d, "m1.json", {"msg_id": "m1", "text": "抖音增长钩子", "chat_id": "A",
                              "sender": "u1", "links": ["https://v.douyin.com/x"], "ts": now})
        _write(d, "m2.json", {"msg_id": "m2", "text": "公众号 私域运营", "chat_id": "B",
                              "sender": "u2", "links": [], "ts": now - 3 * 3600})
        _write(d, "m3.json", {"msg_id": "m3", "text": "视频号 裂变增长 案例", "chat_id": "A",
                              "sender": "u3", "links": [], "ts": now - 30 * 3600}, sub="_processed")
        with open(os.path.join(d, "bad.json"), "w", encoding="utf-8") as f:
            f.write("{not json")

        r = R.recent()
        check("recent 收 3 条(坏 JSON 跳过)", r.get("count") == 3, str(r.get("count")))
        order = [x["msg_id"] for x in r["items"]]
        check("按时间倒序(m1>m2>m3)", order == ["m1", "m2", "m3"], str(order))
        check("pending/processed 状态正确",
              r["items"][0]["status"] == "pending" and r["items"][2]["status"] == "processed")

        ra = R.recent(group="A")
        check("group=A → 2 条", ra.get("count") == 2 and all(x["group"] == "A" for x in ra["items"]))

        rs = R.recent(since_hours=5)
        ids = {x["msg_id"] for x in rs["items"]}
        check("since_hours=5 排除 30h 前的 m3", "m3" not in ids and "m1" in ids, str(ids))

        rq = R.recent(query="裂变")
        check("query=裂变 → 命中 m3", rq.get("count") == 1 and rq["items"][0]["msg_id"] == "m3")

        g = R.groups()
        gmap = {x["group"]: x["count"] for x in g["groups"]}
        check("groups 汇总 A=2 B=1", gmap.get("A") == 2 and gmap.get("B") == 1, str(gmap))
        check("groups 按最近排序(A 在前)", g["groups"][0]["group"] == "A")
        check("links 透传", r["items"][0]["links"] == ["https://v.douyin.com/x"])

    os.environ["OC_LARK_INBOX"] = "/nonexistent-oc-inbox-xyz"
    err = R.recent()
    check("inbox 不存在→error 不崩", err.get("error") == "inbox-not-mounted", str(err.get("error")))

    ok, n = sum(_results), len(_results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ inbox_reader:过滤/排序/汇总/容错 —— sound。")


if __name__ == "__main__":
    main()
