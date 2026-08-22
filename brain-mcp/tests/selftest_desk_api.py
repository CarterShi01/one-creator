#!/usr/bin/env python3
"""Adversarial checks for the Central Desk MCP tool boundary."""
from __future__ import annotations

import asyncio
import base64
import inspect
import os
import sys
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
BRAIN = HERE.parent
REPO = BRAIN.parent
sys.path.insert(0, str(BRAIN))
sys.path.insert(0, str(REPO))
import _paths  # noqa: F401,E402
import desk_api  # noqa: E402
import oc_app_bridge  # noqa: E402
import principal_ctx as PC  # noqa: E402
from storage.desk import Desk  # noqa: E402


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(function):
            self.tools[function.__name__] = function
            return function
        return decorate


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    with tempfile.TemporaryDirectory(prefix="oc-desk-api-") as temp:
        root = Path(temp) / "desks"
        audits = []

        def factory(principal, audit=None):
            return Desk(root / principal, principal, quota_bytes=2 * 1024 * 1024,
                        max_file_bytes=1024 * 1024, free_reserve_bytes=0, audit=audit)

        old_audit = os.environ.get("OC_MUTATION_AUDIT_LOG")
        os.environ["OC_MUTATION_AUDIT_LOG"] = str(Path(temp) / "mutations.jsonl")
        fake = FakeMCP()
        info = desk_api.register(fake, io=direct_io, principal="founder", role="worker",
                                 desk_factory=factory, audit_sink=audits.append,
                                 operations=oc_app_bridge.desk_operations())
        try:
            check("八件 Desk 工具完整注册", set(fake.tools) == desk_api.TOOLS and info["tools"] == 8,
                  set(fake.tools))
            owner_fields = {"owner", "principal"}
            check("所有请求签名都没有 owner/principal 参数",
                  all(not (owner_fields & set(inspect.signature(fn).parameters))
                      for fn in fake.tools.values()))

            async def call(name, *args, **kwargs):
                return await fake.tools[name](*args, **kwargs)

            token = PC.set_current("carter")
            try:
                made = asyncio.run(call("desk_mkdir", "资料"))
                first = asyncio.run(call("desk_write", "资料/a.txt", "hello"))
                read = asyncio.run(call("desk_read", "资料/a.txt", byte_budget=3))
                listed = asyncio.run(call("desk_list", "资料"))
            finally:
                PC.reset(token)
            check("同 principal 写、读、列落在同一中心目录",
                  made["ok"] and first["ok"] and read["file"]["content"] == "hel"
                  and read["file"]["truncated"] and listed["entries"][0]["name"] == "a.txt",
                  (made, first, read, listed))
            etag = first["entry"]["etag"]

            token = PC.set_current("carter")
            try:
                won = asyncio.run(call("desk_write", "资料/a.txt", "winner",
                                       expected_etag=etag))
                lost = asyncio.run(call("desk_write", "资料/a.txt", "stale",
                                        expected_etag=etag))
            finally:
                PC.reset(token)
            check("同一旧 etag 只允许一次覆盖", won["ok"] and
                  lost["error"]["code"] == "conflict", (won, lost))

            token = PC.set_current("alice")
            try:
                absent = asyncio.run(call("desk_read", "资料/a.txt"))
                alice_write = asyncio.run(call("desk_write", "own.txt", "alice"))
            finally:
                PC.reset(token)
            check("不同 principal 物理隔离且不回落到注册 principal",
                  absent["error"]["code"] == "not_found" and alice_write["ok"]
                  and (root / "alice" / "own.txt").read_text() == "alice"
                  and not (root / "carter" / "own.txt").exists(), (absent, alice_write))

            token = PC.set_current("carter")
            try:
                stat = asyncio.run(call("desk_stat", "资料/a.txt"))["entry"]
                trashed = asyncio.run(call("desk_trash", "资料/a.txt", stat["etag"]))
                gone = asyncio.run(call("desk_stat", "资料/a.txt"))
                restored = asyncio.run(call("desk_restore", trashed["trash"]["trash_id"]))
                bad = asyncio.run(call("desk_read", "../escape"))
                binary = asyncio.run(call("desk_write", "资料/raw.bin",
                                          base64.b64encode(b"\x00\xff").decode(),
                                          encoding="base64"))
                binary_read = asyncio.run(call("desk_read", "资料/raw.bin"))
            finally:
                PC.reset(token)
            check("trash/restore 可恢复且不暴露永久删除", trashed["ok"] and
                  gone["error"]["code"] == "not_found" and restored["ok"])
            check("路径穿越在 Brain 边界显式拒绝", bad["error"]["code"] == "invalid_request", bad)
            check("二进制通过 base64 往返", binary["ok"] and
                  binary_read["file"]["encoding"] == "base64" and
                  base64.b64decode(binary_read["file"]["content"]) == b"\x00\xff")

            try:
                asyncio.run(fake.tools["desk_write"]("x", "x", principal="alice"))
            except TypeError:
                owner_rejected = True
            else:
                owner_rejected = False
            check("伪造 principal 是 unknown field，不会被忽略", owner_rejected)
            check("Desk 专用审计只含固定 metadata、不含正文",
                  audits and all(set(row) <= {"principal", "op", "ref", "bytes", "outcome",
                                                    "etag", "target_ref", "trash_id"}
                                 for row in audits)
                  and all("hello" not in repr(row) and "winner" not in repr(row)
                          for row in audits), audits)
        finally:
            if old_audit is None:
                os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
            else:
                os.environ["OC_MUTATION_AUDIT_LOG"] = old_audit

    print("\nDesk API selftest: %d 过 · %d 败" % (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
