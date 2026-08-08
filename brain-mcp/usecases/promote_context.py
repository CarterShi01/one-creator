"""Use case: **promote** —— 跨主体上浮:枝的结论提炼进上一层的根(ADR 0100 ⑤ · brief §6.1)。

## 为什么必须与 compact 分开

二者的失败模式完全不同,这是拆开的**全部**意义:

    compact 失败  →  根变胖。可见、可回滚      → warning,继续
    promote 失败  →  结论**静默丢失**。不可见  → ★ 响亮报错 + 阻断关单流程

若两者用同一套错误处理,拆了等于没拆。

## 与关单的关系(ADR 0062:判断权在人)

**关单是汇总不是门。** 本模块只做两件事:
① 把「这单的东西该上浮到哪」摆成一张清单(`--dry-run`,不落盘,人看过再执行);
② 跑**孤儿闸** —— 只拦「没有去向」,**不替人判「该不该留」**。
孤儿闸拦的是声明缺陷(没人说过这条 carrier 去哪),不可能因为「人还没决定」而红。

## 验收(brief §6.4,须在核心机 —— 存量 WorkItem 在那)

    python3 -m usecases.promote_context --workitem <ref> --dry-run
"""

import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from context import api  # noqa: E402

_SUBJECT_ORDER = ("hand-session", "workitem", "project", "principal")


class PromoteBlocked(RuntimeError):
    """★ 上浮不成立 —— **必须响亮**。

    静默吞掉它就等于把「结论丢了」变成「什么都没发生」,而后者看起来一切正常。
    `memory-plane.md` §0 那句「关单收割一次都没跑通过」就有这一份成因。
    """


def orphans(subject, repo_root=None):
    """孤儿闸:该 subject 下每条 carrier 必须命中 promote_to 或 evict。规则住声明侧。"""
    return api.orphan_errors(subject, repo_root)


def plan(subject, repo_root=None):
    """该 subject 终结时的上浮/退役清单。**不落盘。**"""
    rows = []
    for item in api.carriers(repo_root):
        if item.get("subject") != subject or item.get("truth_owner") == "federated":
            continue
        targets = list(item.get("promote_to") or [])
        rows.append({
            "id": item.get("id"), "domain": item.get("domain"),
            "promote_to": targets,
            "evict": item.get("evict"),
            "trigger": item.get("trigger"),
            "outcome": ("上浮 → %s" % " · ".join(targets)) if targets
                       else ("退役 → %s" % item.get("evict") if item.get("evict") else "★ 无去向"),
        })
    return rows


def run(subject="workitem", repo_root=None, dry_run=True):
    """算清单 + 跑孤儿闸。孤儿即抛 `PromoteBlocked`(响亮 + 阻断,§6.2)。"""
    blocking = orphans(subject, repo_root)
    if blocking:
        raise PromoteBlocked(
            "%s 终结被阻断 —— %d 条 carrier 没有去向:\n  %s"
            % (subject, len(blocking), "\n  ".join(blocking)))
    rows = plan(subject, repo_root)
    if not dry_run:
        raise PromoteBlocked(
            "本机不执行搬运:存量 WorkItem 在核心机(brief §0.3 / §9 交接 B)。"
            "★ 这条也是响亮的 —— 静默跳过搬运正是 harvest 跑不通的老形状。")
    return {"subject": subject, "dry_run": True, "rows": rows}


def _main(argv):
    subject = "workitem"
    for index, token in enumerate(argv):
        if token == "--subject" and index + 1 < len(argv):
            subject = argv[index + 1]
    dry_run = "--dry-run" in argv or "--apply" not in argv
    try:
        outcome = run(subject, dry_run=dry_run)
    except PromoteBlocked as error:
        print("✗ promote 阻断:\n%s" % error)
        return 1                                   # ★ promote 失败必须非零退出
    print("promote 清单 —— subject=%s(dry-run,未落盘)" % outcome["subject"])
    for row in outcome["rows"]:
        print("  · %-16s %-10s %s%s"
              % (row["id"], row["domain"], row["outcome"],
                 "   [trigger=%s]" % row["trigger"] if row["trigger"] else ""))
    print("\n人看过再去掉 --dry-run。关单是汇总不是门(ADR 0062):"
          "孤儿闸只拦「没有去向」,不替人判「该不该留」。")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
