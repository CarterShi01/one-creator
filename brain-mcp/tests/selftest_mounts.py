#!/usr/bin/env python3
"""Test container mount inventory matches code cross-directory imports."""
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
REPO = os.path.dirname(BRAIN)
COMPOSE = os.path.join(REPO, "docker-compose.yml")
PREFIX = "/one-creator/"

SERVICES = ("brain-mcp-orchestrator", "brain-mcp-cockpit-bot")

# 扫这些顶层目录下的 .py —— 即"会跑在那两个容器里的代码"。
# :`dumper/` 已并入 `brain-mcp/`;后续重构落到 app/ · domains/ · kernel/ · usecases/。
SCAN = ("brain-mcp",)
RETIRED_RUNTIME_FILES = {
}

# 引用了 <repo根>/X 但**故意不挂 X** 的,连同理由。
# ⚠️ 加条目前先问:是真不用挂,还是漏挂了?这张表是给"设计上就不该在容器文件系统里"的东西用的。
EXEMPT = {
    ".env": "密钥经 compose environment: 注入,不进容器文件系统;lark_notify 侧有 fallback 且缺失即降级",
}

STORAGE_MOUNT = "/var/lib/one-creator/storage"
STORAGE_SOURCE = "${OC_STORAGE_ROOT:-./oc-storage}"
CONTEXTURE_MOUNT = "/opt/contexture"
CONTEXTURE_SOURCE = "../Contexture"

