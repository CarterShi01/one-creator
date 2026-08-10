#!/usr/bin/env python3
"""selftest_squad — squad 中心化读写 + .oc/ slug 锚(ADR 0039)。

不上 MCP wire,直接测核心:squad_api._read/_write 往返 + project._marker_slug 的
`.oc/project` 统一唯一锚。临时 OC_PROJECTS_ROOT,不碰真 hermes-home。
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # restructure: tests/ → brain-mcp 根
import _paths  # noqa: F401,E402  (restructure: brain-mcp 子目录入 sys.path → import registry/intent 下的模块)

_ok = 0
_fail = 0


def check(name, cond):
    global _ok, _fail
    if cond:
        _ok += 1
        print(f"✅ {name}")
    else:
        _fail += 1
        print(f"❌ {name}")


def main():
    tmp = tempfile.mkdtemp(prefix="oc-squad-")
    os.environ["OC_PROJECTS_ROOT"] = os.path.join(tmp, "projects")

    import projects_registry as REG
    import squad_api as S
    import project_scope as P

    slug = "demo-proj"

    # 1. 空 → 全空集
    check("empty squad → 空集", S._read(slug) == {"profiles": [], "skills": [], "mcp": [], "plugins": []})

    # 2. squad_path 落在 projects/<slug>/squad.yaml
    check("squad_path 正确", REG.squad_path(slug).endswith(f"projects/{slug}/squad.yaml"))

    # 3. 写 → 读往返
    S._write(slug, {"profiles": ["dev", "qa"], "skills": ["playwright"], "mcp": [], "plugins": []})
    r = S._read(slug)
    check("write→read 往返 profiles", r["profiles"] == ["dev", "qa"])
    check("write→read 往返 skills", r["skills"] == ["playwright"])

    # 4. 文件真落盘 + 有 header
    p = REG.squad_path(slug)
    txt = open(p, encoding="utf-8").read()
    check("squad.yaml 落盘 + header", os.path.isfile(p) and "ADR 0039" in txt)

    # 5. enable/disable 语义(模拟 squad_set 的合并)
    enabled = S._read(slug)
    enabled["profiles"] = sorted(set(enabled["profiles"]) | {"security"})
    S._write(slug, enabled)
    check("enable 追加 security", "security" in S._read(slug)["profiles"])
    enabled = S._read(slug)
    enabled["profiles"] = [n for n in enabled["profiles"] if n != "dev"]
    S._write(slug, enabled)
    check("disable 去掉 dev", "dev" not in S._read(slug)["profiles"])

    # 6. KINDS 边界:cli/toolset 不在手侧 toggle
    check("KINDS 只含 4 类(无 cli/toolset)", set(S.KINDS) == {"profile", "skill", "mcp", "cc-plugin"})

    # 7. .oc/ slug 锚:统一唯一锚 .oc/project
    d1 = tempfile.mkdtemp(prefix="oc-anchor-")
    os.makedirs(os.path.join(d1, ".oc"), exist_ok=True)
    open(os.path.join(d1, ".oc", "project"), "w").write("# c\nalpha\n")
    check(".oc/project 解析(忽略注释行)", P._marker_slug(d1) == "alpha")

    print(f"\n== {_ok}/{_ok + _fail} checks passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
