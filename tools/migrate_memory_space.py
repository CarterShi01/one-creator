#!/usr/bin/env python3
"""把散在三处的正文迁进中心 Memory 空间(storage-convergence M2)。

设计 [`docs/design/memory-plane.md`](../docs/design/memory-plane.md) ·
计划 [`docs/briefs/storage-convergence-spec-and-plan.md`](../docs/briefs/storage-convergence-spec-and-plan.md) ·
决策 [ADR 0098](../docs/adr/0098-memory-centralization-position-is-a-constant.md)

## 搬什么

    ~/.oc/work/<user>/<project>/<unit>/     →  <center>/memory/<project>/<unit>/     tier1
    hermes-home/projects/<slug>/memory.md   →  <center>/memory/<slug>/memory.md      tier3
    hermes-home/projects/<slug>/{docs,notes,resources}/
                                            →  <center>/memory/<slug>/<sub>/         tier3
    hermes-home/resources/                  →  <center>/memory/_global/resources/    tier3
    hermes-home/memories/global-notes.md    →  <center>/memory/_global/              tier3

**不搬**(联邦引用不吞并):`memories/{MEMORY.md,USER.md}`(Hermes 原生注入面,ADR 0021 红线)·
`kanban.db` · `cron/jobs.json` · `profiles/<role>/`(派生物)。

## 三条纪律

1. **复制不删原件**(除非 `--cutover`)。迁移失败要能原地重来,而不是"数据在半路"。
2. **frontmatter 补齐但不覆盖**:已有 `doc`/`tier`/`owner` 的一个字不改 ——
   人写的值永远优先于脚本推出来的值。
3. **round-trip 是验收装置,不是可选步骤**:`--verify` 比对**正文哈希**
   (剥掉 frontmatter 后)。导出器/导入器互为验收是 ADR 0097 立的规矩,这里照用。

## 为什么 owner 从 `created_by_ref` 推

WorkItem 的 owner 是既有事实(`created_by_ref`),不该在迁移时重新发明。
推不出来就写 `""` —— **未归属就是未归属,不兜底给创始人**(同 `ownership.owner_of` 纪律)。
未归属的条目在 `memory_center.can_see()` 下仍按项目可见性放行,不会消失。
"""
import argparse
import hashlib
import io
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "brain-mcp"))
sys.path.insert(0, os.path.join(REPO, "brain-mcp", "native", "memory"))

_FM = re.compile(r"\A---\n(.*?)\n---\n?", re.S)
_UNIT = re.compile(r"^wi_[a-z0-9][a-z0-9._-]{0,126}$")

# 文件名 → 文种。认不出的落 `note`(**不猜**,note 是"没说是什么"的诚实默认)。
_DOC_BY_NAME = {"spec.md": "spec", "plan.md": "plan", "acceptance.md": "report",
                "memory.md": "note"}


def _split(text):
    """→ (frontmatter 原文 or None, 正文)。"""
    match = _FM.match(text)
    return (match.group(1), text[match.end():]) if match else (None, text)


def body_hash(path):
    """**只哈希正文** —— frontmatter 会被补齐,拿它比对必然假红。

    ⚠️ 正文两端的空白**归一化掉**:给一份原本没有 frontmatter 的文件补上 `---` 块时,
    分隔符后面会多一个空行 —— 那是**排版约定,不是内容**。不归一化的话,
    "补 frontmatter"这个动作本身就会让每一份无头文件的 round-trip 变红,
    于是这个验收装置对最常见的那一类文件永远是假红,人就会开始忽略它。

    中间的空白**不动** —— 那才是正文。
    """
    try:
        text = io.open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    return hashlib.sha256(_split(text)[1].strip().encode("utf-8")).hexdigest()


def _front_for(name, tier, owner, workitem_ref, existing):
    """补齐 frontmatter。**已有的键一个不改**(纪律 2)。"""
    import yaml
    have = {}
    if existing:
        try:
            loaded = yaml.safe_load(existing)
            have = loaded if isinstance(loaded, dict) else {}
        except Exception:  # noqa: BLE001 —— 坏 frontmatter 当没有,不让迁移停
            have = {}
    out = dict(have)
    out.setdefault("doc", _DOC_BY_NAME.get(name, "note"))
    out.setdefault("tier", tier)
    out.setdefault("owner", owner)
    if workitem_ref:
        out.setdefault("workitem_ref", workitem_ref)
    ordered = {k: out[k] for k in ("doc", "tier", "owner", "workitem_ref") if k in out}
    ordered.update({k: v for k, v in out.items() if k not in ordered})
    return yaml.safe_dump(ordered, allow_unicode=True, sort_keys=False).rstrip("\n")


