"""brain-mcp · tenancy/backfill_owner — 给存量资源补归属(实施计划 W2,一次性、幂等)。

## 它解决什么

W2 之前所有资源都没有真实归属:
  · WorkItem 的 `created_by_ref` 是 `principal://founder`(旧的**进程级**默认,不是人);
  · 会话的 `owner` 是 `founder:xxx` 这种复合串;
  · cron job 压根没有归属(旁表是 W2 才建的)。

不回填的后果**不是报错**,是资源"归不到任何人" → 在每个人的列表里都不出现。
这是刻意选的失败方向(见 `ownership.py`:未归属 ≠ 归创始人),但它意味着
**回填是上线前的必做项**,不是可选优化。

## 纪律

- **默认 dry-run**,`--apply` 才真写;
- 真写前**先备份**(`<file>.bak-<时间戳>`);
- **幂等**:跑完再跑一次 dry-run 应该输出为空;
- 逐条打印 diff,不做"静默修好了"。

## 用法

    python brain-mcp/tenancy/backfill_owner.py --owner carter              # 看会改什么
    python brain-mcp/tenancy/backfill_owner.py --owner carter --apply      # 真改
    python brain-mcp/tenancy/backfill_owner.py --owner carter              # 再跑:应为空
"""
import argparse
import json
import os
import shutil
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_BRAIN = os.path.dirname(_HERE)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)

import _paths  # noqa: F401,E402
import ownership as OWN  # noqa: E402
import users_store  # noqa: E402


def _backup(path):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = "%s.bak-%s" % (path, stamp)
    shutil.copy2(path, target)
    return target


def _home():
    home = os.environ.get("HERMES_HOME")
    if not home:
        home = os.path.join(os.path.dirname(_BRAIN), "hermes-home")
    return os.path.abspath(os.path.expanduser(home))


# ── WorkItem ────────────────────────────────────────────────────────────────
def scan_workitems(owner, apply_changes=False):
    """`created_by_ref` 不是真实用户的 → 改成 `principal://<owner>`。

    判据是"**指向的 id 不在用户表里**",而不是"等于 principal://founder" ——
    后者会漏掉别的历史默认值,而前者对任何历史值都成立。
    """
    import yaml
    root = os.environ.get("OC_WORKITEM_ROOT") or os.path.join(_home(), "projects")
    known = set(users_store.active_ids())
    changes = []
    if not os.path.isdir(root):
        return changes
    for slug in sorted(os.listdir(root)):
        directory = os.path.join(root, slug, "workitems")
        if not os.path.isdir(directory):
            continue
        for filename in sorted(os.listdir(directory)):
            if not (filename.startswith("wi_") and filename.endswith(".yaml")):
                continue
            path = os.path.join(directory, filename)
            try:
                with open(path, encoding="utf-8") as stream:
                    doc = yaml.safe_load(stream) or {}
            except Exception as error:  # noqa: BLE001
                changes.append(("workitem", path, "读不了(跳过)", str(error)))
                continue
            current = str(doc.get("created_by_ref") or "")
            who = current.split("://", 1)[-1] if "://" in current else ""
            if who in known:
                continue                      # 已经是真实用户,不动
            target = "principal://%s" % owner
            changes.append(("workitem", path, current or "(缺)", target))
            if apply_changes:
                _backup(path)
                doc["created_by_ref"] = target
                with open(path, "w", encoding="utf-8", newline="\n") as stream:
                    yaml.safe_dump(doc, stream, allow_unicode=True, sort_keys=False)
    return changes


