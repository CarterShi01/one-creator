#!/usr/bin/env python3
"""selftest_mounts — 容器挂载 ⊇ 代码跨目录引用(部署拓扑不变量)。

## 为什么存在

2026-07-27 核心机部署实跑:`GET /admission` 返 503 `ModuleNotFoundError`。
宿主上 `python3 brain-mcp/serve/admission_routes.py` 自检 6 过 0 败 —— 因为宿主是**完整 checkout**;
容器里只挂了部分目录,被引用的那个根本不存在。

根因不是那一行 import,是:**容器的挂载清单是代码跨目录 import 图的一份隐式镜像,
而没有任何东西保证两者一致。** 于是漂移只能等运行时 HTTP 才暴露,而且暴露得很晚 ——
`/cockpit/health` 照样 200(它不碰数据源),`/cockpit/snapshot` 才炸。
"半绿"比全红更费诊断:验收挑了那条绿的,就会误判成部署成功。

本门把这条一致性变成静态可判。跨目录引用是**刻意的设计**(复用唯一真相源、不做第二套实现),
所以要治的不是引用本身,是"引用了却没挂"。

## 判据

对 `brain-mcp` / `brain-mcp-orchestrator` / `brain-mcp-cockpit-bot` 三个服务:
  1. 代码里每一处 `os.path.join(<repo根>, "X")` 的 X,都必须有挂到 `/one-creator/X` 的卷 —— 或在 EXEMPT 里写明为什么不用挂。
  2. 声明层这类**写**目标不能挂成 `:ro`(只读挂载会让写在运行时才炸)。
  3. EXEMPT 里已经没人引用的条目要清掉 —— 豁免清单必须保持诚实,否则它会慢慢变成垃圾场。

## 范围

只扫**跑在这两个容器里**的代码(`brain-mcp/`;2026-07-28 起 dumper/ 已并入其中)。
其余容器(otel-ingest 等)有各自的挂载,不在本门内。

纯静态:不 import 任何 brain-mcp 模块、不起服务、不碰 hermes-home。
本机独立可跑:python3 brain-mcp/tests/selftest_mounts.py
"""
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
REPO = os.path.dirname(BRAIN)
COMPOSE = os.path.join(REPO, "docker-compose.yml")
PREFIX = "/one-creator/"

SERVICES = ("brain-mcp", "brain-mcp-orchestrator", "brain-mcp-cockpit-bot")

# 扫这些顶层目录下的 .py —— 即"会跑在那两个容器里的代码"。
# 2026-07-28:`dumper/` 已并入 `brain-mcp/`(gate/ · projection/ · intent/control/),故只剩一个。
SCAN = ("brain-mcp",)

# 引用了 <repo根>/X 但**故意不挂 X** 的,连同理由。
# ⚠️ 加条目前先问:是真不用挂,还是漏挂了?这张表是给"设计上就不该在容器文件系统里"的东西用的。
EXEMPT = {
    ".env": "密钥经 compose environment: 注入,不进容器文件系统;lark_notify 侧有 fallback 且缺失即降级",
    "hermes-home": "挂在 /home/hermes/.hermes(不在 /one-creator 下);代码经 HERMES_HOME env 解析,compose 已设",
}

# **写**目标 —— 挂成 :ro 会让写操作在运行时才炸(而且是部分功能炸,不是启动就炸)。
#
# 谁该能写由 persona 定:`gate/persona.py` 里 `DECLARE ⊆ COCKPIT_ONLY`,
# 所以 `server.py` 只在座舱面 `declare_api.register()`。打工面挂 `:ro` ——
# 把单写者(ADR 0009)从 persona 门**再往下钉一层到容器拓扑**:
# persona 判定万一被绕过,内核也不让它写。两面都要能**读**(两面都发 /cockpit/snapshot)。
DECLARATION_DIRS = {
    "project": "intent/control/appliers.py::_apply_project 写 project/core/<slug>.yaml(ADR 0071 声明层)",
    "goal": "intent/control/appliers.py 写 goal/core/goals.yaml(ADR 0073 注意力配额真相源)",
    "team": "intent/control/appliers.py::_apply_team 写 team/core 声明层",
    "infra": "infra-manager profile 写 Infra as-code",
}
WRITER_SERVICES = ("brain-mcp-orchestrator", "brain-mcp-cockpit-bot")
TASK_BACKEND_REF = "infra://hermes-kanban"

# os.path.join(_REPO / REPO / _repo / _repo_root(), "X" ...) → 抓第一段 X
_REF = re.compile(
    r"""os\.path\.join\(\s*
        (?:_bootstrap\.)?(?:_REPO|REPO|_repo|_repo_root\(\))\s*,\s*
        ["']([^"'/]+)["']""",
    re.VERBOSE,
)

_results = []


