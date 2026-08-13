"""brain-mcp - red/green cases for per-request identity (implementation
plan W1).

**This is the single most important test in the entire user-dimension
surface.** It doesn't just check "the function runs" -- it guards
against the specific failure mode of silently sending A's data to B
without raising any error:

  1. Concurrency doesn't cross wires -- 100 concurrent requests each
     read back their own principal
  2. Survives `asyncio.to_thread` -- server.py's `_io` shoves blocking
     calls into a worker thread, and if identity got lost crossing that
     boundary, **every disk write would execute under the wrong
     identity**
  3. Fail-closed -- `current()` raises when there's no identity, rather
     than silently defaulting to owner
  4. Shape gate -- forged headers (uppercase / dots / overlong / empty)
     are all treated as anonymous
  5. Middleware resets in `finally` -- an upstream exception still can't
     leak identity into whatever runs next
  6. Stays shape-compatible with `users_store.USER_ID` (the two regexes
     must never drift apart)
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import principal_ctx as PC  # noqa: E402
import users_store as U  # noqa: E402
import audit as AUDIT  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


# -- 4. shape gate --------------------------------------------------------
#
# A genuinely illegal shape -> anonymous. Note that `.`/`_`/starting with
# a digit are all covered here -- the first two are directory-name traps.
for bad in ["a.b", "1abc", "a", "x" * 33, "", None, "with_underscore",
            "carter; drop", "../etc", "  ", "-lead", "trail-", "a..b", "car/ter"]:
    check(f"形状闸拒绝 {bad!r} → 匿名", PC.normalize(bad) is None)
check("形状闸接受 carter", PC.normalize("carter") == "carter")
check("形状闸接受 li-hua", PC.normalize("li-hua") == "li-hua")

# The case-folding is **deliberate** (see the principal_ctx.normalize
# docstring): ids are constrained to lowercase at creation time, so
# `Carter` can never be a real identity; folding collapses "another
# spelling of the same person" together, and it also guards against
# `Carter/` and `carter/` landing in the same home directory on a
# case-insensitive filesystem.
for variant in ["Carter", "CARTER", "carter\n", "  carter  ", "CaRtEr"]:
    check(f"折叠 {variant!r} → carter(收窄身份空间,不是放宽)",
          PC.normalize(variant) == "carter", PC.normalize(variant))
check("折叠是幂等的", PC.normalize(PC.normalize("CARTER")) == "carter")

# -- 6. the two regexes must never drift apart --------------------------------
check("⑥ principal_ctx 与 users_store 的 id 形状一致",
      PC.PRINCIPAL_ID.pattern == U.USER_ID.pattern,
      (PC.PRINCIPAL_ID.pattern, U.USER_ID.pattern))

# ── ③ fail-closed ───────────────────────────────────────────────────────────
check("③ 无身份时 has_current() 为假", not PC.has_current())
try:
    PC.current()
    raised = False
except PC.PrincipalMissing:
    raised = True
check("③ 无身份时 current() 抛,不静默当 owner", raised)
check("③ current_or 显式兜底可用", PC.current_or("fallback") == "fallback")

token = PC.set_current("carter")
check("设身份后可读回", PC.current() == "carter")
PC.reset(token)
check("reset 后回到无身份", not PC.has_current())

token = PC.set_current("not.valid")
check("真正非法的值被设成匿名(不是原样存下)", not PC.has_current())
PC.reset(token)

token = PC.set_current("Carter")
check("折叠后的值以规范形存下(carter,不是 Carter)", PC.current() == "carter")
PC.reset(token)


# -- 1. concurrency doesn't cross wires (the heart of this file) --------------
async def _one(name, results):
    tok = PC.set_current(name)
    try:
        # Force a yield to create interleaving -- without it, a single task would run start-to-finish and the cross-wiring bug would never be exercised
        await asyncio.sleep(0)
        first = PC.current()
        await asyncio.sleep(0)
        # 2. crossing to_thread: this is exactly how server.py's _io runs blocking calls
        in_thread = await asyncio.to_thread(PC.current)
        await asyncio.sleep(0)
        last = PC.current()
        results.append((name, first, in_thread, last))
    finally:
        PC.reset(tok)


async def _race():
    results = []
    names = [f"user-{i:03d}" for i in range(100)]
    await asyncio.gather(*[_one(n, results) for n in names])
    return results


race = asyncio.run(_race())
check("① 100 并发全部返回", len(race) == 100, len(race))
bad_first = [r for r in race if r[1] != r[0]]
bad_thread = [r for r in race if r[2] != r[0]]
bad_last = [r for r in race if r[3] != r[0]]
check("① 并发中每个 task 读到的都是**自己的** principal(让出前后一致)",
      not bad_first and not bad_last, (bad_first[:2], bad_last[:2]))
check("② principal 穿得过 asyncio.to_thread(= server.py 的 _io)",
      not bad_thread, bad_thread[:2])
check("① 并发结束后主上下文仍是无身份", not PC.has_current())


# -- 5. middleware: set + reset in finally --------------------------------
def _scope(principal=None, path="/mcp"):
    headers = [(b"content-type", b"application/json")]
    if principal is not None:
        headers.append((b"X-OC-Principal", principal.encode("utf-8")))
    headers.append((b"x-oc-face", b"public"))
    return {"type": "http", "path": path, "method": "POST",
            "headers": headers, "client": ("100.64.0.9", 1234)}


os.environ["OC_AUDIT_LOG"] = os.path.join(
    os.environ.get("TEMP", "/tmp"), "oc-principal-ctx-selftest.jsonl")

seen = {}


async def _app_ok(scope, receive, send):
    seen["inside"] = PC.current_or("(none)")


async def _app_boom(scope, receive, send):
    seen["inside"] = PC.current_or("(none)")
    raise RuntimeError("上游炸了")


mw_ok = AUDIT.middleware(_app_ok)
asyncio.run(mw_ok(_scope("carter"), None, None))
check("⑤ 中间件把头里的 principal 放进了 contextvar", seen["inside"] == "carter", seen)
check("⑤ 请求结束后身份已 reset(不泄给后续)", not PC.has_current())

asyncio.run(mw_ok(_scope("Carter"), None, None))
check("⑤ 大写头折成规范小写(不会写出第二个家)", seen["inside"] == "carter", seen)

asyncio.run(mw_ok(_scope("../../etc/passwd"), None, None))
check("⑤ 路径穿越形状的 principal → 匿名(它最终会被拿去解析目录名)",
      seen["inside"] == "(none)", seen)

asyncio.run(mw_ok(_scope(None), None, None))
check("⑤ 无 principal 头 → 匿名", seen["inside"] == "(none)", seen)

asyncio.run(mw_ok(_scope("a" * 200), None, None))
check("⑤ 超长 principal → 匿名", seen["inside"] == "(none)", seen)

mw_boom = AUDIT.middleware(_app_boom)
try:
    asyncio.run(mw_boom(_scope("tseme"), None, None))
except RuntimeError:
    pass
check("⑤ 上游抛异常时身份仍被 reset(finally 生效)", not PC.has_current())

# -- the audit line records the post-gate value --------------------------------
row = AUDIT.record("/mcp", "POST",
                   headers={"X-OC-Face": "public", "X-OC-Principal": "carter"},
                   client="100.64.0.9")
check("审计行记下 principal", row and row["principal"] == "carter", row)
row2 = AUDIT.record("/mcp", "POST",
                    headers={"X-OC-Face": "public", "X-OC-Principal": "../etc/passwd"},
                    client="100.64.0.9")
check("审计行对非法 principal 记 (unclaimed) 而非原样(否则像是被接受了)",
      row2 and row2["principal"] == "(unclaimed)", row2)

try:
    os.unlink(os.environ["OC_AUDIT_LOG"])
except OSError:
    pass

print(f"\nprincipal_ctx selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
