#!/usr/bin/env python3
"""selftest_squad — squad 中心化读写 + .oc/ slug 锚(ADR 0039)。

不上 MCP wire,直接测核心:squad_api._read/_write 往返 + project._marker_slug 的
`.oc/project` 统一锚 + legacy `.oc-project` 兼容。临时 OC_PROJECTS_ROOT,不碰真 hermes-home。
"""
import os
import sys
import tempfile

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
    import project as P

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
    check("KINDS 只含 4 类(无 cli/toolset)", set(S.KINDS) == {"profile", "skill", "mcp", "plugin"})

    # 7. .oc/ slug 锚:统一 .oc/project + legacy .oc-project 兼容 + .oc/ 优先
    d1 = tempfile.mkdtemp(prefix="oc-anchor-")
    os.makedirs(os.path.join(d1, ".oc"), exist_ok=True)
    open(os.path.join(d1, ".oc", "project"), "w").write("alpha\n")
    check(".oc/project 解析", P._marker_slug(d1) == "alpha")

    d2 = tempfile.mkdtemp(prefix="oc-legacy-")
    open(os.path.join(d2, ".oc-project"), "w").write("# c\nbeta\n")
    check("legacy .oc-project 兼容", P._marker_slug(d2) == "beta")

    d3 = tempfile.mkdtemp(prefix="oc-both-")
    os.makedirs(os.path.join(d3, ".oc"), exist_ok=True)
    open(os.path.join(d3, ".oc", "project"), "w").write("newkey\n")
    open(os.path.join(d3, ".oc-project"), "w").write("oldkey\n")
    check(".oc/ 优先于 legacy", P._marker_slug(d3) == "newkey")

    print(f"\n== {_ok}/{_ok + _fail} checks passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
