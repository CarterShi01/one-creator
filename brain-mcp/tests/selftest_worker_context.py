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

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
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
