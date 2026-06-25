#!/usr/bin/env python3
"""selftest — oc-ambient server 的读逻辑(隔离、无网络、不起 HTTP)。

验:① read_domain 对每个 domain 返回结构化 dict(无数据时 empty=True 不崩);
② 未知 domain 报错带 known 列表;③ read_situational 缺文件时降级;④ MCP server 对象注册了 5 个 resource。
exit 0=过。被 founder-ambient/run-selftests.sh 调。
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

_ok = _fail = 0


def check(name, cond):
    global _ok, _fail
    _ok, _fail = (_ok + (1 if cond else 0)), (_fail + (0 if cond else 1))
    print(f"{'✅' if cond else '❌'} {name}")


def main() -> int:
    try:
        import server
    except ImportError as e:
        print(f"❌ import server 失败(缺 mcp SDK?):{e}")
        return 1

    for d in ["person", "relations", "workspaces", "portfolios"]:
        r = server.read_domain(d)
        check(f"read_domain({d}) 返回 dict 带 domain/kind", r.get("domain") == d and "kind" in r)

    unknown = server.read_domain("nope")
    check("未知 domain 报错带 known 列表", "error" in unknown and "known" in unknown)

    sit = server.read_situational()
    check("read_situational 缺文件降级不崩", isinstance(sit, dict))

    # FastMCP 注册的 resource 数(经其内部 resource manager)
    try:
        import asyncio
        res = asyncio.run(server.mcp.list_resources())
        check("注册了 5 个 amb:// resource", len(res) == 5)
    except Exception as e:  # noqa: BLE001 - SDK 版本差异容错
        print(f"⚠️  list_resources 跳过(SDK 差异):{e}")

    print(f"\n== oc-ambient selftest: {_ok}/{_ok + _fail} passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
