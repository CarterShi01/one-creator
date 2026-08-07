"""brain-mcp · **闸的输入完备性**闸(storage-convergence 配套三道闸之一)。

## 它守的那条纪律,此前自己没有闸

`verification-plane.md` §2 写着:

> **触发条件里写的是「会影响我的文件」,不是「属于我的文件」。**

这条纪律**被违反了**,而且是被写着这句话的那个 workflow 违反的:
`semantic-handbook-validate.yml` 的 `paths` 只列了 `brain-mcp/app/semantic/**`
一类"属于我的",而 `inventory.py` 的真正输入 —— `brain-mcp/kernel/boundary/persona.py`、
`team/core/commands/`、`docs/design/*.md` —— 一个都不在里面。

后果:加一个工具、加一个命令、加一篇设计章,**都不触发这个 workflow**,
于是 `inventory.json` 悄悄漂掉。实测 HEAD 上就是漂的(`brain_tools` 磁盘 78 / 实际 87)。

而 workflow 顶部的注释还在讲"闸建了却守不住它要守的东西,而且看上去是绿的" ——
**它防的正是自己**。这说明:**靠注释提醒的纪律会被违反,包括提醒自己的那条。**

## 判据方向

`INPUT_GLOBS ⊆ workflow.paths`,**不是相等** —— paths 可以更宽(多列几条只是多跑几次 CI,
无害),但**不能更窄**(漏一条就是静默失效)。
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

# ── ① 取 inventory 声明的输入 ────────────────────────────────────────────────
# 用文本读而不是 import:`inventory.py` 会 `runpy` 整个 persona、还要 yaml,
# 在裸 host 上未必起得来。**闸本身不该有比被闸更多的依赖。**
inventory_src = open(os.path.join(COMPILER, "inventory.py"), encoding="utf-8").read()
block = re.search(r"INPUT_GLOBS\s*=\s*\((.*?)\n\)", inventory_src, re.S)
check("inventory.py 声明了 INPUT_GLOBS(输入是数据,不是散在代码里)", bool(block))
declared = set(re.findall(r'"([^"]+)"', block.group(1))) if block else set()
check("INPUT_GLOBS 非空", bool(declared), sorted(declared))

# ── ② 取 workflow 的 paths ──────────────────────────────────────────────────
workflow_path = os.path.join(REPO, ".github", "workflows", "semantic-handbook-validate.yml")
workflow_src = open(workflow_path, encoding="utf-8").read()
paths_block = re.search(r"paths:\s*&semantic_paths\n(.*?)\n\s*push:", workflow_src, re.S)
check("workflow 有 paths 锚点", bool(paths_block))
listed = set(re.findall(r'-\s*"([^"]+)"', paths_block.group(1))) if paths_block else set()

# ── ③ ★ 完备性:声明的输入必须被 paths 覆盖 ─────────────────────────────────
missing = sorted(declared - listed)
check("★ inventory 的每个输入都在 workflow 的 paths 里(漏一条 = 静默失效)",
      not missing, missing)

# ── ④ 生成物在不在 paths 里(原注释那条,一并守住)──────────────────────────
check("运输副本也在 paths 里(只改副本这一改法必须触发)",
      any("panel/resources/semantic" in p for p in listed), sorted(listed))

# ── ⑤ 派生物真的 in-sync ────────────────────────────────────────────────────
# ★ 这条是**行为断言**:上面四条只证明"闸的范围对了",不证明"东西没漂"。
#   两者都要 —— 范围对但内容漂,和内容对但范围窄,是两种不同的失败。
import subprocess  # noqa: E402

done = subprocess.run(
    [sys.executable, os.path.join(COMPILER, "inventory.py"), "--check"],
    capture_output=True, text=True, cwd=COMPILER)
check("★ inventory.json 与真实清单 in-sync(派生物不漂)",
      done.returncode == 0 and "DRIFT" not in (done.stdout or ""),
      (done.stdout or done.stderr or "")[-300:])

print(f"\ngate inputs selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