def check(name, ok, detail=""):
    _results.append(bool(ok))
    print(("✅" if ok else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def code_refs():
    """{顶层目录名: {引用它的源文件相对路径}}"""
    out = {}
    for base in SCAN:
        for root, dirs, files in os.walk(os.path.join(REPO, base)):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__", ".state", ".gen")]
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                p = os.path.join(root, fn)
                with open(p, encoding="utf-8") as f:
                    src = f.read()
                for m in _REF.finditer(src):
                    rel = os.path.relpath(p, REPO).replace(os.sep, "/")
                    out.setdefault(m.group(1), set()).add(rel)
    return out


def service_mounts(svc, doc):
    """{容器内 /one-creator/<名>: {"ro": bool, "raw": str}} —— 只认挂进 /one-creator 的。

    用**目标路径**判定而非源路径:决定 `<repo根>/X` 能不能解析的是容器里的位置。
    `./hermes-home:/home/hermes/.hermes` 因此不算(它确实不在 /one-creator 下)。
    """
    spec = (doc.get("services") or {}).get(svc) or {}
    out = {}
    for v in spec.get("volumes") or []:
        if not isinstance(v, str):
            continue
        parts = v.split(":")
        if len(parts) < 2 or not parts[1].startswith(PREFIX):
            continue
        name = parts[1][len(PREFIX):].strip("/").split("/")[0]
        if not name:
            continue
        opts = parts[2].split(",") if len(parts) > 2 else []
        out[name] = {"ro": "ro" in opts, "raw": v}
    return out


def service_environment(svc, doc):
    values = ((doc.get("services") or {}).get(svc) or {}).get("environment") or []
    if isinstance(values, dict):
        return {str(key): str(value) for key, value in values.items()}
    result = {}
    for value in values:
        key, separator, item = str(value).partition("=")
        if separator:
            result[key] = item
    return result


def workspace_mount(svc, doc):
    spec = (doc.get("services") or {}).get(svc) or {}
    for value in spec.get("volumes") or []:
        if not isinstance(value, str):
            continue
        parts = value.rsplit(":", 2)
        if len(parts) >= 2 and parts[1] == "/workspace":
            options = parts[2].split(",") if len(parts) > 2 else []
            return {"ro": "ro" in options, "raw": value}
    return None


def main():
    with open(COMPOSE, encoding="utf-8") as f:
        doc = yaml.safe_load(f)

    refs = code_refs()
    check("扫到了跨目录引用(正则没失效)", len(refs) >= 3, f"{len(refs)} 个:{sorted(refs)}")

    for svc in SERVICES:
        mounts = service_mounts(svc, doc)
        check(f"[{svc}] 服务存在且 Project workspace 只读",
              bool(mounts) and bool(workspace_mount(svc, doc)) and workspace_mount(svc, doc)["ro"],
              f"mounts={sorted(mounts)} workspace={workspace_mount(svc, doc)}")

        missing = {
            d: sorted(srcs) for d, srcs in sorted(refs.items())
            if d not in mounts and d not in EXEMPT
        }
        check(f"[{svc}] 每个被引用的目录都挂进容器了", not missing,
              "缺:" + "; ".join(f"{d}({', '.join(s)})" for d, s in missing.items()) if missing else "")

        for d, why in sorted(DECLARATION_DIRS.items()):
            m = mounts.get(d)
            if svc in WRITER_SERVICES:
                check(f"[{svc}] {d}/ 可写(座舱面持 DECLARE)", bool(m) and not m["ro"],
                      (f"{m['raw']} —— 只读会让写在运行时才炸;{why}" if m else f"未挂载;{why}"))
            else:
                check(f"[{svc}] {d}/ 只读(打工面不持 DECLARE,ADR 0009 单写者)",
                      bool(m) and m["ro"],
                      (f"{m['raw']} —— 打工面不该能写声明层" if m else "未挂载(快照要读它)"))

    for svc in ("brain-mcp", "brain-mcp-orchestrator", "brain-mcp-cockpit-bot", "hermes-agent"):
        mounts = service_mounts(svc, doc)
        check(f"[{svc}] Task protocol 只读挂载", "task" in mounts and mounts["task"]["ro"],
              (mounts.get("task") or {}).get("raw", "未挂载"))

    for svc in SERVICES + ("hermes-agent",):
        mounts = service_mounts(svc, doc)
        required = ("context", "workitem", "docs") if svc in SERVICES else ("workitem",)
        check(f"[{svc}] required contracts 只读挂载",
              all(name in mounts and mounts[name]["ro"] for name in required),
              str({name: (mounts.get(name) or {}).get("raw", "未挂载") for name in required}))

    thin_backends = service_environment("brain-mcp", doc).get("OC_TASK_ENABLED_BACKEND_REFS", "")
    check("[brain-mcp] thin 面未启 backend 写路径", TASK_BACKEND_REF not in thin_backends)
    bot_backends = service_environment("brain-mcp-cockpit-bot", doc).get("OC_TASK_ENABLED_BACKEND_REFS", "")
    check("[brain-mcp-cockpit-bot] WorkItem 只走 direct Task,未启 Hermes backend", TASK_BACKEND_REF not in bot_backends)
    for svc in ("brain-mcp-orchestrator", "hermes-agent"):
        enabled = service_environment(svc, doc).get("OC_TASK_ENABLED_BACKEND_REFS", "")
        check(f"[{svc}] 显式启用 Hermes Task adapter", TASK_BACKEND_REF in enabled, enabled)
    receipts = service_environment("hermes-agent", doc).get("OC_TASK_RECEIPTS_ENABLED", "")
    check("[hermes-agent] Task receipt 写路径默认关闭且可显式发布",
          receipts == "${OC_TASK_RECEIPTS_ENABLED:-0}", receipts)

    stale = sorted(d for d in EXEMPT if d not in refs)
    check("EXEMPT 里没有失效条目(豁免清单保持诚实)", not stale, f"已无人引用,该删:{stale}")

    ok, bad = sum(_results), len(_results) - sum(_results)
    print(f"\nselftest_mounts: {ok} 过 · {bad} 败")
    return bad == 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
