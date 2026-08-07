"""brain-mcp · 迁移脚本的红绿例(storage-convergence M2a)。

守四条:

1. **路径里的 `<user>` 段被丢掉**,owner 改由 `created_by_ref` 决定 —— 目录名只是
   当初的落点约定,`created_by_ref` 才是既有事实。
2. **frontmatter 补齐但不覆盖** —— 人写的值永远优先于脚本推出来的。
3. **round-trip 比对的是正文哈希**(剥掉 frontmatter),否则补齐动作本身会让它假红。
4. **`MEMORY.md` / `USER.md` 永不进计划** —— Hermes 原生注入面,ADR 0021 红线。
   这一条用**负例**守:不是"我们没写搬它的代码",是"喂给它也不会搬"。
"""
import io
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))

import migrate_memory_space as M  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


ROOT = tempfile.mkdtemp(prefix="oc-migrate-")
WORK = os.path.join(ROOT, "work")
HOME = os.path.join(ROOT, "hermes-home")
CENTER = os.path.join(ROOT, "center")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)


try:
    # 手侧单元:目录里的 user 是 `oldhand`,而 manifest 说 owner 是 `alice`
    unit = os.path.join(WORK, "oldhand", "one-creator", "wi_mig01-demo")
    write(os.path.join(unit, "context", "spec.md"), "# Spec\n\nBODY-SENTINEL\n")
    write(os.path.join(unit, "context", "plan.md"),
          "---\ndoc: plan\ntier: 1\nowner: HANDWRITTEN\n---\n\n# Plan\n\nKEEP-MINE\n")
    write(os.path.join(unit, "artifact-index.yaml"), "workitem_ref: workitem://one-creator/wi_mig01\n")
    write(os.path.join(HOME, "projects", "one-creator", "workitems", "wi_mig01.yaml"),
          "id: wi_mig01\ncreated_by_ref: principal://alice\n")
    # 项目长期记忆 + 全局
    write(os.path.join(HOME, "projects", "one-creator", "memory.md"), "# 项目记忆\n\nTIER3-SENTINEL\n")
    write(os.path.join(HOME, "memories", "global-notes.md"), "# 全局收集箱\n\nGLOBAL-SENTINEL\n")
    write(os.path.join(HOME, "resources", "api", "notes.md"), "# 共享资料\n")
    # ★ 红线:这两份必须永不出现在计划里
    write(os.path.join(HOME, "memories", "MEMORY.md"), "# 绝不该被搬\n")
    write(os.path.join(HOME, "memories", "USER.md"), "# 绝不该被搬\n")

    jobs = M.build_plan(WORK, HOME, CENTER)
    dsts = [j["dst"].replace(os.sep, "/") for j in jobs]

    # ── ④ 红线负例(先测,它最要紧)────────────────────────────────────────
    check("★ MEMORY.md 不在迁移计划里(Hermes 原生注入面,ADR 0021 红线)",
          not any("MEMORY.md" in d for d in dsts), [d for d in dsts if "MEMORY" in d])
    check("★ USER.md 不在迁移计划里",
          not any("USER.md" in d for d in dsts), [d for d in dsts if "USER" in d])

    # ── ① 路径里的 user 段消失,owner 来自 created_by_ref ────────────────────
    check("路径里没有 <user> 段", not any("/oldhand/" in d for d in dsts), dsts[:3])
    check("单元落 <center>/<project>/<unit>/",
          any(d.endswith("center/one-creator/wi_mig01-demo/context/spec.md") for d in dsts), dsts)
    _n = lambda j: j["dst"].replace(os.sep, "/")
    spec_job = next(j for j in jobs if _n(j).endswith("spec.md"))
    check("★ owner 取 created_by_ref 而不是目录名", spec_job["owner"] == "alice", spec_job)
    check("tier1 带 workitem_ref 锚", spec_job["workitem_ref"] == "workitem://one-creator/wi_mig01")

    tier3 = next(j for j in jobs if _n(j).endswith("one-creator/memory.md"))
    check("项目记忆是 tier3", tier3["tier"] == 3)
    check("全局落 _global/", any("center/_global/global-notes.md" in d for d in dsts), dsts)

    # ── 跑 ──────────────────────────────────────────────────────────────────
    M.run(jobs)
    spec_out = os.path.join(CENTER, "one-creator", "wi_mig01-demo", "context", "spec.md")
    plan_out = os.path.join(CENTER, "one-creator", "wi_mig01-demo", "context", "plan.md")
    idx_out = os.path.join(CENTER, "one-creator", "wi_mig01-demo", "artifact-index.yaml")

    # ── ② frontmatter 补齐但不覆盖 ──────────────────────────────────────────
    import yaml
    spec_front = yaml.safe_load(M._split(io.open(spec_out, encoding="utf-8").read())[0])
    check("没有 frontmatter 的补齐了四键",
          set(("doc", "tier", "owner", "workitem_ref")) <= set(spec_front), spec_front)
    check("文种从文件名推(spec.md → spec)", spec_front["doc"] == "spec", spec_front)
    plan_front = yaml.safe_load(M._split(io.open(plan_out, encoding="utf-8").read())[0])
    check("★ 已有的 owner 一个字不改(人写的优先于脚本推的)",
          plan_front["owner"] == "HANDWRITTEN", plan_front)
    check("非 markdown 原样搬(artifact-index.yaml 不加 frontmatter)",
          os.path.isfile(idx_out)
          and not io.open(idx_out, encoding="utf-8").read().startswith("---\ndoc:"))

    # ── ③ round-trip ────────────────────────────────────────────────────────
    result = M.verify(jobs)
    check("★ round-trip 全绿(比对正文哈希,补 frontmatter 不算改)",
          not result["problems"], result["problems"])
    check("正文真的搬过去了", "BODY-SENTINEL" in io.open(spec_out, encoding="utf-8").read())
    check("人写的正文没被动", "KEEP-MINE" in io.open(plan_out, encoding="utf-8").read())

    # 篡改一份 → verify 必须红(否则这个装置是假的)
    io.open(spec_out, "a", encoding="utf-8").write("\nTAMPERED\n")
    check("★ 篡改后 verify 变红(验收装置本身是真的)", M.verify(jobs)["problems"])

    # ── 复制不删原件 ────────────────────────────────────────────────────────
    check("默认不删原件(失败要能原地重来)",
          os.path.isfile(os.path.join(unit, "context", "spec.md")))

finally:
    shutil.rmtree(ROOT, ignore_errors=True)

print(f"\nmemory migration selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
