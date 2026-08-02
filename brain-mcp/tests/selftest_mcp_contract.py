#!/usr/bin/env python3
"""selftest_mcp_contract — 协议层契约门(MCP SDK)。ADR 0033 纪律的另一半。

**为什么存在**:ADR 0033 给 Hermes 耦合焊了契约门(selftest_hermes_contract),但 brain-mcp
还有**第二条不受控的上游** —— MCP SDK 本身。它和 Hermes **共用** /opt/hermes/.venv,由 Hermes
base 镜像带入,全仓从不安装它(infra/build/hermes-agent/Dockerfile 只装 lark-oapi/trafilatura/
yt-dlp)。即:**brain-mcp 的协议层版本此前完全不可见、不受控**。

风险不是假想的:`mcp` 2.0.0 于 2026-07-28 发布(与 MCP 规范 2026-07-28 同日),官方称
"a major rework of the SDK",而 brain-mcp 全仓用 1.x 的 `mcp.server.fastmcp`。裸
`pip install mcp` 现在直接拿 2.x → Hermes 一重建 base 镜像就可能把 2.x 带进共用 venv,
brain-mcp 的 `from mcp.server.fastmcp import FastMCP` 当场碎。

**不硬装、只断言**:范围声明在 ../requirements.txt(唯一真相源,本测从那里读),
在真实运行环境断言。跑不到 = 没装 mcp = 裸 CI,优雅跳过(exit 0)——
**载荷最重的一次运行是在容器里**,那才是风险所在地。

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
    """'1.28.1' → (1,28,1);'2.0.0a1' → (2,0,0)。只取前导数字段,预发布后缀丢弃。"""
    parts = []
    for chunk in str(s).split("."):
        m = re.match(r"\d+", chunk)
        if not m:
            break
        parts.append(int(m.group()))
    return tuple(parts)


def _parse_spec(line):
    """'mcp>=1.28,<2' → {'>=': (1,28), '<': (2,)}(只认 >= 与 <,够用且不引入 packaging 依赖)。"""
    out = {}
    for part in line.split(","):
        m = re.search(r"(>=|<=|<|>|==)\s*([\d.]+)", part.strip())
        if m:
            out[m.group(1)] = _vtuple(m.group(2))
    return out


def main():
    # ── 1. 声明存在且可解析(pin 的唯一真相源)────────────────────────────────────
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

    # ── 2. 装了才断言;没装 = 裸 CI → 跳过(容器里那次运行才是载荷)───────────────
    try:
        import importlib.metadata as md
        installed = md.version("mcp")
    except Exception as e:  # noqa: BLE001 — 没装 mcp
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

    # ── 3. brain-mcp 真正依赖的 FastMCP API 面还在(版本号之外的第二道)────────────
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
            m = FastMCP("contract-probe", host="127.0.0.1", port=0)   # 同 server.py:81 的构造形状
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
