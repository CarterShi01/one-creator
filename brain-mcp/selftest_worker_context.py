#!/usr/bin/env python3
"""Offline selftest — brain-mcp kanban_get() reuses native build_worker_context (so the
bridge CC reads the IDENTICAL 6-item brief a native LLM worker gets) + attachment_get()
closes the remote-hand attachment gap. No network / no model.

Run:  OC_HERMES_SRC=$(pwd)/vendor/hermes-agent python3 brain-mcp/selftest_worker_context.py
"""
import os
import sys
import tempfile
import shutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kanban_tools as K  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "kanban.db")
    kb.connect(kb.Path(db)).close()  # init schema

    # ── 1. PARENT 卡:create → claim → complete(写 result + summary = handoff)──
    p = K.create("做安全审计", assignee="security-leader", db_path=db)["id"]
    prid = K.claim(p, db_path=db)["run_id"]
    K.complete(p, result="PARENT_RESULT_审计结论X", summary="PARENT_SUMMARY_发现3个高危",
               expected_run_id=prid, db_path=db)

    # ── 2. CHILD 卡:链到 parent(模拟 cto/leader→dev 的多级派卡)──
    c = K.create("修复高危", assignee="security-dev", body="CHILD_BODY_按父卡结论修", db_path=db)["id"]
    with K._open(None, db) as conn:
        kb.link_tasks(conn, p, c)

    # ── 3. get(child) 的 context 复用 build_worker_context,且天然带 parent handoff ──
    g = K.get(c, db_path=db)
    check("get 返回 context 字段(复用原生 build_worker_context)",
          isinstance(g.get("context"), str) and len(g["context"]) > 50)
    check("context 含子卡 body", "CHILD_BODY_按父卡结论修" in g["context"])
    check("★context 含 parent handoff(卡间信息传递)",
          "PARENT_SUMMARY" in g["context"] or "PARENT_RESULT" in g["context"],
          detail="多级派卡的 summary 自动往下传")
    check("context 含卡号 + assignee", c in g["context"] and "security-dev" in g["context"])
    check("结构化 parents 字段保留(back-compat)", any(pp["id"] == p for pp in g["parents"]))

    # ── Sprint 1.B:cache_control hint(Tier S 省 input cost,Anthropic prompt cache 钩子)──
    check("get 返回 cache_control 字段(ephemeral hint,prompt cache 接入点)",
          g.get("cache_control") == {"type": "ephemeral"},
          f"cache_control={g.get('cache_control')!r}")

    # ── Sprint 2.F+S2:指针化 handoff 端到端(命题 1)──
    # 父卡 PARENT2 用 K.complete 带 metadata(模拟 bridge 透传)→ 子卡 build_worker_context
    # 第 4 段含 _metadata_: {confidence, evidence_refs}(原生输出格式)。
    p2 = K.create("S2 父卡:指针化 handoff", assignee="researcher", db_path=db)["id"]
    p2rid = K.claim(p2, db_path=db)["run_id"]
    p2_evidence = ["git://monge-ai@a1b2c3d", "kanban://card-X/attachment/data.csv"]
    r = K.complete(p2, result="结论:热点是怀旧不是养生",
                   summary="50 条数据里 37 条养生被划走、13 条怀旧进收藏夹",
                   metadata={"confidence": 0.85, "evidence_refs": p2_evidence},
                   expected_run_id=p2rid, db_path=db)
    check("K.complete 接受 metadata 字段(不破签名)", r.get("ok") is True)

    c2 = K.create("S2 子卡:写文案", assignee="content-writer", body="参考父卡结论写", db_path=db)["id"]
    with K._open(None, db) as conn:
        kb.link_tasks(conn, p2, c2)
    g2 = K.get(c2, db_path=db)
    # build_worker_context 第 4 段输出格式:`_metadata_: \`{json}\``(kanban_db.py:7019)
    check("★子卡 context 含父 confidence 透传(指针化 handoff trace)",
          '"confidence"' in g2["context"] and '0.85' in g2["context"],
          f"context 含 metadata 段: {'_metadata_' in g2['context']}")
    check("★子卡 context 含父 evidence_refs(子按需 lazy-load)",
          all(ref in g2["context"] for ref in p2_evidence))
    check("子卡 context 同时含 summary(显式区别于 result)",
          "37 条养生被划走" in g2["context"])

    # ── bridge 透传 e2e:K.signal 带 confidence/evidence_refs → bridge tick 收 sig=done →
    #    K.complete 带 metadata → kb.complete_task → 子卡读到 ──
    import bridge as BR  # noqa: PLC0415 — local import for selftest only
    p3 = K.create("S2 bridge 透传:父", assignee="researcher", db_path=db)["id"]
    p3rid = K.claim(p3, db_path=db)["run_id"]
    K.signal(p3, p3rid, "done", result="结论X", summary="精简X",
             confidence=0.92, evidence_refs=["git://repo@deadbeef"], db_path=db)
    # bridge.tick(heartbeat=False) 读 signal → K.complete 透传 metadata
    action, _detail = BR.tick(p3, p3rid, db_path=db, heartbeat=False)
    check("bridge tick 完成 sig=done", action == "completed")
    c3 = K.create("S2 bridge 透传:子", assignee="content-writer", body="读父", db_path=db)["id"]
    with K._open(None, db) as conn:
        kb.link_tasks(conn, p3, c3)
    g3 = K.get(c3, db_path=db)
    check("★bridge 透传 confidence 到子卡 context", '0.92' in g3["context"])
    check("★bridge 透传 evidence_refs 到子卡 context", "git://repo@deadbeef" in g3["context"])
    check("bridge 透传 summary 到子卡 context", "精简X" in g3["context"])

    # ── 4. 附件:写 blob + add_attachment → get 列出(无绝对路径)→ attachment_get 取内容 ──
    att = os.path.join(tmp, "spec.txt")
    open(att, "w", encoding="utf-8").write("ATTACHMENT_CONTENT_附件正文")
    with K._open(None, db) as conn:
        kb.add_attachment(conn, c, filename="spec.txt", stored_path=att,
                          content_type="text/plain", size=os.path.getsize(att), uploaded_by="founder")
    g2 = K.get(c, db_path=db)
    check("get 列出 attachments(filename/type/size)",
          any(a["filename"] == "spec.txt" for a in g2["attachments"]))
    check("get 的 attachments 不泄露脑侧绝对路径",
          all("stored_path" not in a for a in g2["attachments"]))
    a = K.attachment_get(c, "spec.txt", db_path=db)
    check("★attachment_get 取到文本内容(远程缺口解法)",
          a.get("content") == "ATTACHMENT_CONTENT_附件正文" and a.get("encoding") == "utf-8")

    # 二进制 → base64
    binp = os.path.join(tmp, "img.bin")
    open(binp, "wb").write(b"\x89PNG\x00\xff\xfe")
    with K._open(None, db) as conn:
        kb.add_attachment(conn, c, filename="img.bin", stored_path=binp, content_type="image/png",
                          size=os.path.getsize(binp), uploaded_by="founder")
    ab = K.attachment_get(c, "img.bin", db_path=db)
    check("attachment_get 二进制→base64", ab.get("encoding") == "base64" and bool(ab.get("content")))

    # 优雅报错:blob 丢失 / 不存在的附件 → error 不崩
    os.remove(binp)
    check("attachment_get blob 丢失→响亮 error", "error" in K.attachment_get(c, "img.bin", db_path=db))
    check("attachment_get 不存在的附件→error", "error" in K.attachment_get(c, "nope.txt", db_path=db))

    # 超限保护
    big = os.path.join(tmp, "big.txt")
    open(big, "w").write("x" * 100)
    with K._open(None, db) as conn:
        kb.add_attachment(conn, c, filename="big.txt", stored_path=big, size=100, uploaded_by="f")
    check("attachment_get 超 max_bytes→error(不撑爆 MCP)",
          "error" in K.attachment_get(c, "big.txt", db_path=db, max_bytes=10))

    shutil.rmtree(tmp, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    print("✅ bridge CC 现在读到与原生 LLM worker 全等的 6 项 context;附件远程缺口经 MCP 流式取解决"
          if ok == n else "❌ 有失败")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
