"""brain-mcp · tenancy/home — 按 principal 解析"这次该读写谁的家"(实施计划 W6)。

## 核心洞察(规格文档 §2)

Hermes 里「切 profile」**就是**「换一个 `HERMES_HOME`」
(`brain-mcp/offline/sourcing/oc-reflux-reflect.py:12` 有实证注释)。
而 profile 物理住在 home 里(`team/core/hands.yaml:55` = `hermes-home/profiles/<role>`)。

所以家是**可嵌套**的,用户轴挂在 profile 的**上一层**,而不是挤进 profile:

    hermes-home/                      ← 单用户时的家(今天)
    hermes-home/users/<user>/         ← 多用户时每人的家(W6)
      profiles/<role>/                ← 角色席位,从共享 roster 物化

切用户与切角色是**同一个 env 机制的两个嵌套层级**,零新抽象。

## 为什么这个模块很薄

我扫过全仓:WorkItem、sessions、cron、kanban.db、memories、records、work-leases、
项目物化 —— **没有一个例外,全都已经从 `HERMES_HOME` 解析**。
所以"给存储加用户维度"在存储层几乎是免费的:家从 1 个变 N 个即可。
这个模块就是那个"变 N 个"的唯一入口。

## 默认关闭

`OC_MULTI_HOME=1` 才启用。不开时 `home_for()` 恒回基础 home = 今天的行为,
一个字节都不变。理由:W0–W5 已经消除了串台(逻辑隔离),W6 是**纵深**;
让它默认开着会在没迁移数据的部署上把所有资源"变没"(它们还在旧路径)。

## ⚠️ 它改的是路径,不是安全边界

物理隔离防的是"另一个进程/另一条路径绕过闸门看到数据"(如直接摸 Hermes WebUI)。
它**不替代** W1–W3 的闸 —— 那些防的是"经由 OC 的 API 看到别人的数据"。两者是纵深。
"""
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

USERS_DIR = "users"
_USER_ID_MATCH = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$").match


def register_user_id_matcher(fn):
    global _USER_ID_MATCH
    _USER_ID_MATCH = fn


def enabled():
    """多家模式开关。**默认关** —— 见模块 docstring。"""
    return os.environ.get("OC_MULTI_HOME") == "1"


def base_home():
    """基础 home(= 今天的 `HERMES_HOME`)。"""
    home = os.environ.get("HERMES_HOME")
    if not home:
        repo = os.path.dirname(os.path.dirname(_HERE))
        home = os.path.join(repo, "hermes-home")
    return os.path.abspath(os.path.expanduser(home))


def home_for(principal=None):
    """这次调用该用哪个家。

    · 多家模式关 → 基础 home(今天的行为,零变化);
    · 多家模式开 + 有 principal → `<base>/users/<principal>`;
    · 多家模式开 + 无 principal → 基础 home(私域本地/未认证路径仍走老位置,
      **不猜一个用户** —— 猜错就是把 A 的数据写进 B 的家)。
    """
    base = base_home()
    if not enabled():
        return base
    who = _USER_ID_MATCH(str(principal or "")) and str(principal)
    if not who:
        return base
    return os.path.join(base, USERS_DIR, who)


def ensure_home(principal):
    """建一个用户家(激活账号时调)。幂等。

    ★ **只建根目录,不预建任何子目录。** 两条理由:

    ① 每个 store 自己会 `os.makedirs(..., exist_ok=True)`,预建是重复劳动;
    ② 预建会**打断迁移**。`migrate_home.py` 用「目标已存在 → 跳过」判重,
       而预建出来的空 `memories/` 恰好命中那一条 —— 结果是**一件都没搬,却报"完成"**。
       2026-08-04 实测到过:`✓ 迁移完成 0 项` 后数据仍在旧路径。
       不报错的静默无操作是最坏的一类失败,所以从根上去掉这个交叉。

    也**不拷任何东西** —— profiles 由 team 的物化管线投影
    (`team/materialize/compile/hermes/gen-profiles.py`),记忆/凭证由用户自己产生。
    在这里拷 = 又一份要维护的物化逻辑,且必然与那条管线漂移。
    """
    if not enabled():
        return base_home()
    path = home_for(principal)
    os.makedirs(path, exist_ok=True)
    return path


def list_homes():
    """现存的用户家(给迁移脚本与运维盘点用)。"""
    root = os.path.join(base_home(), USERS_DIR)
    if not os.path.isdir(root):
        return []
    return sorted(name for name in os.listdir(root)
                  if os.path.isdir(os.path.join(root, name))
                  and _USER_ID_MATCH(name))


def selftest():
    import shutil
    import tempfile
    ok = []

    def chk(desc, cond, got=None):
        ok.append(bool(cond))
        print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))

    tmp = tempfile.mkdtemp(prefix="oc-home-selftest-")
    saved = {k: os.environ.get(k) for k in ("HERMES_HOME", "OC_MULTI_HOME")}
    os.environ["HERMES_HOME"] = tmp
    try:
        os.environ.pop("OC_MULTI_HOME", None)
        chk("★默认关:home_for 恒回基础 home(今天的行为,零变化)",
            home_for("carter") == os.path.abspath(tmp) == home_for(None))

        os.environ["OC_MULTI_HOME"] = "1"
        chk("开启后按用户分家",
            home_for("carter") == os.path.join(os.path.abspath(tmp), "users", "carter"))
        chk("两个用户不同家", home_for("carter") != home_for("tseme"))
        chk("★无 principal 时回基础 home(**不猜**一个用户 —— 猜错就是把 A 的数据写进 B 的家)",
            home_for(None) == os.path.abspath(tmp))
        chk("非法 principal 同样不猜", home_for("../etc") == os.path.abspath(tmp)
            and home_for("Carter") == os.path.abspath(tmp))

        ensure_home("carter")
        chk("ensure_home 建出家的根目录", os.path.isdir(home_for("carter")))
        chk("★ensure_home **不预建**任何子目录 —— 预建会让迁移变成「一件没搬却报完成」",
            os.listdir(home_for("carter")) == [], os.listdir(home_for("carter")))
        chk("ensure_home 幂等", ensure_home("carter") == home_for("carter"))
        chk("list_homes 列出它", list_homes() == ["carter"])

        ensure_home("tseme")
        chk("list_homes 列出两个", list_homes() == ["carter", "tseme"])
        chk("★用户家是 users/ 的子目录,平台表(_platform)不在其中",
            "_platform" not in list_homes())
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nhome selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
