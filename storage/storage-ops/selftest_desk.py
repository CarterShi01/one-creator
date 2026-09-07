#!/usr/bin/env python3
"""Adversarial checks for Central Desk's filesystem core."""

from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest import mock


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.desk import (Desk, DeskAuditError, DeskConflict, DeskNotFound, DeskQuotaExceeded,
                          desk_ref, parse_desk_ref)  # noqa: E402
from storage.adapters.filesystem import UnsafePath  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    def rejects(name, error, fn):
        try:
            fn()
        except error:
            check(name, True)
        else:
            check(name, False)

    events = []
    with tempfile.TemporaryDirectory(prefix="oc-desk-") as tmp:
        root = Path(tmp) / "carter"
        desk = Desk(root, "carter", quota_bytes=128,
                    max_file_bytes=96, free_reserve_bytes=0, audit=events.append)

        check("desk ref 对 Unicode 路径可逆",
              parse_desk_ref(desk_ref("carter", "资料/图 1.png")) ==
              ("carter", "资料/图 1.png"))
        desk.mkdir("资料/子目录")
        first = desk.write("资料/hello.txt", b"hello")
        check("首次写入返回强 etag", first["etag"].startswith("sha256:"))
        read = desk.read("资料/hello.txt", byte_budget=3)
        check("byte budget 截断且披露", read["data"] == b"hel" and read["truncated"]
              and read["size"] == 5, read)
        check("list 稳定看见文件与目录",
              [row["name"] for row in desk.list("资料")] == ["hello.txt", "子目录"])

        rejects("覆盖必须带 etag", DeskConflict,
                lambda: desk.write("资料/hello.txt", b"new"))
        rejects("陈旧 etag 拒绝且旧文件不变", DeskConflict,
                lambda: desk.write("资料/hello.txt", b"new", expected_etag="sha256:stale"))
        check("冲突后旧内容完整", desk.read("资料/hello.txt")["data"] == b"hello")
        second = desk.write("资料/hello.txt", b"new", expected_etag=first["etag"])
        check("正确 CAS 覆盖成功", desk.read("资料/hello.txt")["data"] == b"new")

        # Two Desk handles stand in for two Brain instances; cross-instance flock
    # plus CAS must let exactly one through.
        peer = Desk(root, "carter", quota_bytes=128, max_file_bytes=96,
                    free_reserve_bytes=0)
        race_start = second["etag"]
        outcomes = []

        def race(writer, payload):
            try:
                writer.write("资料/hello.txt", payload, expected_etag=race_start)
                outcomes.append("ok")
            except DeskConflict:
                outcomes.append("conflict")

        t1 = threading.Thread(target=race, args=(desk, b"hand-a"))
        t2 = threading.Thread(target=race, args=(peer, b"hand-b"))
        t1.start(); t2.start(); t1.join(); t2.join()
        check("两个 Hand 持同一旧 etag 时恰好一个成功",
              sorted(outcomes) == ["conflict", "ok"], outcomes)
        raced = desk.stat("资料/hello.txt")

        with mock.patch("storage.desk.os.replace", side_effect=OSError("injected replace failure")):
            rejects("原子 replace 失败会响亮报错", OSError,
                    lambda: desk.write("资料/hello.txt", b"half",
                                       expected_etag=raced["etag"]))
        check("replace 失败后原文件仍完整",
              desk.read("资料/hello.txt")["data"] in (b"hand-a", b"hand-b"))
        check("replace 失败不遗留临时文件",
              not any(name.startswith(".oc-storage-tmp-") for name in os.listdir(root / "资料")))

        before_move = desk.stat("资料/hello.txt")
        moved = desk.move("资料/hello.txt", "资料/子目录/moved.txt",
                          expected_etag=before_move["etag"])
        check("move 保持内容 etag", moved["etag"] == before_move["etag"])
        rejects("move 不覆盖既有目标", DeskConflict,
                lambda: desk.move("资料/子目录/moved.txt", "资料/子目录",
                                  expected_etag=moved["etag"]))

        trashed = desk.trash("资料/子目录/moved.txt", expected_etag=moved["etag"])
        rejects("trash 后正常路径不可见", DeskNotFound,
                lambda: desk.stat("资料/子目录/moved.txt"))
        restored = desk.restore(trashed["trash_id"])
        check("trash/restore 回原 ref 且内容不变",
              restored["path"] == "资料/子目录/moved.txt" and
              desk.read(restored["path"])["data"] in (b"hand-a", b"hand-b"))

        rejects("../ 穿越被拒", UnsafePath, lambda: desk.read("../outside"))
        rejects("绝对路径被拒", UnsafePath, lambda: desk.read("/etc/passwd"))
        rejects("反斜杠路径被拒", UnsafePath, lambda: desk.read("..\\outside"))
        rejects("保留元数据名被拒", UnsafePath,
                lambda: desk.write(".oc-storage/evil", b"x"))
        (root / ".oc-context-lock-test").write_bytes(b"")
        rejects("Context 内部锁路径被拒", UnsafePath,
                lambda: desk.read(".oc-context-lock-test"))

        outside = Path(tmp) / "outside.txt"
        outside.write_bytes(b"outside")
        os.symlink(outside, root / "escape")
        rejects("symlink 文件逃逸被拒", UnsafePath, lambda: desk.read("escape"))
        os.symlink(Path(tmp), root / "dir-escape")
        rejects("symlink 目录逃逸被拒", (UnsafePath, OSError),
                lambda: desk.list("dir-escape"))
        check("根外文件零变化", outside.read_bytes() == b"outside")
        (root / "escape").unlink()
        (root / "dir-escape").unlink()

        rejects("单文件上限写前失败", DeskQuotaExceeded,
                lambda: desk.write("too-big.bin", b"x" * 97))
        desk.write("quota-a.bin", b"a" * 80)
        rejects("总 quota 写前失败", DeskQuotaExceeded,
                lambda: desk.write("quota-b.bin", b"b" * 60))
        check("quota 失败不留下半文件", not (root / "quota-b.bin").exists())
        quota_a = desk.stat("quota-a.bin")
        desk.trash("quota-a.bin", expected_etag=quota_a["etag"])
        rejects("trash 仍计入 quota，不能靠删除视图填满磁盘", DeskQuotaExceeded,
                lambda: desk.write("quota-b.bin", b"b" * 60))

        check("审计 envelope 不含正文",
              events and all("data" not in item and "body" not in item for item in events), events)
        visible_names = {row["name"] for row in desk.list()}
        check("Storage 与 Context 元数据不出现在用户根 list",
              not {".oc-storage", ".oc-context-lock-test"} & visible_names,
              visible_names)
        check("Desk principal 根权限不向 group/world 开放",
              (root.stat().st_mode & 0o077) == 0, oct(root.stat().st_mode & 0o777))

        def broken_audit(_envelope):
            raise RuntimeError("audit down")

        noisy = Desk(Path(tmp) / "audit-failure", "carter", quota_bytes=128,
                     max_file_bytes=96, free_reserve_bytes=0, audit=broken_audit)
        rejects("audit sink 失败会明确披露 mutation 已提交", DeskAuditError,
                lambda: noisy.write("committed.txt", b"committed"))
        check("audit 失败不谎称回滚文件 mutation",
              noisy.read("committed.txt")["data"] == b"committed")

    print("\nDesk selftest: %d 过 · %d 败" % (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
