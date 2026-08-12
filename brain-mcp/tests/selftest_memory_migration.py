"""brain-mcp - red/green cases for the migration script
(storage-convergence M2a).

Guards four properties:

1. **The `<user>` segment in the path is dropped**, and ownership
   instead comes from `created_by_ref` -- the directory name was only
   ever a placement convention at write time; `created_by_ref` is the
   actual fact.
2. **Frontmatter is filled in but never overwritten** -- a human-written
   value always takes priority over one the script infers.
3. **The round-trip comparison hashes the body text** (with frontmatter
   stripped), otherwise the fill-in step itself would produce a false
   red.
4. **`MEMORY.md` / `USER.md` never enter the migration plan** -- they
   are Hermes's native injection surface, a hard line. This is guarded
   with a **negative case**: not "we didn't write code to move it," but
   "even if you feed it in, it still won't be moved."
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
    # Hand-side fixture: the directory's user is `oldhand`, but the manifest says owner is `alice`
    unit = os.path.join(WORK, "oldhand", "one-creator", "wi_mig01-demo")
    write(os.path.join(unit, "context", "spec.md"), "# Spec\n\nBODY-SENTINEL\n")
    write(os.path.join(unit, "context", "plan.md"),
          "---\ndoc: plan\ntier: 1\nowner: HANDWRITTEN\n---\n\n# Plan\n\nKEEP-MINE\n")
    write(os.path.join(unit, "artifact-index.yaml"), "workitem_ref: workitem://one-creator/wi_mig01\n")
    write(os.path.join(HOME, "projects", "one-creator", "workitems", "wi_mig01.yaml"),
          "id: wi_mig01\ncreated_by_ref: principal://alice\n")
    # Project long-term memory + global
    write(os.path.join(HOME, "projects", "one-creator", "memory.md"), "# 项目记忆\n\nTIER3-SENTINEL\n")
    write(os.path.join(HOME, "memories", "global-notes.md"), "# 全局收集箱\n\nGLOBAL-SENTINEL\n")
    write(os.path.join(HOME, "resources", "api", "notes.md"), "# 共享资料\n")
    # * Hard line: these two must never appear in the plan
    write(os.path.join(HOME, "memories", "MEMORY.md"), "# 绝不该被搬\n")
    write(os.path.join(HOME, "memories", "USER.md"), "# 绝不该被搬\n")

    jobs = M.build_plan(WORK, HOME, CENTER)
    dsts = [j["dst"].replace(os.sep, "/") for j in jobs]

    # -- 4. Hard-line negative case (test this first, it matters most) --------
    check("★ MEMORY.md 不在迁移计划里(Hermes 原生注入面,ADR 0021 红线)",
          not any("MEMORY.md" in d for d in dsts), [d for d in dsts if "MEMORY" in d])
    check("★ USER.md 不在迁移计划里",
          not any("USER.md" in d for d in dsts), [d for d in dsts if "USER" in d])

    # -- 1. The user segment in the path disappears; owner comes from created_by_ref --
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

    # -- run --------------------------------------------------------------
    M.run(jobs)
    spec_out = os.path.join(CENTER, "one-creator", "wi_mig01-demo", "context", "spec.md")
    plan_out = os.path.join(CENTER, "one-creator", "wi_mig01-demo", "context", "plan.md")
    idx_out = os.path.join(CENTER, "one-creator", "wi_mig01-demo", "artifact-index.yaml")

    # -- 2. frontmatter filled in but never overwritten --------------------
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

    # tamper with one -> verify must fail (otherwise this harness is fake)
    io.open(spec_out, "a", encoding="utf-8").write("\nTAMPERED\n")
    check("★ 篡改后 verify 变红(验收装置本身是真的)", M.verify(jobs)["problems"])

    # -- copy, don't delete the original --------------------------------
    check("默认不删原件(失败要能原地重来)",
          os.path.isfile(os.path.join(unit, "context", "spec.md")))

finally:
    shutil.rmtree(ROOT, ignore_errors=True)

print(f"\nmemory migration selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