# ── 会话 ────────────────────────────────────────────────────────────────────
def scan_sessions(owner, apply_changes=False):
    """`owner: "founder:me"` 这类复合串 → 裸 user id。"""
    root = os.environ.get("OC_SESSIONS_ROOT") or os.path.join(_home(), "cockpit", "sessions")
    path = os.path.join(root, "index.json")
    known = set(users_store.active_ids())
    changes = []
    if not os.path.isfile(path):
        return changes
    try:
        with open(path, encoding="utf-8") as stream:
            doc = json.load(stream)
    except Exception as error:  # noqa: BLE001
        return [("session", path, "读不了(跳过)", str(error))]
    sessions = doc.get("sessions") if isinstance(doc, dict) else None
    if not isinstance(sessions, list):
        return changes
    touched = False
    for item in sessions:
        current = str((item or {}).get("owner") or "")
        if current in known:
            continue
        changes.append(("session", item.get("id", "?"), current or "(缺)", owner))
        if apply_changes:
            item["owner"] = owner
            touched = True
    if apply_changes and touched:
        _backup(path)
        with open(path, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(doc, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return changes


# ── cron ────────────────────────────────────────────────────────────────────
def scan_cron(owner, apply_changes=False):
    """旁表里没登记的 job → 登记给 owner。

    读 job 列表要经反腐层(`hermes_native`);裸 host 上没有 hermes 就跳过,
    并**明说跳过了** —— 静默跳过会让人以为回填完整了。
    """
    changes = []
    try:
        import hermes_native
        jobs = hermes_native.cron_jobs().list_jobs(include_disabled=True) or []
    except Exception as error:  # noqa: BLE001
        return [("cron", "-", "跳过(取不到 job 列表)", type(error).__name__)]
    for job in jobs:
        job_id = str(getattr(job, "id", None) or (job or {}).get("id") or "")
        if not job_id or OWN.owner_of("cron", job_id):
            continue
        changes.append(("cron", job_id, "(未归属)", owner))
        if apply_changes:
            OWN.claim("cron", job_id, owner)
    return changes


# ── 手(admission key)────────────────────────────────────────────────────────
def scan_hands(owner, apply_changes=False):
    """`admission_keys.json` 里没有 `user` 的 legacy 条目 → 补成 owner。"""
    import admission
    changes = []
    path = admission.DEFAULT_PATH
    if not os.path.isfile(path):
        return changes
    entries = admission.list_entries(path=path)
    touched = False
    for entry in entries:
        if entry.get("revoked") or entry.get("user"):
            continue
        changes.append(("hand", entry.get("label", "?"), "(未归属)", owner))
        if apply_changes:
            entry["user"] = owner
            touched = True
    if apply_changes and touched:
        _backup(path)
        with open(path, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(entries, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return changes


SCANNERS = (
    ("WorkItem", scan_workitems),
    ("会话", scan_sessions),
    ("cron", scan_cron),
    ("手", scan_hands),
)


def main(argv=None):
    ap = argparse.ArgumentParser(description="给存量资源补归属(默认 dry-run)")
    ap.add_argument("--owner", required=True, help="归给谁(必须是用户表里的 active 用户)")
    ap.add_argument("--apply", action="store_true", help="真写(默认只看不改)")
    ap.add_argument("--only", choices=[n for n, _ in SCANNERS], help="只跑某一类")
    args = ap.parse_args(argv)

    if args.owner not in set(users_store.active_ids()):
        print("✗ %s 不是用户表里的 active 用户。先建:" % args.owner)
        print("    python brain-mcp/tenancy/users_store.py bootstrap %s --password <pw>" % args.owner)
        return 1

    total, skipped = 0, []
    for name, scanner in SCANNERS:
        if args.only and args.only != name:
            continue
        try:
            rows = scanner(args.owner, args.apply)
        except Exception as error:  # noqa: BLE001
            print("✗ [%s] 扫描失败:%s: %s" % (name, type(error).__name__, error))
            return 1
        # "跳过"不是变更 —— 把它算进 total 会让幂等自检永远看起来不干净,
        # 而幂等自检的全部价值就在于它能干净。
        changes = [r for r in rows if not str(r[2]).startswith(("跳过", "读不了"))]
        skipped += [(name,) + r for r in rows if r not in changes]
        if not changes:
            print("· [%s] 无需回填" % name)
            continue
        print("%s [%s] %d 条:" % ("✎" if args.apply else "?", name, len(changes)))
        for kind, target, before, after in changes:
            print("    %-9s %-52s %s → %s" % (kind, str(target)[-52:], before, after))
        total += len(changes)

    if skipped:
        # 明说跳过了什么。静默跳过会让人以为回填完整了 —— 而没归属的资源
        # 不会报错,只是**在每个人的列表里都不出现**,极难反查到根因。
        print("\n⚠ 跳过 %d 项(未回填 —— 不等于「无需回填」):" % len(skipped))
        for name, kind, target, why, detail in skipped:
            print("    [%s] %s %s(%s)" % (name, kind, why, detail))
        print("  → 这些资源仍然**没有归属**,谁都读不到。补齐环境后重跑。")

    if not args.apply and total:
        print("\n以上是 **dry-run**。确认无误后加 --apply 真写(会先备份)。")
    elif args.apply:
        print("\n✓ 回填完成 %d 条。再跑一次不带 --apply 应输出为空(幂等自检)。" % total)
    elif not skipped:
        print("\n✓ 没有需要回填的东西。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
