"""Use case: **compact** —— 层内就地精简,**不跨主体**(ADR 0100 ⑤ · brief §6.1)。

`harvest` 一个 token 此前同时要求「搬正文」与「改索引」,却没有任何地方说清次序与失败处置。
拆成两个动作之后,本模块只做前者的层内那半:把一层的**根**压回预算内,不动别的层。

## 失败处置(★ 与 promote **必须不同**,否则拆了等于没拆)

    compact 失败  →  根变胖。**可见、可回滚** → 记 warning,继续
    promote 失败  →  结论静默丢失。不可见   → 响亮报错并阻断(见 promote_context.py)

## 幂等

同一份输入跑两次结果相同 —— 精简是「压到预算内」不是「每次砍一刀」。
`compact: never` 的 carrier 一律跳过(append 档:`append + never ≡ archive`,§4.3)。
"""

import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from context import api  # noqa: E402


class CompactWarning(Warning):
    """compact 失败只是 warning —— 后果是根变胖,可见且可回滚。"""


def plan(subject, repo_root=None):
    """列出该 subject 下**可精简**的 carrier 与各自的档位。不落盘。"""
    rows = []
    for item in api.carriers(repo_root):
        if item.get("subject") != subject:
            continue
        mode = item.get("compact")
        if not mode or mode == "never":
            continue                      # archive 档:全收不可变,精简它才是 bug
        rows.append({"id": item.get("id"), "domain": item.get("domain"),
                     "compact": mode, "budget": item.get("budget"),
                     "root": bool(item.get("root")), "medium": item.get("medium")})
    return rows


def run(subject, repo_root=None, apply=False):
    """执行层内精简。**本轮只出计划**,搬运在核心机跑(brief §9 交接 B)。

    返回 `{"subject", "planned", "warnings", "applied"}`;失败进 `warnings`,**不抛**。
    """
    result = {"subject": subject, "planned": [], "warnings": [], "applied": False}
    try:
        result["planned"] = plan(subject, repo_root)
    except Exception as error:            # noqa: BLE001 —— compact 的失败是 warning,不是阻断
        result["warnings"].append("compact 计划算不出来(%s: %s)—— 根会变胖,但可见可回滚"
                                  % (type(error).__name__, error))
        return result
    if apply:
        result["warnings"].append(
            "本机不执行搬运:存量正文在核心机(brief §0.3 / §9 交接 B)。"
            "计划已出,去核心机 apply。")
    return result


def _main(argv):
    subject = "workitem"
    for index, token in enumerate(argv):
        if token == "--subject" and index + 1 < len(argv):
            subject = argv[index + 1]
    outcome = run(subject, apply="--apply" in argv)
    print("compact 计划 —— subject=%s" % outcome["subject"])
    if not outcome["planned"]:
        print("  (没有可精简的 carrier:该主体下全是 compact: never 的 archive 档)")
    for row in outcome["planned"]:
        print("  · %-16s %-10s compact=%-9s %s%s"
              % (row["id"], row["domain"], row["compact"],
                 "根" if row["root"] else "枝",
                 "  budget=%s" % row["budget"] if row["budget"] else ""))
    for warning in outcome["warnings"]:
        print("  ⚠ %s" % warning)
    return 0                              # ★ compact 永不以失败退出(§6.2)


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
