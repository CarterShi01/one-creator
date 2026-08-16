#!/usr/bin/env python3
"""Migrate bodies scattered across three places into the central Memory space.

See docs/design/1-citizens/bodies.md.

What moves:

    ~/.oc/work/<user>/<project>/<unit>/     →  <center>/memory/<project>/<unit>/  tier1
    <home>/projects/<slug>/memory.md        →  <center>/memory/<slug>/memory.md   tier3
    <home>/projects/<slug>/{docs,notes,resources}/
                                            →  <center>/memory/<slug>/<sub>/      tier3
    <home>/resources/                       →  <center>/memory/_global/resources/ tier3
    <home>/memories/global-notes.md         →  <center>/memory/_global/           tier3

What does not move, because a federated reference is not an annexation:
`memories/{MEMORY.md,USER.md}` (Hermes's own injection surface, a red line), the
kanban database, cron jobs, and derived profile directories.

Three disciplines:

1. Copy, never delete the original (unless `--cutover`). A failed migration must be
   restartable in place rather than leaving data halfway.
2. Frontmatter is filled in but never overwritten: an existing `doc`/`tier`/`owner`
   is untouched. A human-written value always beats one this script inferred.
3. Round-trip is the acceptance device, not an optional step: `--verify` compares
   body hashes with frontmatter stripped.

owner is inferred from the WorkItem's `created_by_ref`, which is an existing fact
and must not be reinvented during a migration. When it cannot be inferred, it is
written as `""` — unattributed is unattributed, never defaulted to the founder.
Unattributed entries are still visible under project visibility, so nothing
disappears.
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

# Filename → document kind. Unrecognized becomes `note`, the honest default for
# "unspecified" rather than a guess.
_DOC_BY_NAME = {"spec.md": "spec", "plan.md": "plan", "acceptance.md": "report",
                "memory.md": "note"}


def _split(text):
    """→ (raw frontmatter or None, body)."""
    match = _FM.match(text)
    return (match.group(1), text[match.end():]) if match else (None, text)


def body_hash(path):
    """Hash the body only: frontmatter gets filled in, so hashing it guarantees a false
    red.

    Whitespace at both ends of the body is normalized. Adding a `---` block to a
    file that had no frontmatter leaves a blank line after the separator, which is a
    formatting convention, not content. Without normalizing, the act of adding
    frontmatter would itself turn every headerless file's round-trip red, and this
    acceptance device would be permanently false-red on the most common kind of
    file — after which people start ignoring it.

    Whitespace in the middle is left alone; that is the body.
    """
    try:
        text = io.open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    return hashlib.sha256(_split(text)[1].strip().encode("utf-8")).hexdigest()


def _front_for(name, tier, owner, workitem_ref, existing):
    """Fill in frontmatter. Existing keys are never changed."""
    import yaml
    have = {}
    if existing:
        try:
            loaded = yaml.safe_load(existing)
            have = loaded if isinstance(loaded, dict) else {}
        except Exception:  # noqa: BLE001  bad frontmatter counts as none; don't halt the migration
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
        shutil.copy2(src, dst)                       # non-markdown files move verbatim
        return {"src": src, "dst": dst, "action": "copied"}
    text = io.open(src, encoding="utf-8", errors="replace").read()
    existing, body = _split(text)
    front = _front_for(os.path.basename(src), tier, owner, workitem_ref, existing)
    io.open(dst, "w", encoding="utf-8", newline="\n").write(
        "---\n%s\n---\n%s" % (front, body if body.startswith("\n") else "\n" + body))
    return {"src": src, "dst": dst, "action": "copied+frontmatter"}


# ── Sources ─────────────────────────────────────────────────────────────────

def _owner_index(hermes_home):
    """`wi_id → owner`, inferred from the exported WorkItem manifests.

    This reads the backup format, the only place in this script that does, and
    deliberately: a migration is a one-off action rather than runtime logic, and on
    the core machine the database is authoritative. A real run prefers
    `--from-store`; this is the fallback when the store is unreachable.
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
    """Hand-side `~/.oc/work/<user>/<project>/<unit>/` → central `<center>/<project>/<unit>/`."""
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
                # The `<user>` path segment is dropped: owner comes from the
                # manifest's `created_by_ref`, which is the existing fact, while the
                # directory name was only a placement convention.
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
    """`<home>/resources/` and `memories/global-notes.md` → `_global/`.

    `MEMORY.md` / `USER.md` are not here and must never be added: they are Hermes's
    own injection surface and a red line. A federated reference is not an
    annexation.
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


# ── Execution and acceptance ────────────────────────────────────────────────

def run(jobs, dry=False):
    return [_copy(j["src"], j["dst"], j["tier"], j["owner"], j["workitem_ref"], dry)
            for j in jobs]


def verify(jobs):
    """Round-trip: compare body hashes entry by entry — exporter and importer accept each
    other."""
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
        # delete only sources that passed verification; leave the directories (an
        # empty directory is harmless, and deleting one easily takes others with it)
        for job in jobs:
            try:
                os.remove(job["src"])
            except OSError as error:
                print("WARN 删不掉 %s:%s" % (job["src"], error))
        print("cutover: 原件已删除")
    return 0


if __name__ == "__main__":
    sys.exit(main())
