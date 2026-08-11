#!/usr/bin/env python3
"""**写死层数的 repo 根**闸(2026-08-10)。

    python3 brain-mcp/tests/selftest_repo_root_anchors.py

## 这是一个家族,不是四次巧合

    ① verify_goal_layer 的目录清单        W1 挪目录,清单写死
    ② _TEAM_FILES 指着 ADR 0101 删掉的 capability/
    ③ projects_registry.decl_path()       W1 深了一层,dirname 链没跟着改
    ④ oc_store.default_home()             历史案例；该 fallback 已随 Storage 直切删除

**共性两条,缺一不会出事**:

  · 路径靠**数 `dirname` 的层数**算,而重构会挪目录
  · 算错之后有一层**静默降级**接住(读不到返回 `{}` / 目录不存在就建一个)

第二条是它们能活这么久的原因 —— 没有任何一条闸会红,只是那半功能悄悄不生效。
`declarations()` 的「声明了但本手没物化」那一半自 W1 起从未生效,而
ADR 0069「按需物化」的前提正建立在它上面。

## 这道闸怎么判

**只看 ≥3 层的链。** 两层的合法用途是找兄弟包目录(`domains/store`、`kernel/intent`),
那不是在找根;而这个家族的四例全是三层及以上 ——
「往上走到某个根」本来就不会只走两层。

对每一处这样的写法,**真的把它算一遍**,
断言结果落在 `{repo 根, brain-mcp 根}` 两者之一 —— 一个 repo 内的路径锚点
只可能是这两个之一,算到别处(尤其是 repo 的**父目录**)必是数错了层。

**它不要求你改写法。** 用锚点上溯(`while not isfile(_paths.py)`)当然更好,
但这道闸只问结果对不对 —— 那样它对两种写法都管用。

依赖面:stdlib。
"""
import ast
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRAIN = os.path.join(REPO, "brain-mcp")
OK = []

# 允许算到的根。别的都是数错了层。
ANCHORS = {REPO: "repo 根", BRAIN: "brain-mcp 根"}

# 豁免:算的**不是** repo 锚点的那些。每条要写明它在算什么。
EXEMPT = {
    # (相对路径, 行号) -> 理由
}


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def _chains(path):
    """找出这个文件里所有「≥2 层 dirname 套在一起」的表达式,返回 (行号, 层数, 起点)。"""
    tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
    # ⚠️ 只取**最外层**的链。`ast.walk` 会把嵌套的内层 Call 也访问一遍,
    #    于是一条三层链会被数成「三层 + 内部那条两层」两条 —— 而内层那条
    #    算出来当然是别的目录。第一版就是这么误报了 7 处(闸自己有 bug 比
    #    没有闸更坏,因为它会训练人无视红)。
    nested = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _is_dirname(node.func) and node.args:
            arg = node.args[0]
            if isinstance(arg, ast.Call) and _is_dirname(arg.func):
                nested.add(id(arg))
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _is_dirname(node.func)):
            continue
        if id(node) in nested:
            continue                                   # 它是别人的内层
        depth, inner = 0, node
        while isinstance(inner, ast.Call) and _is_dirname(inner.func):
            depth += 1
            inner = inner.args[0] if inner.args else None
        # **只看 ≥3 层的**。两层的合法用途是找**兄弟包目录**
        # (`workitem_store` 的 `domains/store`、`surface` 的 `kernel/intent`),
        # 那不是在找 repo 根,判据不适用。而这个家族的四例全是 3 层及以上 ——
        # 「往上走到某个根」这件事本来就不会只走两层。
        if depth < 3:
            continue
        # 起点:`abspath(__file__)` 还是一个已经是目录的名字
        from_file = isinstance(inner, ast.Call) and "abspath" in ast.dump(inner)
        out.append((node.lineno, depth, from_file, _name_of(inner)))
    return out


def _is_dirname(func):
    return isinstance(func, ast.Attribute) and func.attr == "dirname"


def _name_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        return ast.dump(node)[:40]
    return "?"


def _resolve(path, depth, from_file, start):
    """把那条链真算一遍。起点是 `_HERE` 这类已 dirname 过的变量时,少扣一层。"""
    base = os.path.dirname(os.path.abspath(path))
    levels = depth - 1 if from_file else depth
    # `_HERE = dirname(abspath(__file__))` 这类:名字本身已经是"本文件所在目录"
    if not from_file and start in ("_HERE", "HERE", "_DIR", "here"):
        levels = depth
    result = base
    for _ in range(levels):
        result = os.path.dirname(result)
    return result


def main():
    print("── 逐处把 dirname 链真的算一遍 ──────────────────────────────")
    checked, bad = 0, []
    for root, dirs, files in os.walk(BRAIN):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "node_modules", ".git")]
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, REPO)
            try:
                chains = _chains(path)
            except SyntaxError:
                continue
            for lineno, depth, from_file, start in chains:
                if (rel, lineno) in EXEMPT:
                    continue
                checked += 1
                got = _resolve(path, depth, from_file, start)
                if got not in ANCHORS:
                    bad.append("%s:%d 算出 %s(dirname×%d,起点 %s)"
                               % (rel, lineno, got.replace(REPO, "<repo>"), depth, start))

    chk("扫到了 dirname 链(闸没空转)", checked >= 8, checked)
    chk("★ 每条 dirname 链都落在 repo 根或 brain-mcp 根 —— "
        "算到别处(尤其是 repo 的**父目录**)必是数错了层", not bad, bad)

    print("\n共 %d 处;repo 根 = %s" % (checked, REPO))
    print("repo root anchors selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
