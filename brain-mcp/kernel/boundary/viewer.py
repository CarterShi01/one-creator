"""brain-mcp · gate/viewer — **这次调用该看谁的数据**(ADR 0091 的那条横切规则)。

## 为什么要单独一个模块

ADR 0091 把「能力」与「数据」分开:能力由一道认证门统一放行(persona 双面退役),
数据由**一条**归属规则统一隔离。那条规则必须只有一处实现 —— 否则就又是
「同一份真相被抄第二遍」,而这一次抄错的代价是**串台**。

所有碰运行期资源(WorkItem · Card/Run · cron · 会话 · 记忆 · 记录 · 手)的读写路径,
一律经本模块拿 viewer,**不许各自 `PC.current_or(...)` 现搓一份**。

## 规则(三档,顺序即优先级)

    ① 逐请求 principal(`x-oc-principal`,经形状闸)     → 用它
    ② 无逐请求身份、且**不是公网面**(本地 stdio / tailnet 直连)
       → 进程级 principal(`OC_MCP_PRINCIPAL`)          → 用它
    ③ 无逐请求身份、**且是公网面**                      → **匿名 → 零权**

### 为什么 ② 可以回落而 ③ 不行

② 那条路上「进程级 principal」**由部署拓扑决定,不由请求方指定,伪造不了** ——
它就是正确答案(`workitem_api.caller_ref` 早就是这个判断,这里只是把它讲清楚并统一)。

③ 不行是因为公网面的请求方是**外部**的。回落到进程级 = 把一个匿名外部请求
当成本机部署身份,那正是 `CLAUDE.md` 明令禁止的「兜底成 founder」。
**认不出身份 = 匿名,不是创始人。**

## ⚠️ 这个模块存在的直接原因(2026-08-05 实测)

改造前,归属过滤的写法一律是 `if viewer: ...` —— 而 `viewer` 取不到时是 `None`,
于是 **过滤被整段跳过,放行全部**。也就是说:缺身份头 = fail-**open**。
今天这个洞被 persona 的失明挡着(手看不到整板);**persona 一拆,它就是主洞**。
所以本模块把方向掰回来:取不到身份时,运行期资源一律 `deny`,不是一律 `allow`。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import principal_ctx as PC  # noqa: E402


class Anonymous(RuntimeError):
    """这次调用认不出身份,且来自公网面。**不回落到任何人。**"""


def _process_principal():
    """进程级 principal —— 由部署写死(`OC_MCP_PRINCIPAL`),请求方伪造不了。"""
    return PC.normalize(os.environ.get("OC_MCP_PRINCIPAL", "founder"))


def resolve(register_principal=None):
    """本次调用该看谁的数据。**匿名返回 `None`**(调用方必须据此拒绝,不是放行)。

    `register_principal` 是注册期传进来的进程级身份(各 api 模块的 `principal=` 参数);
    不传就自己读 env,两者等价 —— 留这个参数只是为了让既有调用点少改一行。
    """
    per_request = PC.current_or(None)
    if per_request:
        return per_request
    if PC.is_public_face():
        # 公网面 + 无身份 = 匿名。**这里绝不回落。**
        return None
    return PC.normalize(register_principal) or _process_principal()


def is_anonymous(register_principal=None):
    return resolve(register_principal) is None


def deny(tool):
    """匿名访问运行期资源时的统一拒绝形状。

    与 `persona.denied` 的形状对齐(调用方与既有客户端不用分辨两种错误),
    但语义完全不同:那是「你这个**面**没有这个工具」,这是「你**是谁**认不出来」。
    """
    return {
        "error": "anonymous",
        "tool": tool,
        "reason": "认不出调用者身份,运行期资源一律不给(ADR 0091:认不出身份=匿名,不是创始人)。",
        "hint": "经公网面调用时请带有效凭据;本地/tailnet 调用请设 OC_MCP_PRINCIPAL。",
    }


def selftest():
    ok = []

    def chk(desc, cond, got=None):
        print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
        ok.append(bool(cond))

    saved_env = os.environ.get("OC_MCP_PRINCIPAL")
    os.environ["OC_MCP_PRINCIPAL"] = "deployowner"
    try:
        # ── 绿:逐请求身份优先 ────────────────────────────────────────────────
        tok = PC.set_current("alice")
        try:
            chk("① 逐请求 principal 优先于进程级", resolve() == "alice", resolve())
            ftok = PC.set_public_face(True)
            try:
                chk("① 公网面下逐请求身份照样生效", resolve() == "alice", resolve())
            finally:
                PC.reset_public_face(ftok)
        finally:
            PC.reset(tok)

        # ── 绿:本地无身份回落进程级 ──────────────────────────────────────────
        chk("② 非公网面 + 无身份 → 进程级", resolve() == "deployowner", resolve())
        chk("② 显式传入的注册期身份也认", resolve("carter") == "carter", resolve("carter"))

        # ── 红:公网面无身份必须匿名,**不得**回落 ─────────────────────────────
        ftok = PC.set_public_face(True)
        try:
            chk("③ 公网面 + 无身份 → 匿名(None),不回落进程级", resolve() is None, resolve())
            chk("③ 公网面下即便传了注册期身份也不回落",
                resolve("carter") is None, resolve("carter"))
            chk("③ is_anonymous 与 resolve 一致", is_anonymous() is True)
        finally:
            PC.reset_public_face(ftok)

        # ── 红:非法形状一律当没给 ────────────────────────────────────────────
        tok = PC.set_current("Not A Valid Id!!")
        try:
            chk("非法 principal 形状 → 落回 ②,不当成一个新身份",
                resolve() == "deployowner", resolve())
        finally:
            PC.reset(tok)

        chk("deny() 形状含 error/tool/reason",
            set(deny("recall_board")) >= {"error", "tool", "reason"})
    finally:
        if saved_env is None:
            os.environ.pop("OC_MCP_PRINCIPAL", None)
        else:
            os.environ["OC_MCP_PRINCIPAL"] = saved_env

    print(("\n== selftest_viewer PASS ==" if all(ok) else "\n== selftest_viewer FAIL =="))
    return 0 if all(ok) else 1


if __name__ == "__main__":
    raise SystemExit(selftest())
