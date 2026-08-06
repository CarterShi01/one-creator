"""brain-mcp · 存储根按用户分家的红绿例(ADR 0091 W1-c)。

## 守什么

`tenancy/home.py` 是"家从 1 个变 N 个"的**唯一**入口。任何存储直读 `HERMES_HOME`
就是绕过它 —— 而绕过的后果**只在 `OC_MULTI_HOME=1` 时显形**:别人都分家了,
这一份还留在公共区,于是**看起来隔离了、实际没有**。

这类漏洞不会有任何报错,也不会在单用户部署上暴露(那时两条路答案相同),
所以只能靠断言钉住:**每一个从家里取路径的存储,换个 principal 就必须换个根。**

实测发现并修掉的两处:`native/memory/memory_tools.py` 与
`native/records/records_tools.py` —— 它们此前直读 `HERMES_HOME`,
而 `session_tools` / `workitem_store` 早就走 `home_for()` 了。三处不一致,
且不一致的那两处正是**记忆**与**审计回执**,两样都不该串。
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

for kind in ("memory", "records", "sessions"):
    check(f"★ 多家模式下 **{kind}** 根按用户分开", a[kind] != b[kind], (a[kind], b[kind]))
    check(f"{kind}:两人的根互不包含(不是一个套在另一个里)",
          not a[kind].startswith(b[kind] + os.sep) and not b[kind].startswith(a[kind] + os.sep),
          (a[kind], b[kind]))
    check(f"{kind}:根里带得上用户名(users/<id>)",
          "carter" in a[kind] and "tseme" in b[kind], (a[kind], b[kind]))

# ── 无 principal:回落基础家,**不猜一个用户** ────────────────────────────────
none_roots = roots_as(None)
check("★ 多家模式 + 无 principal → 回落基础家,不猜(猜错=把 A 的数据写进 B 的家)",
      all("users" not in os.path.relpath(p, _TMP).split(os.sep)
          for p in none_roots.values()), none_roots)
check("无 principal 的根与任何具体用户的根都不同",
      none_roots["memory"] != a["memory"] and none_roots["memory"] != b["memory"],
      (none_roots["memory"], a["memory"]))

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