# **写**目标 —— 挂成 :ro 会让写操作在运行时才炸(而且是部分功能炸,不是启动就炸)。
#
# 谁该能写由 persona 定:`kernel/boundary/persona.py` 里 `DECLARE ⊆ COCKPIT_ONLY`,
# 所以 `server.py` 只在座舱面 `declare_api.register()`。打工面挂 `:ro` ——
# 把单写者从 persona 门**再往下钉一层到容器拓扑**:
# persona 判定万一被绕过,内核也不让它写。两面都要能**读**(两面都发 /cockpit/snapshot)。
DECLARATION_DIRS = {
    "team": "oc_app_bridge.team_declaration_mutation 写 team/core 声明层",
    "infra": "infra-manager profile 写 Infra as-code",
}
WRITER_SERVICES = ("brain-mcp-orchestrator", "brain-mcp-cockpit-bot")
# ``oc_app`` is a first-class application dependency rather than a module
# hidden inside brain-mcp.  Every public Brain surface imports the shared
# bridge, so both services must see the exact same read-only application tree.
APPLICATION_CODE_DIRS = {
    "oc_app": "oc_app bridge/domain use cases imported by both Brain MCP services",
}
# os.path.join(_REPO / REPO / _repo / _repo_root(), "X" ...) → 抓第一段 X
_REF = re.compile(
    r"""os\.path\.join\(\s*
        (?:_bootstrap\.)?(?:_REPO|REPO|_repo|_repo_root\(\))\s*,\s*
        ["']([^"'/]+)["']""",
    re.VERBOSE,
)
_DOMAIN_REF = re.compile(
    r"_domain_module\(\s*[\"'][^\"']+[\"']\s*,\s*[\"']([^\"'/]+)[\"']"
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
                if os.path.relpath(p, REPO).replace(os.sep, "/") in RETIRED_RUNTIME_FILES:
                    continue
                with open(p, encoding="utf-8") as f:
                    src = f.read()
                for m in _REF.finditer(src):
                    rel = os.path.relpath(p, REPO).replace(os.sep, "/")
                    out.setdefault(m.group(1), set()).add(rel)
                for m in _DOMAIN_REF.finditer(src):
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


def target_mount(svc, doc, target):
    """Return one short-syntax volume by exact container target."""
    spec = (doc.get("services") or {}).get(svc) or {}
    for value in spec.get("volumes") or []:
        if isinstance(value, dict) and value.get("target") == target:
            return {"source": str(value.get("source") or ""),
                    "ro": bool(value.get("read_only")), "raw": value}
        if not isinstance(value, str):
            continue
        parts = value.rsplit(":", 2)
        if len(parts) >= 2 and parts[1] == target:
            options = parts[2].split(",") if len(parts) > 2 else []
            return {"source": parts[0], "ro": "ro" in options, "raw": value}
    return None


def main():
    with open(COMPOSE, encoding="utf-8") as f:
        doc = yaml.safe_load(f)

    refs = code_refs()
    check("扫到了已知跨目录引用(正则没失效)",
          "team" in refs and ".env" in refs,
          f"{len(refs)} 个:{sorted(refs)}")

    for svc in SERVICES:
        mounts = service_mounts(svc, doc)
        environment = service_environment(svc, doc)
        data_mount = target_mount(svc, doc, STORAGE_MOUNT)
        check(f"[{svc}] 服务存在且 Project workspace 只读",
              bool(mounts) and bool(workspace_mount(svc, doc)) and workspace_mount(svc, doc)["ro"],
              f"mounts={sorted(mounts)} workspace={workspace_mount(svc, doc)}")

        missing = {
            d: sorted(srcs) for d, srcs in sorted(refs.items())
            if d not in mounts and d not in EXEMPT
        }
        check(f"[{svc}] 每个被引用的目录都挂进容器了", not missing,
              "缺:" + "; ".join(f"{d}({', '.join(s)})" for d, s in missing.items()) if missing else "")
        check(f"[{svc}] Storage Catalog 代码只读挂载",
              "storage" in mounts and mounts["storage"]["ro"],
              (mounts.get("storage") or {}).get("raw", "未挂载"))
        framework_mount = target_mount(svc, doc, CONTEXTURE_MOUNT)
        check(f"[{svc}] Contexture 框架只读挂载并在 Python 路径中",
              bool(framework_mount) and framework_mount["ro"]
              and framework_mount["source"] == CONTEXTURE_SOURCE
              and CONTEXTURE_MOUNT in environment.get("PYTHONPATH", "").split(":"),
              f"mount={framework_mount} PYTHONPATH={environment.get('PYTHONPATH')}")
        for directory, reason in APPLICATION_CODE_DIRS.items():
            mount = mounts.get(directory)
            check(f"[{svc}] {directory}/ 应用代码只读挂载",
                  bool(mount) and mount["ro"],
                  (mount or {}).get("raw", "未挂载") + f" —— {reason}")
        check(f"[{svc}] 唯一 Storage 数据根 RW 挂载且 env 同址",
              bool(data_mount) and not data_mount["ro"]
              and data_mount["source"] == STORAGE_SOURCE
              and environment.get("OC_STORAGE_ROOT") == STORAGE_MOUNT,
              f"mount={data_mount} env={environment.get('OC_STORAGE_ROOT')}")
        check(f"[{svc}] 不注入已退役 OC_WORK_ROOT",
              "OC_WORK_ROOT" not in environment,
              environment.get("OC_WORK_ROOT", "未设置"))
        check(f"[{svc}] HERMES_HOME 是 Storage 内 provider 子树",
              environment.get("HERMES_HOME") ==
              STORAGE_MOUNT + "/providers/hermes/home",
              environment.get("HERMES_HOME", "未设置"))
        check(f"[{svc}] 不再直挂 legacy ./hermes-home",
              all(not (isinstance(value, str) and value.startswith("./hermes-home:"))
                  for value in ((doc.get("services") or {}).get(svc) or {}).get("volumes", [])))

        for d, why in sorted(DECLARATION_DIRS.items()):
            m = mounts.get(d)
            if svc in WRITER_SERVICES:
                check(f"[{svc}] {d}/ 可写(座舱面持 DECLARE)", bool(m) and not m["ro"],
                      (f"{m['raw']} —— 只读会让写在运行时才炸;{why}" if m else f"未挂载;{why}"))
            else:
                check(f"[{svc}] {d}/ 只读(打工面不持 DECLARE, 单写者)",
                      bool(m) and m["ro"],
                      (f"{m['raw']} —— 打工面不该能写声明层" if m else "未挂载(快照要读它)"))

    for svc in SERVICES + ("hermes-agent",):
        mounts = service_mounts(svc, doc)
        # Brain's Project/Goal/WorkItem public paths are oc_app-owned and do
        # not mount legacy project/. Hermes portfolio checkup is now OC App
        # too; it retains only goal/ for its still-legacy Goal projection.
        readonly = (("domain", "docs") if svc in SERVICES
                    else ("oc_app", "domain"))
        project = mounts.get("project")
        project_ok = project is None
        check(f"[{svc}] Project 运行时共享契约挂载",
              project_ok and all(name in mounts and mounts[name]["ro"] for name in readonly),
              str({name: (mounts.get(name) or {}).get("raw", "未挂载")
                   for name in readonly}))

    # disclosure_catalog.py 在 import persona 时就读取仓根生成物；它不是某条晚到的
    # HTTP 路径。所有挂入 brain-mcp 代码、可能加载进程内 Brain 的常驻容器都必须
    # 同时拿到只读 `.gen`，否则表现为容器启动即重启循环。
    for svc in SERVICES + ("hermes-agent", "hermes-webui"):
        mounts = service_mounts(svc, doc)
        check(f"[{svc}] Brain disclosure catalog 只读挂载",
              ".gen" in mounts and mounts[".gen"]["ro"],
              (mounts.get(".gen") or {}).get("raw", "未挂载"))
        check(f"[{svc}] Architecture 公民只读挂载",
              "architecture" in mounts and mounts["architecture"]["ro"],
              (mounts.get("architecture") or {}).get("raw", "未挂载"))

    for svc, target in (("hermes-agent", "/home/hermes/.hermes"),
                        ("hermes-webui", "/home/hermeswebui/.hermes")):
        provider = target_mount(svc, doc, target)
        full_root = target_mount(svc, doc, STORAGE_MOUNT)
        provider_env = service_environment(svc, doc)
        check(f"[{svc}] 只挂 provider Home、不挂 OC Storage 全根",
              bool(provider) and provider["source"] ==
              STORAGE_SOURCE + "/providers/hermes/home" and not full_root
              and "OC_STORAGE_ROOT" not in provider_env,
              f"provider={provider} full_root={full_root} env-root="
              f"{provider_env.get('OC_STORAGE_ROOT')}")
        check(f"[{svc}] provider 不携带旧 Work Context 根",
              "OC_WORK_ROOT" not in provider_env,
              provider_env.get("OC_WORK_ROOT", "未设置"))

    agent_env = service_environment("hermes-agent", doc)
    webui_env = service_environment("hermes-webui", doc)
    check("Hermes API 与 WebUI 健康探针共用现役 8643",
          agent_env.get("API_SERVER_PORT") == "8643"
          and webui_env.get("HERMES_API_URL") == "http://hermes-agent:8643",
          f"agent={agent_env.get('API_SERVER_PORT')} webui={webui_env.get('HERMES_API_URL')}")

    server_source = open(os.path.join(BRAIN, "server.py"), encoding="utf-8").read()
    check("真实 Brain server 强制 Storage，不允许 legacy business-data fallback",
          "WIRING.wire(required_storage=True)" in server_source)

    otel_env = service_environment("otel-ingest", doc)
    otel_data = target_mount("otel-ingest", doc, STORAGE_MOUNT)
    check("[otel-ingest] 用量台账经 Storage root，不再共享 provider Home",
          bool(otel_data) and otel_data["source"] == STORAGE_SOURCE
          and otel_env.get("OC_STORAGE_ROOT") == STORAGE_MOUNT
          and not target_mount("otel-ingest", doc, "/home/hermes/.hermes"),
          f"mount={otel_data} env={otel_env.get('OC_STORAGE_ROOT')}")

    components = open(os.path.join(REPO, "infra", "core", "components.yaml"),
                      encoding="utf-8").read()
    check("usage-sweep 在 Brain 写 Storage ledger，不借 Hermes Agent 回流 authority",
          "docker exec oc-brain-mcp-orchestrator python3 /one-creator/team/governance/usage/sweep.py"
          in components and "docker exec oc-hermes-agent python3 <repo>/team/governance/usage/sweep.py"
          not in components)

    check("compose 不再挂载 task/ 或注入 OC_TASK_*",
          "./task:" not in open(COMPOSE, encoding="utf-8").read()
          and "OC_TASK_" not in open(COMPOSE, encoding="utf-8").read())

    stale = sorted(d for d in EXEMPT if d not in refs)
    check("EXEMPT 里没有失效条目(豁免清单保持诚实)", not stale, f"已无人引用,该删:{stale}")

    ok, bad = sum(_results), len(_results) - sum(_results)
    print(f"\nselftest_mounts: {ok} 过 · {bad} 败")
    return bad == 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
