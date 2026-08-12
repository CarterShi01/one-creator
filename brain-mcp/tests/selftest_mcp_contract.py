#!/usr/bin/env python3
"""selftest_mcp_contract -- a contract gate on the protocol layer (the
MCP SDK). The other half of the anti-corruption-layer discipline applied
elsewhere to the Hermes coupling.

**Why this exists**: there's already a contract gate welded onto the
Hermes coupling (selftest_hermes_contract), but brain-mcp has a
**second, uncontrolled upstream dependency** -- the MCP SDK itself. It
**shares** /opt/hermes/.venv with Hermes, pulled in by the Hermes base
image; this repo never installs it directly
(infra/build/hermes-agent/Dockerfile only installs
lark-oapi/trafilatura/yt-dlp). In other words: **brain-mcp's
protocol-layer version has historically been completely invisible and
uncontrolled.**

The risk isn't hypothetical: `mcp` 2.0.0 was released the same day as
the corresponding MCP spec revision, described officially as "a major
rework of the SDK," while brain-mcp's entire codebase depends on 1.x's
`mcp.server.fastmcp`. A bare `pip install mcp` now pulls 2.x directly --
so the next time Hermes rebuilds its base image, 2.x could land in the
shared venv, and brain-mcp's `from mcp.server.fastmcp import FastMCP`
would break on the spot.

**Doesn't force-install, only asserts**: the version range is declared
in ../requirements.txt (the single source of truth, which this test
reads from), and asserted against whatever's actually installed in the
running environment. Can't run = mcp isn't installed = a bare CI host,
which gracefully skips (exit 0) -- **the run that carries the real
weight is the one inside the container**, since that's where the risk
actually lives.

Run:  python3 brain-mcp/tests/selftest_mcp_contract.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)          # brain-mcp/
REQ = os.path.join(BRAIN, "requirements.txt")

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _vtuple(s):
    """'1.28.1' -> (1,28,1); '2.0.0a1' -> (2,0,0). Only the leading numeric segments are kept; pre-release suffixes are dropped."""
    parts = []
    for chunk in str(s).split("."):
        m = re.match(r"\d+", chunk)
        if not m:
            break
        parts.append(int(m.group()))
    return tuple(parts)


def _parse_spec(line):
    """'mcp>=1.28,<2' -> {'>=': (1,28), '<': (2,)} (only understands >= and <, which is enough here and avoids pulling in the packaging dependency)."""
    out = {}
    for part in line.split(","):
        m = re.search(r"(>=|<=|<|>|==)\s*([\d.]+)", part.strip())
        if m:
            out[m.group(1)] = _vtuple(m.group(2))
    return out


def main():
    # -- 1. the declaration exists and parses (the single source of truth for the pin) --
    check("brain-mcp/requirements.txt 存在(协议层依赖有声明,不再是隐式继承)",
          os.path.isfile(REQ), REQ)
    if not os.path.isfile(REQ):
        print("\n== 0/1 == ❌ 缺声明文件"); sys.exit(1)

    line = ""
    for raw in open(REQ, encoding="utf-8"):
        s = raw.strip()
        if s and not s.startswith("#") and s.lower().startswith("mcp"):
            line = s
            break
    spec = _parse_spec(line)
    check("声明里钉了 mcp 的下界与上界(有上界才挡得住 2.x major rework)",
          ">=" in spec and "<" in spec, line or "(未找到 mcp 行)")
    if not (">=" in spec and "<" in spec):
        print("\n== 有失败 =="); sys.exit(1)

    # -- 2. only asserts if it's actually installed; not installed = a bare CI host -> skip (the run inside the container is the one that carries weight) --
    try:
        import importlib.metadata as md
        installed = md.version("mcp")
    except Exception as e:  # noqa: BLE001 -- mcp isn't installed
        print(f"\n⏭  跳过运行档:本环境没装 mcp({e.__class__.__name__})。")
        print("   这是裸 CI 的预期状态;**载荷最重的一次运行在 hermes-agent 容器里**。")
        ok, n = sum(results), len(results)
        print(f"\n== {ok}/{n} checks passed(静态档)==")
        sys.exit(0 if ok == n else 1)

    iv = _vtuple(installed)
    check(f"装的 mcp 版本 ≥ 声明下界 {'.'.join(map(str, spec['>=']))}",
          iv >= spec[">="], f"installed={installed}")
    check(f"★装的 mcp 版本 < 声明上界 {'.'.join(map(str, spec['<']))}(挡住 2.x)",
          iv < spec["<"],
          f"installed={installed} —— 若红:共用 venv 已被升到 2.x,"
          f"brain-mcp 的 mcp.server.fastmcp 面临 API 断裂,先读 requirements.txt 顶部说明"
          if not iv < spec["<"] else f"installed={installed}")

    # -- 3. the FastMCP API surface brain-mcp actually depends on is still there (a second check beyond the version number) --
    try:
        from mcp.server.fastmcp import Context, FastMCP  # noqa: F401
        imported = True
    except Exception as e:  # noqa: BLE001
        imported = False
        print(f"   import 失败:{e}")
    check("mcp.server.fastmcp 可导入 FastMCP + Context(server.py:53 与 9 个 intent 模块所依赖)",
          imported)

    if imported:
        from mcp.server.fastmcp import FastMCP
        try:
            m = FastMCP("contract-probe", host="127.0.0.1", port=0)   # same construction shape as server.py:81
            built = True
        except Exception as e:  # noqa: BLE001
            m = None
            built = False
            print(f"   构造失败:{e}")
        check("FastMCP(name, host=, port=) 构造签名未漂(server.py:81)", built)

        if built:
            for attr, where in (("tool", "全部 @mcp.tool() 意图体"),
                                ("run", "server.py:174 stdio 模式"),
                                ("streamable_http_app", "server.py:171 HTTP 模式 + 审计中间件")):
                check(f"FastMCP.{attr} still exists({where})", hasattr(m, attr))

            try:
                @m.tool()
                async def _probe(x: str) -> dict:   # noqa: ANN001
                    """contract probe."""
                    return {"x": x}
                registered = True
            except Exception as e:  # noqa: BLE001
                registered = False
                print(f"   注册失败:{e}")
            check("@mcp.tool() 装饰器可注册工具(冒烟,不只是属性存在)", registered)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==  (mcp {installed})")
    print("✅ 协议层契约成立:版本在声明范围内 + FastMCP API 面未漂"
          if ok == n else "❌ 协议层漂了 —— 看上面 ★ 行,并读 brain-mcp/requirements.txt 顶部")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
