#!/usr/bin/env python3
"""selftest:派发可达性硬门(ADR 0061 ⑨)—— locality 三级判定 × 项目 substrate 的红绿例。

全程临时 OC_PROJECTS_ROOT + 假 ctx(结构同 starlette),不碰真 hermes-home / 不起服务。
本机独立可跑:python3 brain-mcp/tests/selftest_reachability.py
"""
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import projects_registry as R  # noqa: E402
import reachability as REACH  # noqa: E402

_fails = []


def check(desc, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
    if not cond:
        _fails.append(desc)


def _ctx(host):
    """假 FastMCP Context:ctx.request_context.request.client.host = <host>;host=None 模拟拿不到。"""
    if host is None:
        return SimpleNamespace()   # 无 request_context 属性 → _client_host 走 except → None
    return SimpleNamespace(request_context=SimpleNamespace(
        request=SimpleNamespace(client=SimpleNamespace(host=host))))


def _envclear():
    for k in ("OC_HAND_LOCALITY", "OC_REACH_GATE", "OC_LOCAL_IPS", "OC_TS_IP"):
        os.environ.pop(k, None)


def main():
    td = tempfile.mkdtemp()
    os.environ["OC_PROJECTS_ROOT"] = os.path.join(td, "projects")
    _envclear()

    # 三档项目入 registry
    t1 = os.path.join(td, "p-t1"); os.makedirs(t1)
    subprocess.run(["git", "-C", t1, "init", "-q"], check=True)
    t2 = os.path.join(td, "p-t2"); os.makedirs(t2)
    subprocess.run(["git", "-C", t2, "init", "-q"], check=True)
    subprocess.run(["git", "-C", t2, "remote", "add", "origin", "https://example.com/x.git"], check=True)
    R.ensure("p-t1", local_workdir=t1)
    R.ensure("p-t2", local_workdir=t2)

    print("== locality 三级判定 ==")
    check("loopback = local", REACH.locality(_ctx("127.0.0.1")) == "local")
    check("docker 网段 = local", REACH.locality(_ctx("172.17.0.5")) == "local")
    check("tailnet 外来 IP = remote", REACH.locality(_ctx("100.99.1.2")) == "remote")
    os.environ["OC_TS_IP"] = "100.99.1.2"
    check("OC_TS_IP(本机自身)= local", REACH.locality(_ctx("100.99.1.2")) == "local")
    _envclear()
    os.environ["OC_LOCAL_IPS"] = "100.88.7.7"
    check("OC_LOCAL_IPS 白名单 = local", REACH.locality(_ctx("100.88.7.7")) == "local")
    _envclear()
    check("拿不到 IP(默认 fail-open)= local", REACH.locality(_ctx(None)) == "local")
    os.environ["OC_REACH_GATE"] = "strict"
    check("拿不到 IP(strict)= remote", REACH.locality(_ctx(None)) == "remote")
    _envclear()
    os.environ["OC_HAND_LOCALITY"] = "remote"
    check("实例级 env 覆盖一切 = remote", REACH.locality(_ctx("127.0.0.1")) == "remote")
    _envclear()

    print("== gate 红绿(远程手 × substrate)==")
    remote, local = _ctx("100.99.9.9"), _ctx("127.0.0.1")
    g = REACH.gate("p-t1", remote)
    check("红:远程手 × t1 项目 → 拒派", isinstance(g, dict) and g.get("error") == "unreachable", g)
    check("拒派带可读原因(含解法)", g and "git remote" in g.get("reason", ""), g)
    check("绿:远程手 × t2 项目 → 放行", REACH.gate("p-t2", remote) is None)
    check("绿:本机手 × t1 项目 → 放行", REACH.gate("p-t1", local) is None)
    check("绿:未知项目(registry 无)fail-open 放行", REACH.gate("ghost", remote) is None)
    os.environ["OC_REACH_GATE"] = "strict"
    check("红:strict 下未知项目 × 远程手 → 拒派", REACH.gate("ghost", remote) is not None)
    _envclear()
    os.environ["OC_REACH_GATE"] = "off"
    check("绿:门总开关 off → 全放行", REACH.gate("p-t1", remote) is None)
    _envclear()

    print()
    if _fails:
        print(f"== selftest_reachability FAIL({len(_fails)})=="); return 1
    print("== selftest_reachability PASS =="); return 0


if __name__ == "__main__":
    sys.exit(main())
