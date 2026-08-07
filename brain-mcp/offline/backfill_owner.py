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


# ── WorkItem(ADR 0097 W2:真相源从 YAML 换到 oc.db 的 workitem 表)────────────
def scan_workitems(owner, apply_changes=False):
    """`created_by_ref` 不是真实用户的 → 改成 `principal://<owner>`。

    判据是"**指向的 id 不在用户表里**",而不是"等于 principal://founder" ——
    后者会漏掉别的历史默认值,而前者对任何历史值都成立。

    ⚠️ **刻意绕过 `workitem_store.replace()`**:`created_by_ref` 是
    `IDENTITY_FIELDS` 之一,正常业务写路径拒绝改它(owner 是租户不变式)。
    这个工具存在的全部意义就是修那条不变式建立**之前**留下的错误种子数据 ——
    与旧实现直接改 YAML 文件、绕过 store 的性质完全一样,只是绕过的对象从
    "文件系统"变成"DB 行"。改完立即重新导出那一行,不等下次业务写触发 ——
    否则磁盘上的 YAML 会带着旧 owner 停留到不确定的将来。
    """
    import oc_export
    import oc_store
    known = set(users_store.active_ids())
    changes = []
    try:
        with oc_store.connect_closing() as conn:
            rows = conn.execute("SELECT ref, doc FROM workitem").fetchall()
    except Exception as error:  # noqa: BLE001
        return [("workitem", "-", "读不了(跳过)", "%s: %s" % (type(error).__name__, error))]
    touched = []
    for row in rows:
        doc = json.loads(row["doc"])
        current = str(doc.get("created_by_ref") or "")
        who = current.split("://", 1)[-1] if "://" in current else ""
        if who in known:
            continue                      # 已经是真实用户,不动
        target = "principal://%s" % owner
        changes.append(("workitem", row["ref"], current or "(缺)", target))
        if apply_changes:
            doc["created_by_ref"] = target
            touched.append((row["ref"], json.dumps(doc, ensure_ascii=False)))
    if apply_changes and touched:
        with oc_store.connect_closing() as conn:
            with oc_store.txn(conn):
                for ref, doc_json in touched:
                    conn.execute(
                        "UPDATE workitem SET owner=?, doc=? WHERE ref=?", (owner, doc_json, ref))
            for ref, _doc_json in touched:
                oc_export.export_workitem(conn, ref)
    return changes


# ── 会话(ADR 0097 W3:真相源从 index.json 换到 oc.db 的 session 表)───────────
def scan_sessions(owner, apply_changes=False):
    """`owner: "founder:me"` 这类复合串 → 裸 user id。

    ⚠️ 直接读写 `session` 表的 `owner` 列 + `doc` 里内嵌的 `owner` 字段 ——
    两处必须一起改(索引列是查询用的投影,`doc` 才是 `session_tools.get()` 实际
    返回给调用方的那份)。只改一处会做出"列表里对了、详情里还是旧值"这种漂移。
    """
    import oc_store
    known = set(users_store.active_ids())
    changes = []
    try:
        with oc_store.connect_closing() as conn:
            rows = conn.execute("SELECT id, owner, doc FROM session").fetchall()
    except Exception as error:  # noqa: BLE001
        return [("session", "-", "读不了(跳过)", "%s: %s" % (type(error).__name__, error))]
    touched = []
    for row in rows:
        current = str(row["owner"] or "")
        if current in known:
            continue
        changes.append(("session", row["id"], current or "(缺)", owner))
        if apply_changes:
            doc = json.loads(row["doc"])
            doc["owner"] = owner
            touched.append((row["id"], json.dumps(doc, ensure_ascii=False)))
    if apply_changes and touched:
        with oc_store.connect_closing() as conn:
            with oc_store.txn(conn):
                for session_id, doc_json in touched:
                    conn.execute(
                        "UPDATE session SET owner=?, doc=? WHERE id=?",
                        (owner, doc_json, session_id))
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
