#!/usr/bin/env python3
"""The newcomer spot check — an aid, deliberately not a gate.

A design chapter is a truth source only if someone outside the system can check
it. Every other gate here is structural: it can tell that a chapter has anchors,
sits in a branch and avoids narrating history, and say nothing about whether the
prose actually explains anything. This one asks the target receiver.

Each branch's canon chapter declares five `acceptance_questions`. The check feeds
a zero-context model the design README plus that one branch — nothing else, no
repo, no other branch — and asks it to answer all five. An unanswerable question
usually means the branch is missing something a newcomer needs; the model is the
instrument, not the judge of style.

This is **not** a gate and must not be wired as one. A model answering questions
is judged subjectively and is not reproducible run to run, so a red here is a
prompt to go look, never a verdict that blocks a merge. What CI does enforce is
the structural half: that every branch has a canon chapter carrying exactly five
questions, so the check stays runnable by hand.

The runner is pluggable and skips (exit 0) when unconfigured.

Usage:
  check_newcomer_acceptance.py [DESIGN_DIR] [--branch <dir>] [--print]

  --print   assemble and print the prompts, run nothing. Always available, and
            enough to run the check by hand against any assistant.

Configure the runner with OC_ACCEPTANCE_CMD: a shell command receiving the
prompt on stdin and printing the answer on stdout. For example
  OC_ACCEPTANCE_CMD='claude -p'
"""
import glob
import os
import re
import subprocess
import sys

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML(pip install pyyaml)")

FM_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
VERDICT_RE = re.compile(r"^\s*(\d)\s*[.:、]\s*(答得出|答不出)", re.M)

PROMPT = """你从未见过这个系统，也没有它的代码。下面是它的设计文档中的两部分：一页总览地图，
和其中一根枝干的全部章节。**只根据这些内容回答**，不要猜测、不要用任何外部知识。

逐条回答下面 5 个问题。每条先给判定，再给答案或说明缺什么：

{questions}

输出格式（严格照此，每行一条）：
1. 答得出 / 答不出 —— <答案，或者说明文档里缺了什么才答不出>
...

=== 总览地图 ===
{readme}

=== 枝干：{branch} ===
{body}
"""


def _fm(path):
    m = FM_RE.match(open(path, encoding="utf-8").read())
    if not m:
        return {}
    try:
        return yaml.safe_load(m.group(1)) or {}
    except Exception:
        return {}


def _branches(design_dir):
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "..", "design-branches.yaml"),
                 os.path.join(design_dir, "..", "..", "project", "documents", "design-branches.yaml")):
        if os.path.isfile(cand):
            return yaml.safe_load(open(cand, encoding="utf-8"))["branches"]
    sys.exit("ERROR: 找不到 design-branches.yaml")


def build(design_dir, branch):
    """Assemble one branch's prompt: the map, the whole branch, its five questions."""
    bdir = os.path.join(design_dir, branch["dir"])
    chapters = sorted(glob.glob(os.path.join(bdir, "*.md")))
    if not chapters:
        return None
    canon = next((p for p in chapters if _fm(p).get("canon") == branch["id"]), None)
    if not canon:
        return None
    questions = _fm(canon).get("acceptance_questions") or []
    if len(questions) != 5:
        return None
    body = "\n\n".join(open(p, encoding="utf-8").read() for p in chapters)
    readme = open(os.path.join(design_dir, "README.md"), encoding="utf-8").read()
    return questions, PROMPT.format(
        questions="\n".join(f"{i}. {q}" for i, q in enumerate(questions, 1)),
        readme=readme, branch=branch["dir"], body=body)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    design_dir = args[0] if args else "docs/design"
    only = None
    if "--branch" in sys.argv:
        only = sys.argv[sys.argv.index("--branch") + 1]

    runner = os.environ.get("OC_ACCEPTANCE_CMD")
    failures = []
    for br in _branches(design_dir):
        if only and br["dir"] != only:
            continue
        built = build(design_dir, br)
        if built is None:
            failures.append(f"{br['dir']}: 缺 canon 篇或 acceptance_questions 不是 5 条")
            continue
        questions, prompt = built
        if "--print" in flags:
            print(f"\n{'=' * 70}\n{br['dir']}\n{'=' * 70}\n{prompt}")
            continue
        if not runner:
            print(f"· {br['dir']}: 跳过(未配置 OC_ACCEPTANCE_CMD)")
            continue
        out = subprocess.run(runner, shell=True, input=prompt, capture_output=True,
                             text=True).stdout
        verdicts = dict((int(i), v) for i, v in VERDICT_RE.findall(out))
        unanswered = [questions[i - 1] for i in range(1, 6)
                      if verdicts.get(i) != "答得出"]
        if unanswered:
            failures.append(f"{br['dir']}: {len(unanswered)}/5 答不出 —— "
                            + " · ".join(unanswered))
        else:
            print(f"✓ {br['dir']}: 5/5")

    if "--print" in flags:
        return 0
    if failures:
        print("\n· 新人抽查发现缺口(供人判断,不阻塞合并):")
        for f in failures:
            print(f"  - {f}")
        print("\n答不出多半是这一枝缺了外人需要的东西 —— 去看一眼再补进对应章节,别改问题。"
              "判分主观、不可复现,故不返回失败。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