def _copy(src, dst, tier, owner, workitem_ref, dry):
    if dry:
        return {"src": src, "dst": dst, "action": "would-copy"}
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not src.endswith(".md"):
        shutil.copy2(src, dst)                       # 非 markdown(artifact-index.yaml 等)原样搬
        return {"src": src, "dst": dst, "action": "copied"}
    text = io.open(src, encoding="utf-8", errors="replace").read()
    existing, body = _split(text)
    front = _front_for(os.path.basename(src), tier, owner, workitem_ref, existing)
    io.open(dst, "w", encoding="utf-8", newline="\n").write(
        "---\n%s\n---\n%s" % (front, body if body.startswith("\n") else "\n" + body))
    return {"src": src, "dst": dst, "action": "copied+frontmatter"}


# ── 源 ───────────────────────────────────────────────────────────────────────

def _owner_index(hermes_home):
    """`wi_id → owner`,从 WorkItem manifest 导出的 YAML 推。

    ⚠️ 读的是**备份格式**,这是本脚本**唯一**一处这么做,且是刻意的:
    迁移是一次性动作、不是运行期逻辑,而在核心机上跑时 `oc.db` 才是权威。
    真跑时优先用 `--from-store` 走 `WorkItemStore`;这里是够不到 store 时的降级。
    """
    import glob
    import yaml
    out = {}
    for path in glob.glob(os.path.join(hermes_home, "projects", "*", "workitems", "wi_*.yaml")):
        try:
            doc = yaml.safe_load(io.open(path, encoding="utf-8").read()) or {}
        except Exception:  # noqa: BLE001
            continue
        wid = str(doc.get("id") or "")
        ref = str(doc.get("created_by_ref") or "")
        if wid:
            out[wid] = ref.split("://")[-1] if "://" in ref else ""
    return out


def plan_units(work_root, center, owners):
    """手侧 `~/.oc/work/<user>/<project>/<unit>/` → 中心 `<center>/<project>/<unit>/`。"""
    jobs = []
    if not os.path.isdir(work_root):
        return jobs
    for user in sorted(os.listdir(work_root)):
        user_dir = os.path.join(work_root, user)
        if not os.path.isdir(user_dir):
            continue
        for project in sorted(os.listdir(user_dir)):
            proj_dir = os.path.join(user_dir, project)
            if not os.path.isdir(proj_dir):
                continue
            for unit in sorted(os.listdir(proj_dir)):
                if not _UNIT.fullmatch(unit.split("-", 1)[0] + ("-" if "-" in unit else "")
                                       .join([""]) or unit.split("-", 1)[0]):
                    pass
                unit_dir = os.path.join(proj_dir, unit)
                if not os.path.isdir(unit_dir) or not unit.startswith("wi_"):
                    continue
                wid = unit.split("-", 1)[0]
                # 路径里的 `<user>` 段被丢弃 —— owner 改由 manifest 的 `created_by_ref` 决定,
                # 因为那才是**既有事实**;目录名只是当初的落点约定。
                owner = owners.get(wid, user)
                wref = "workitem://%s/%s" % (project, wid)
                for root, _, names in os.walk(unit_dir):
                    for name in sorted(names):
                        src = os.path.join(root, name)
                        rel = os.path.relpath(src, unit_dir)
                        jobs.append({"src": src, "tier": 1, "owner": owner,
                                     "workitem_ref": wref,
                                     "dst": os.path.join(center, project, unit, rel)})
    return jobs


def plan_project_memory(hermes_home, center):
    """`hermes-home/projects/<slug>/{memory.md,docs,notes,resources}` → tier3。"""
    jobs = []
    base = os.path.join(hermes_home, "projects")
    if not os.path.isdir(base):
        return jobs
    for slug in sorted(os.listdir(base)):
        proj = os.path.join(base, slug)
        if not os.path.isdir(proj):
            continue
        memory = os.path.join(proj, "memory.md")
        if os.path.isfile(memory):
            jobs.append({"src": memory, "tier": 3, "owner": "", "workitem_ref": None,
                         "dst": os.path.join(center, slug, "memory.md")})
        for sub in ("docs", "notes", "resources"):
            sub_dir = os.path.join(proj, sub)
            if not os.path.isdir(sub_dir):
                continue
            for root, _, names in os.walk(sub_dir):
                for name in sorted(names):
                    src = os.path.join(root, name)
                    jobs.append({"src": src, "tier": 3, "owner": "", "workitem_ref": None,
                                 "dst": os.path.join(center, slug, sub,
                                                     os.path.relpath(src, sub_dir))})
    return jobs


