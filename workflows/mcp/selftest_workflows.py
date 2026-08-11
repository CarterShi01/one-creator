#!/usr/bin/env python3
"""Selftest for oc-workflows' per-workflow tool projection. No dependencies.

Checks that the catalog reads name and description from each workflow's top
level; that every workflow projects to one typed tool spec whose description is
the routing surface; that the run_workflow core returns a clear error for an
unknown name; and, when the mcp package is present, that build_mcp() assembles
and actually registers the per-workflow tools with FastMCP.

The pure-logic checks import only server's pure functions and never touch
FastMCP, so they run anywhere and are enough for CI to hold the contract.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# Default OC_ROOT to the real repo root (two levels up); containers set it.
os.environ.setdefault("OC_ROOT", os.path.abspath(os.path.join(HERE, "..", "..")))

import server  # noqa: E402

errs = []


def check(cond, msg):
    if not cond:
        errs.append(msg)


# 1. Catalog is non-empty, contains oc-content-intel, description from top level
cat = server._catalog()
names = {c["name"] for c in cat}
check(cat, "catalog 为空(workflows/*.yaml 没读到)")
check("oc-content-intel" in names, f"catalog 缺 oc-content-intel:{sorted(names)}")
ci = server._find("oc-content-intel")
check(ci and "可借鉴评估" in (ci["description"] or ""), f"oc-content-intel 描述未取自 meta:{ci and ci['description']!r}")
check(ci and "source_url" in ci["inputs"], f"oc-content-intel inputs 缺 source_url:{ci and ci['inputs']}")

# 2. Tool specs project selectively by trigger: event/manual yes, cron no
specs = server._tool_specs()
spec_names = {s["name"] for s in specs}
non_cron = {c["name"] for c in cat if c.get("trigger") != "cron"}
cron = {c["name"] for c in cat if c.get("trigger") == "cron"}
check(spec_names == non_cron, f"工具名集应=非cron流集:多/少={spec_names ^ non_cron}")
check("oc-content-intel" in spec_names, "oc-content-intel(event)应被投成工具")
check(cron and not (cron & spec_names), f"cron 流不该投成 per-workflow 工具,却投了:{cron & spec_names}")
ci_spec = next((s for s in specs if s["name"] == "oc-content-intel"), None)
check(ci_spec is not None, "oc-content-intel 未投成工具")
if ci_spec:
    check("可借鉴评估" in ci_spec["description"], f"工具描述未含 meta 描述:{ci_spec['description']!r}")
    check("source_url" in ci_spec["description"], f"工具描述未列入参:{ci_spec['description']!r}")
    check(ci_spec["py_name"].isidentifier(), f"py_name 非合法标识符:{ci_spec['py_name']!r}")

# 3. Unknown workflow yields a clear error rather than raising
r = server._run_workflow_core("does-not-exist-xyz")
check(isinstance(r, dict) and "error" in r, f"未知 workflow 应返回 error dict,得:{r!r}")

# 4. _make_workflow_tool produces a function with the right __name__ and __doc__
if ci_spec:
    tool = server._make_workflow_tool(ci_spec)
    check(tool.__name__ == ci_spec["py_name"], f"工具函数 __name__ 错:{tool.__name__}")
    check(tool.__doc__ == ci_spec["description"], "工具函数 __doc__ 应=描述")

# 5. Optional: with the mcp package present, build_mcp assembles and registers
mcp_checked = False
try:
    import mcp  # noqa: F401
    m = server.build_mcp()
    import asyncio
    tools = asyncio.run(m.list_tools())
    tnames = {t.name for t in tools}
    check("oc-content-intel" in tnames, f"FastMCP 未注册 per-workflow 工具 oc-content-intel:{sorted(tnames)}")
    check("run_workflow" in tnames and "list_workflows" in tnames, "run_workflow/list_workflows 原语应仍在")
    mcp_checked = True
except ImportError:
    pass  # No mcp package here; the pure-logic checks already hold the contract
except Exception as e:  # noqa: BLE001
    errs.append(f"build_mcp 装配失败:{e}")

# 6. Smoke test: the engine subcommands workflow-ops wraps still exit 0
import subprocess  # noqa: E402
WF_PY = os.path.join(os.environ["OC_ROOT"], "workflows", "scripts", "workflow.py")
for sub in (["list"], ["validate", "--all"]):
    rc = subprocess.run(["python3", WF_PY] + sub, capture_output=True, text=True).returncode
    check(rc == 0, f"workflow.py {' '.join(sub)} rc={rc}(workflow-ops 底座引擎)")

if errs:
    print("✗ selftest_workflows 失败:")
    for e in errs:
        print("  -", e)
    sys.exit(1)
print(f"✓ oc-workflows per-workflow 工具投影 sound(workflows={len(cat)} · 工具规格={len(specs)} · "
      f"mcp装配验证={'是' if mcp_checked else '跳过(本机无mcp)'})。")
