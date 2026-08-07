"""brain-mcp · gate/principal_ctx — 逐请求的调用者身份(实施计划 W1 的地基)。

## 为什么是 contextvars,不是环境变量

仓里已经有两处"临时把 `HERMES_HOME` 换掉再换回来"的写法
(`usecases/appliers.py` 的 `_with_temp_home`、`declare_api.py` 的同款)。
那两处是**单线程脚本路径**,换 env 没问题。

**搬进请求路径就是并发串号**:`os.environ` 是进程全局的,两个请求交错时
A 的 principal 会被 B 覆盖,而且不报错 —— 只是安静地把 A 的数据发给 B。
这是本轮最可能出的隐蔽 bug,故这里从一开始就用 `contextvars`。

`contextvars` 能穿过 `server.py` 的 `_io`(= `asyncio.to_thread`):
CPython 的 `to_thread` 内部做 `contextvars.copy_context()` 再在工作线程里 run。
**这条有 `selftest_principal_ctx.py` 的并发例钉着,不靠"我记得是这样"。**

## 能力面 vs 数据面(实施计划 §1)

本模块只服务**数据面**(这次调用该读写谁的东西)。
**能力面**(注册哪些工具)仍由 `gate/surface.py` 按进程级 `(principal, role)` 决定,
一行不改 —— 那条路依赖 FastMCP 多挂载,上游还没有。

## fail-closed

`current()` 在没有身份时**抛**,不回落到 owner。
"认不出你是谁就当创始人"在多用户下是灾难;要显式兜底的调用方用 `current_or()`。
"""
import contextvars
import re

# 与 `tenancy/users_store.USER_ID` 同一形状。此处**再写一遍而不是 import**:
# 本模块要能被最底层的门 import,不该反向依赖 tenancy 层(那会造成 import 环)。
# 两处漂移由 `selftest_principal_ctx.py` 的一致性断言守着。
PRINCIPAL_ID = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")

_CURRENT = contextvars.ContextVar("oc_principal", default=None)


class PrincipalMissing(RuntimeError):
    """这次调用没有可解析的身份。**不静默当 owner。**"""


def normalize(value):
    """把外来输入(HTTP 头 / 登录表单)收成合法 principal id,不合法一律 None。

    fail-closed 的形状闸:头是外部可控输入,松一格就是一个冒充面。

    ## `strip().lower()` 是**刻意的折叠**,不是宽容

    `Carter` / `CARTER` / `carter\\n` 全部折成 `carter`。三条理由:

    1. **id 在创建期已被限死小写**(`users_store.USER_ID`),所以 `Carter` 这个
       principal **不可能真实存在** —— 折叠不会让任何人多拿到一个身份,
       它只是把"同一个人的另一种写法"收敛掉。
    2. **正好防住大小写不敏感文件系统的撞名**。W6 之后 id 就是目录名,
       Windows/macOS 上 `Carter/` 与 `carter/` 是同一个目录;如果这里放行大写,
       两个"不同"的 principal 会写进同一个家 —— 那才是真正的串台。
       折叠让这种情况在**进门时**就不存在。
    3. 登录框里人会打大写。

    换句话说:折叠收窄了身份空间(多对一),没有放宽它。真正非法的形状
    (点、下划线、数字开头、超长、空)照旧一律 None。
    """
    text = str(value or "").strip().lower()
    return text if PRINCIPAL_ID.match(text) else None


def set_current(value):
    """设当前身份,返回 token(调用方**必须**在 finally 里 `reset(token)`)。"""
    return _CURRENT.set(normalize(value))


def reset(token):
    try:
        _CURRENT.reset(token)
    except (ValueError, RuntimeError):
        # 跨 context reset 会抛;吞掉 —— 请求收尾阶段不该因为这个 500。
        pass


def current():
    value = _CURRENT.get()
    if value is None:
        raise PrincipalMissing("这次调用没有可解析的 principal;拒绝按默认身份继续")
    return value


def current_or(default=None):
    """显式兜底版。**只给真的允许匿名的路径用**(如私域本地 stdio 调用)。"""
    return _CURRENT.get() or default


def has_current():
    return _CURRENT.get() is not None


# ── 这次请求从**哪道门**进来(ADR 0091)────────────────────────────────────────
#
# 身份只回答"你是谁";还要知道"你从哪进来",因为**无身份**在两道门下的正解相反:
#   · 本地 stdio / tailnet 直连,无身份 → 进程级 principal 是正确答案(部署决定,伪造不了);
#   · 公网面,无身份                    → **匿名,零权**(回落=兜底成 founder=灾难)。
# 判据落在 `gate/viewer.py`,这里只负责把这一位事实带进请求上下文。
#
# 与 principal 同一个中间件设置(`kernel/boundary/audit.py`),同一条 finally 复位 —— 不新开机制。
_PUBLIC_FACE = contextvars.ContextVar("oc_public_face", default=False)


def set_public_face(value):
    """标记本次请求来自公网面,返回 token(调用方**必须**在 finally 里复位)。"""
    return _PUBLIC_FACE.set(bool(value))


def reset_public_face(token):
    try:
        _PUBLIC_FACE.reset(token)
    except (ValueError, RuntimeError):
        pass


def is_public_face():
    return bool(_PUBLIC_FACE.get())
