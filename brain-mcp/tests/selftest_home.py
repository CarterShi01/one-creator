"""brain-mcp · 多家解析的红绿例(实施计划 W6)。

守两件事:
  ① 多家模式**默认关**,关着时行为与改造前逐字节相同(不迁数据的部署不能被误伤);
  ② store 的根**跟着 principal 走**(sessions / workitem 两处是代表,其余随 HERMES_HOME)。
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import home as HOME  # noqa: E402
import principal_ctx as PC  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


check("home 模块自检全绿", HOME.selftest())

_TMP = tempfile.mkdtemp(prefix="oc-home-store-selftest-")
_saved = {k: os.environ.get(k) for k in ("HERMES_HOME", "OC_MULTI_HOME",
                                         "OC_SESSIONS_DB", "OC_WORKITEM_ROOT")}
os.environ["HERMES_HOME"] = _TMP
os.environ.pop("OC_SESSIONS_DB", None)   # ADR 0097 W3:sessions 的逃生阀改名(见下方 override 段)
os.environ.pop("OC_WORKITEM_ROOT", None)

try:
    import session_tools  # noqa: E402
    import workitem_store  # noqa: E402

    # ── ① 默认关:与改造前一致 ────────────────────────────────────────────
    os.environ.pop("OC_MULTI_HOME", None)
    base_sessions = session_tools._root()
    base_workitems = workitem_store.default_root()
    check("① 默认关:会话根在基础 home 下",
          os.path.abspath(base_sessions).startswith(os.path.abspath(_TMP))
          and "users" not in os.path.relpath(base_sessions, _TMP).split(os.sep))
    check("① 默认关:WorkItem 根在基础 home 下",
          "users" not in os.path.relpath(base_workitems, _TMP).split(os.sep))

    token = PC.set_current("carter")
    try:
        check("★① 默认关时**带着身份也不分家**(不迁数据的部署零变化)",
              session_tools._root() == base_sessions
              and workitem_store.default_root() == base_workitems)
    finally:
        PC.reset(token)

    # ── ② 开启后跟着 principal 走 ────────────────────────────────────────
    os.environ["OC_MULTI_HOME"] = "1"
    token = PC.set_current("carter")
    try:
        carter_sessions = session_tools._root()
        carter_workitems = workitem_store.default_root()
        check("② 开启后会话根落进用户家",
              os.path.join("users", "carter") in carter_sessions, carter_sessions)
        check("② 开启后 WorkItem 根落进用户家",
              os.path.join("users", "carter") in carter_workitems, carter_workitems)
    finally:
        PC.reset(token)

    token = PC.set_current("tseme")
    try:
        check("★② 两个用户的根**不同**(物理隔离)",
              session_tools._root() != carter_sessions
              and workitem_store.default_root() != carter_workitems)
    finally:
        PC.reset(token)

    check("② 无身份时回基础 home(私域本地路径不被误伤)",
          session_tools._root() == base_sessions)

    # ── 显式 override 仍最高优先(测试/部署逃生阀)────────────────────────
    # ADR 0097 W3:sessions 换存储后逃生阀改名 `OC_SESSIONS_DB`(钉的是库文件而不是
    # 目录 —— sessions 不再有专属子目录,见 session_tools._root() 的 docstring)。
    os.environ["OC_SESSIONS_DB"] = os.path.join(_TMP, "explicit")
    token = PC.set_current("carter")
    try:
        check("显式 OC_SESSIONS_DB 覆盖一切(逃生阀保留)",
              session_tools._root() == os.path.abspath(os.path.join(_TMP, "explicit")))
    finally:
        PC.reset(token)
        os.environ.pop("OC_SESSIONS_DB", None)

finally:
    for key, value in _saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nhome store selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
