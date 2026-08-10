"""brain-mcp · 存储根按用户分家的红绿例(ADR 0091 W1-c)。

## 守什么

`tenancy/home.py` 是"家从 1 个变 N 个"的**唯一**入口。任何存储直读 `HERMES_HOME`
就是绕过它 —— 而绕过的后果**只在 `OC_MULTI_HOME=1` 时显形**:别人都分家了,
这一份还留在公共区,于是**看起来隔离了、实际没有**。

这类漏洞不会有任何报错,也不会在单用户部署上暴露(那时两条路答案相同),
所以只能靠断言钉住:**每一个从家里取路径的存储,换个 principal 就必须换个根。**

实测发现并修掉的两处:`native/memory/memory_tools.py` 与
`domains/record/records_tools.py` —— 它们此前直读 `HERMES_HOME`,
而 `session_tools` / `workitem_store` 早就走 `home_for()` 了。三处不一致,
且不一致的那两处正是**记忆**与**审计回执**,两样都不该串。

## ⚠️ Memory 后来被**刻意**移出这条规则(ADR 0098,2026-08-07)

本测试最初(2026-08-05,W1-c)把 memory 也算在"按用户分家"里。两天后
`21b1e611` 落地中心 Memory 空间:**Memory 按 project 切,不按 user 切**,
`memory_space.root()` 因此不经 `home_for()` —— 三处都写着"这是刻意的,不是漏接"
(`memory_space` 模块 docstring §3 · `root()` docstring · ADR 0098)。

所以下面对 memory 的断言**方向是反的**:守的是"换人**不**换根"。
看到它别顺手"修"回去 —— 那会把中心化拆掉,让同一份记忆按用户裂成 N 份。
真正该守的按用户分家只剩 `records` / `sessions` 两样。
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_TMP = tempfile.mkdtemp(prefix="oc-storescope-")
os.environ["HERMES_HOME"] = _TMP
# 这些 env 一旦有值会盖掉家的解析 —— 必须清掉,否则本测试会假绿。
# ADR 0097 W3 之后 records/sessions 的逃生阀改名(不再是"目录根",是"库文件路径"),
# 两个新旧名字都清,防止任何一个从外部残留进来。
os.environ.pop("OC_MEMORY_ROOT", None)
os.environ.pop("OC_RECORDS_ROOT", None)
os.environ.pop("OC_RECORDS_DB", None)
os.environ.pop("OC_SESSIONS_DB", None)

import memory_tools as MEM  # noqa: E402
import principal_ctx as PC  # noqa: E402
import records_tools as REC  # noqa: E402
import session_tools as SESS  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def roots_as(principal):
    """以某个 principal 的身份解析三种存储根。"""
    tok = PC.set_current(principal)
    try:
        return {"memory": MEM._root(), "records": REC._root(), "sessions": SESS._root()}
    finally:
        PC.reset(tok)


# ── 单家模式(今天的默认):换人不换根,一个字节都不该变 ──────────────────────
os.environ.pop("OC_MULTI_HOME", None)
single_a, single_b = roots_as("carter"), roots_as("tseme")
check("多家模式**关**时:换 principal 不换根(默认行为零变化)",
      single_a == single_b, (single_a, single_b))
check("多家模式关时:根就在基础 home 底下",
      all(p.startswith(os.path.realpath(_TMP)) or p.startswith(_TMP)
          for p in single_a.values()), single_a)

# ── 多家模式:每人一个根,且互不为前缀 ────────────────────────────────────────
os.environ["OC_MULTI_HOME"] = "1"
a, b = roots_as("carter"), roots_as("tseme")

for kind in ("records", "sessions"):
    check(f"★ 多家模式下 **{kind}** 根按用户分开", a[kind] != b[kind], (a[kind], b[kind]))
    check(f"{kind}:两人的根互不包含(不是一个套在另一个里)",
          not a[kind].startswith(b[kind] + os.sep) and not b[kind].startswith(a[kind] + os.sep),
          (a[kind], b[kind]))
    check(f"{kind}:根里带得上用户名(users/<id>)",
          "carter" in a[kind] and "tseme" in b[kind], (a[kind], b[kind]))

# ── Memory 反向守:中心化,**换人不换根**(ADR 0098)────────────────────────────
# 与上面两样方向相反 —— 见模块 docstring 的 ⚠️ 段。这条闸挡的是"有人把 memory
# 接回 home_for(),让一份中心记忆按用户裂成 N 份"。
check("★ 多家模式下 **memory** 仍是中心的:换 principal **不**换根(ADR 0098)",
      a["memory"] == b["memory"], (a["memory"], b["memory"]))
check("memory:根里**不**带用户名(带了就说明它被接回分家了)",
      "carter" not in a["memory"] and "tseme" not in b["memory"], (a["memory"], b["memory"]))
check("memory:多家模式下的根 == 无 principal 时的根(位置是常量)",
      a["memory"] == roots_as(None)["memory"], (a["memory"], roots_as(None)["memory"]))

# ── 无 principal:回落基础家,**不猜一个用户** ────────────────────────────────
none_roots = roots_as(None)
check("★ 多家模式 + 无 principal → 回落基础家,不猜(猜错=把 A 的数据写进 B 的家)",
      all("users" not in os.path.relpath(p, _TMP).split(os.sep)
          for p in none_roots.values()), none_roots)
# ⚠️ 这里必须拿**分家的**存储来问(records),不能拿 memory —— memory 是中心的,
# 它三种情况下本来就同一个根,用它问等于永远假绿。
check("无 principal 的根与任何具体用户的根都不同",
      none_roots["records"] != a["records"] and none_roots["records"] != b["records"],
      (none_roots["records"], a["records"]))

# ── 逃生阀仍然优先(显式 env 覆盖)────────────────────────────────────────────
os.environ["OC_MEMORY_ROOT"] = os.path.join(_TMP, "explicit-memory")
check("显式 OC_MEMORY_ROOT 仍然压过分家(运维逃生阀不被这次改动吃掉)",
      roots_as("carter")["memory"] == os.path.join(_TMP, "explicit-memory"),
      roots_as("carter")["memory"])
os.environ.pop("OC_MEMORY_ROOT", None)

os.environ.pop("OC_MULTI_HOME", None)
shutil.rmtree(_TMP, ignore_errors=True)
print(f"\nstore scope selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
