"""brain-mcp · a gate that checks a gate's **input completeness** (one of
three gates supporting storage-convergence).

## The rule this guards, which previously had no gate of its own

`verification-plane.md` §2 states:

> **Trigger conditions should list files that affect this workflow, not
> just files that belong to it.**

That rule **was being violated**, and it was violated by the very
workflow that states it: `semantic-handbook-validate.yml`'s `paths` only
listed `brain-mcp/app/semantic/**` -- the "belongs to me" category --
while `inventory.py`'s real inputs
(`brain-mcp/kernel/boundary/persona.py`, `distribution/entrypoints/specs/`,
`docs/design/*.md`) weren't in there at all.

Consequence: adding a tool, adding a command, or adding a new design
chapter would trigger none of this workflow, so `inventory.json` would
silently drift. Confirmed in practice: at HEAD it was already drifted
(`brain_tools` showed 78 on disk vs. 87 actual).

Meanwhile the comment at the top of that workflow was still describing
how the gate had been built but couldn't guard what it was supposed to
guard, and looked green while doing it -- **it was guarding exactly
itself**. The lesson: **a rule enforced only by a comment gets violated,
including the comment that says so.**

## Direction of the check

`INPUT_GLOBS` must be a **subset** of `workflow.paths`, **not equal to
it** -- `paths` is allowed to be broader (a few extra entries just costs
a few extra CI runs, harmless), but it must **never be narrower**
(missing even one entry means silent failure).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)
preferred = os.path.join(BRAIN, "app", "semantic", "compiler")
COMPILER = preferred if os.path.isfile(os.path.join(preferred, "inventory.py")) else None
if COMPILER is None:
    COMPILER = next((os.path.join(root, "compiler") for root, dirs, _files in os.walk(BRAIN)
                     if os.path.basename(root) == "semantic"
                     and "compiler" in dirs
                     and os.path.isfile(os.path.join(root, "compiler", "inventory.py"))), None)
if COMPILER is None:
    raise FileNotFoundError("brain-mcp/**/semantic/compiler/inventory.py")

# -- 1. read the inputs declared by inventory.py --
# Read as text rather than importing: importing `inventory.py` would
# `runpy` the entire persona module and require yaml, neither of which is
# guaranteed to work on a bare host. **A gate should never have more
# dependencies than the thing it's gating.**
inventory_src = open(os.path.join(COMPILER, "inventory.py"), encoding="utf-8").read()
block = re.search(r"INPUT_GLOBS\s*=\s*\((.*?)\n\)", inventory_src, re.S)
check("inventory.py 声明了 INPUT_GLOBS(输入是数据,不是散在代码里)", bool(block))
declared = set(re.findall(r'"([^"]+)"', block.group(1))) if block else set()
check("INPUT_GLOBS 非空", bool(declared), sorted(declared))

# -- 2. read the workflow's paths --
workflow_path = os.path.join(REPO, ".github", "workflows", "semantic-handbook-validate.yml")
workflow_src = open(workflow_path, encoding="utf-8").read()
paths_block = re.search(r"paths:\s*&semantic_paths\n(.*?)\n\s*push:", workflow_src, re.S)
check("workflow 有 paths 锚点", bool(paths_block))
listed = set(re.findall(r'-\s*"([^"]+)"', paths_block.group(1))) if paths_block else set()

# -- 3. completeness: every declared input must be covered by paths --
missing = sorted(declared - listed)
check("★ inventory 的每个输入都在 workflow 的 paths 里(漏一条 = 静默失效)",
      not missing, missing)

# -- 4. is the generated artifact itself in paths (the thing the original comment was about, guarded here too) --
check("运输副本也在 paths 里(只改副本这一改法必须触发)",
      any("panel/resources/semantic" in p for p in listed), sorted(listed))

# -- 5. the derived artifact is actually in sync --
# This is a **behavioral assertion**: the four checks above only prove
#   "the gate's scope is correct," not "nothing has drifted." Both are
#   needed -- correct scope with drifted content, and correct content
#   with too-narrow scope, are two distinct failure modes.
import subprocess  # noqa: E402

done = subprocess.run(
    [sys.executable, os.path.join(COMPILER, "inventory.py"), "--check"],
    capture_output=True, text=True, cwd=COMPILER)
check("★ inventory.json 与真实清单 in-sync(派生物不漂)",
      done.returncode == 0 and "DRIFT" not in (done.stdout or ""),
      (done.stdout or done.stderr or "")[-300:])

print(f"\ngate inputs selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
