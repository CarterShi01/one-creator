"""brain-mcp · gate/viewer -- determines **whose data this call is
allowed to see**, a cross-cutting rule.

## Why this gets its own module

Capability and data access are kept separate: capability is granted
uniformly by a single authentication gate, and data is isolated
uniformly by **one** ownership rule. That rule must have exactly one
implementation -- otherwise it's the same failure mode again, "the same
truth copied a second time," except this time a copying mistake means
**cross-user data leakage**.

Every read/write path that touches a runtime resource (WorkItem,
Card/Run, cron, sessions, memory, records, hands) must obtain its
viewer through this module -- **no module is allowed to roll its own
`PC.current_or(...)` call**.

## The rule (three tiers, in priority order)

    1. A per-request principal (`x-oc-principal`, passed through the
       shape gate)                                        -> use it
    2. No per-request identity, and **not on the public surface**
       (local stdio / direct tailnet connection)
       -> the process-level principal (`OC_MCP_PRINCIPAL`) -> use it
    3. No per-request identity, **and on the public surface**
       -> **anonymous -> zero privileges**

### Why tier 2 is allowed to fall back and tier 3 is not

On tier 2's path, the "process-level principal" **is determined by
deployment topology, not by the requester, and cannot be forged** -- it
genuinely is the correct answer (`workitem_api.caller_ref` already made
this exact call; this module just states it explicitly and unifies
it).

Tier 3 cannot fall back because a public-surface requester is
**external**. Falling back to the process-level principal there would
mean treating an anonymous external request as the local deployment's
own identity -- exactly the "default to the founder" pattern the
project explicitly forbids. **An unrecognized identity means
anonymous, never the founder.**

## The concrete incident that led to this module

Before this existed, ownership filtering was uniformly written as `if
viewer: ...` -- and when `viewer` couldn't be resolved, it was `None`,
which meant **the entire filter was skipped and everything was allowed
through**. In other words: a missing identity header meant
fail-**open**. This hole was masked at the time by persona's own
blindness (a hand couldn't see the whole board anyway); **once
persona's restrictions come off, this becomes the primary hole.** This
module reverses that direction: when identity can't be resolved,
runtime resources are uniformly `deny`d, never uniformly allowed.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import principal_ctx as PC  # noqa: E402


class Anonymous(RuntimeError):
    """This call's identity couldn't be resolved, and it came from the public surface. **Never falls back to anyone.**"""


def _process_principal():
    """The process-level principal -- fixed by deployment configuration (`OC_MCP_PRINCIPAL`), and unforgeable by the requester."""
    return PC.normalize(os.environ.get("OC_MCP_PRINCIPAL", "founder"))


def resolve(register_principal=None):
    """Whose data this call should see. **Returns `None` for anonymous**
    (callers must treat that as a reason to deny, never as permission
    to proceed).

    `register_principal` is the process-level identity passed in at
    registration time (the `principal=` parameter on each api module);
    if it isn't passed, this reads the env var itself instead -- the two
    are equivalent, and the parameter only exists so existing call sites
    don't need an extra line changed.
    """
    per_request = PC.current_or(None)
    if per_request:
        return per_request
    if PC.is_public_face():
        # public surface + no identity = anonymous. **Never falls back here.**
        return None
    return PC.normalize(register_principal) or _process_principal()


def is_anonymous(register_principal=None):
    return resolve(register_principal) is None


def deny(tool):
    """The uniform rejection shape returned for anonymous access to a
    runtime resource.

    Shaped to match `persona.denied` (so callers and existing clients
    don't need to distinguish between the two kinds of error), but the
    meaning is entirely different: that one means "your **surface**
    doesn't have this tool," this one means "we couldn't tell **who
    you are**."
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
        # -- green: per-request identity takes priority --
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

        # -- green: local with no identity falls back to process-level --
        chk("② 非公网面 + 无身份 → 进程级", resolve() == "deployowner", resolve())
        chk("② 显式传入的注册期身份也认", resolve("carter") == "carter", resolve("carter"))

        # -- red: public surface with no identity must be anonymous, **must not** fall back --
        ftok = PC.set_public_face(True)
        try:
            chk("③ 公网面 + 无身份 → 匿名(None),不回落进程级", resolve() is None, resolve())
            chk("③ 公网面下即便传了注册期身份也不回落",
                resolve("carter") is None, resolve("carter"))
            chk("③ is_anonymous 与 resolve 一致", is_anonymous() is True)
        finally:
            PC.reset_public_face(ftok)

        # -- red: a malformed shape is always treated as if nothing was given --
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