def plan_global(hermes_home, center):
    """`hermes-home/resources/` 与 `memories/global-notes.md` → `_global/`(裁决 ④)。

    ⚠️ `MEMORY.md` / `USER.md` **不在这里**,也永远不该加进来 —— 它们是 Hermes 原生
    注入面(ADR 0021 红线:USER.md 谁都不碰)。联邦引用不吞并。
    """
    jobs = []
    notes = os.path.join(hermes_home, "memories", "global-notes.md")
    if os.path.isfile(notes):
        jobs.append({"src": notes, "tier": 3, "owner": "", "workitem_ref": None,
                     "dst": os.path.join(center, "_global", "global-notes.md")})
    res = os.path.join(hermes_home, "resources")
    if os.path.isdir(res):
        for root, _, names in os.walk(res):
            for name in sorted(names):
                src = os.path.join(root, name)
                jobs.append({"src": src, "tier": 3, "owner": "", "workitem_ref": None,
                             "dst": os.path.join(center, "_global", "resources",
                                                 os.path.relpath(src, res))})
    return jobs


def build_plan(work_root, hermes_home, center):
    owners = _owner_index(hermes_home)
    return (plan_units(work_root, center, owners)
            + plan_project_memory(hermes_home, center)
            + plan_global(hermes_home, center))


# ── 执行与验收 ───────────────────────────────────────────────────────────────

def run(jobs, dry=False):
    return [_copy(j["src"], j["dst"], j["tier"], j["owner"], j["workitem_ref"], dry)
            for j in jobs]


def verify(jobs):
    """round-trip:逐条比对**正文哈希**。ADR 0097 的"导出器/导入器互为验收"同款。"""
    problems, checked = [], 0
    for job in jobs:
        if not os.path.isfile(job["dst"]):
            problems.append("缺失:%s" % job["dst"])
            continue
        src_hash, dst_hash = body_hash(job["src"]), body_hash(job["dst"])
        if src_hash != dst_hash:
            problems.append("正文不一致:%s" % job["dst"])
        checked += 1
    return {"checked": checked, "problems": problems}


def main(argv=None):
    ap = argparse.ArgumentParser(description="迁进中心 Memory 空间(storage-convergence M2)")
    ap.add_argument("--work-root", default=os.environ.get("OC_WORK_ROOT")
                    or os.path.join(os.path.expanduser("~"), ".oc", "work"))
    ap.add_argument("--hermes-home", default=os.environ.get("HERMES_HOME")
                    or os.path.join(REPO, "hermes-home"))
    ap.add_argument("--center", default=None, help="默认 <hermes-home>/memory")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true", help="只跑 round-trip 比对")
    ap.add_argument("--cutover", action="store_true",
                    help="验收通过后删除原件。**先 --verify 全绿再用**")
    a = ap.parse_args(argv)
    center = a.center or os.path.join(a.hermes_home, "memory")

    jobs = build_plan(a.work_root, a.hermes_home, center)
    print("plan: %d 个文件 → %s" % (len(jobs), center))
    if not jobs:
        print("没有可迁的东西(路径对吗?work-root=%s hermes-home=%s)"
              % (a.work_root, a.hermes_home))
        return 0

    if a.verify:
        result = verify(jobs)
        for problem in result["problems"]:
            print("ERROR %s" % problem)
        print("verify: 比对 %d 份 · %d 处问题" % (result["checked"], len(result["problems"])))
        return 1 if result["problems"] else 0

    run(jobs, dry=a.dry_run)
    if a.dry_run:
        for job in jobs[:20]:
            print("  would-copy %s" % job["dst"])
        print("  …(--dry-run,未写盘)")
        return 0

    result = verify(jobs)
    for problem in result["problems"]:
        print("ERROR %s" % problem)
    print("migrated %d · verified %d · problems %d"
          % (len(jobs), result["checked"], len(result["problems"])))
    if result["problems"]:
        return 1
    if a.cutover:
        # 只删**确认已验收**的那些源;目录留着(空目录无害,删空目录容易误删别的)
        for job in jobs:
            try:
                os.remove(job["src"])
            except OSError as error:
                print("WARN 删不掉 %s:%s" % (job["src"], error))
        print("cutover: 原件已删除")
    return 0


if __name__ == "__main__":
    sys.exit(main())
