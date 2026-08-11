#!/usr/bin/env python3
"""Checks ``desk://`` Context Resource isolation and bounded body shapes."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
BRAIN = HERE.parent
REPO = BRAIN.parent
sys.path.insert(0, str(BRAIN))
sys.path.insert(0, str(REPO))
import _paths  # noqa: F401,E402
import _repo  # noqa: E402
import context_resources  # noqa: E402
import desk_resources  # noqa: E402
import principal_ctx as PC  # noqa: E402
from context_reader import ContextReader  # noqa: E402
from storage.desk import Desk, desk_ref  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    with tempfile.TemporaryDirectory(prefix="oc-desk-resource-") as temp:
        root = Path(temp)

        def factory(principal, audit=None):
            return Desk(root / principal, principal, quota_bytes=1024 * 1024,
                        max_file_bytes=512 * 1024, free_reserve_bytes=0, audit=audit)

        carter = factory("carter")
        carter.mkdir("资料")
        text_entry = carter.write("资料/说明.txt", "abcdef".encode())
        carter.write("资料/raw.bin", b"\x00\xff")
        surface = desk_resources.DeskResources("carter", desk_factory=factory)

        token = PC.set_current("carter")
        try:
            uri = desk_ref("carter", "资料/说明.txt")
            got = surface.read(uri, byte_budget=3)
            item = surface.read_item(uri, byte_budget=6)
            binary = surface.read(desk_ref("carter", "资料/raw.bin"))
            listing = surface.list_()["resources"]
        finally:
            PC.reset(token)
        block = got["contents"][0]
        check("Unicode desk_ref 经 Context 单一 parser 可逆读取",
              block["text"] == "abc" and item["content"] == "abcdef"
              and item["etag"] == text_entry["etag"], (got, item))
        check("截断披露带 bytes/size/etag", block["_meta"]["one-creator/truncated"]
              and block["_meta"]["one-creator/size"] == 6
              and block["_meta"]["one-creator/etag"] == text_entry["etag"], block)
        binary_doc = json.loads(binary["contents"][0]["text"])
        check("二进制 Resource 使用显式 base64 envelope",
              binary["contents"][0]["mimeType"].endswith("desk-file+json")
              and binary_doc["encoding"] == "base64" and binary_doc["mime_type"])
        check("resources/list 只枚举当前 principal 的 Desk 根",
              [row["uri"] for row in listing] == ["desk://carter/"], listing)

        token = PC.set_current("alice")
        try:
            denied = surface.read_item(uri)
            missing = desk_resources.DeskResources("alice", desk_factory=factory).read_item(
                "desk://alice/no-such.txt")
            try:
                surface.read(uri)
            except desk_resources.ResourceNotFound:
                outward_denied = True
            else:
                outward_denied = False
        finally:
            PC.reset(token)
        check("跨 principal 与不存在内部同貌",
              set(denied) == set(missing) == {"ref", "error"}
              and denied["error"] == missing["error"] == "not_found", (denied, missing))
        check("跨 principal 对外只呈 ResourceNotFound", outward_denied)

        # Full Context Resources path:declaration parser -> ContextReader handler -> Desk adapter.
        token = PC.set_current("carter")
        try:
            reader = ContextReader("carter", "worker", declarations={}, desk=surface,
                                   runlog_root=root / "runlogs")
            combined = context_resources.ContextResources("carter", "worker", reader=reader)
            through_context = combined.read(uri, byte_budget=4)
            roots = combined.list_(visibility="partner")["resources"]
        finally:
            PC.reset(token)
        check("Context Resource 管线真实处理 desk scheme",
              through_context["contents"][0]["text"] == "abcd"
              and any(row["uri"] == "desk://carter/" for row in roots), through_context)
        check("声明含唯一 desk 模板且 parser 拒绝 encoded slash",
              [row["uriTemplate"] for row in desk_resources.templates()] ==
              ["desk://{principal}/{path}"]
              and _repo.context_api().parse_ref("desk://carter/a%2Fb") is None)

    print("\nDesk Resources selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
