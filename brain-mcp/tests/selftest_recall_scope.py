"""brain-mcp · pass/fail cases for ownership filtering on the recall read side.

Guards two things:

  1. **The board list is filtered by visibility** -- `wi_*` work boards by ownership,
     project boards by "no partitioning while still in declaration"; `current` has to be
     filtered the same way -- pointing at a board you can't see would itself reveal that
     it exists.
  2. **"Can't see it" and "doesn't exist" get the same answer** -- being able to tell
     "there's no such board" apart from "it exists but you're not shown it" is itself an
     information leak (the same discipline as `workitem_api`'s workitem-not-found rule).

## Why `mcp` gets stubbed out

`recall_api` has `from mcp.server.fastmcp import Context` at the top, and `mcp` may not
be installed on either the dev machine or CI (that's exactly why `selftest_layering`
skips this file's run profile). A minimal fake package is dropped in here purely to let
the import succeed -- neither function under test touches it at all. Without the stub,
this assertion could only run inside a container, and a test that can only run somewhere
else is effectively a test that never runs.
"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

# -- minimal fake mcp package (purely to get past the import) ------------------
if "mcp" not in sys.modules:
    _mcp = types.ModuleType("mcp")
    _server = types.ModuleType("mcp.server")
    _fast = types.ModuleType("mcp.server.fastmcp")
    _fast.Context = object
    _server.fastmcp = _fast
    _mcp.server = _server
    sys.modules.update({"mcp": _mcp, "mcp.server": _server, "mcp.server.fastmcp": _fast})

# (Historical note: `kanban_tools` used to call `hermes_native.kb()` at import time.
#  It has since become a pure facade over Backlog + `oc.db` and no longer touches
#  hermes_cli -- this stub is now redundant but harmless.)
# `hermes_cli` is only available inside the container.
# (Only `hermes_native` anywhere in OC knows about the Hermes package, so stubbing
#  it in this one place is enough.)
# Same as above: neither function under test touches it.
if "hermes_cli" not in sys.modules:
    _hc = types.ModuleType("hermes_cli")
    _kdb = types.ModuleType("hermes_cli.kanban_db")
    _kdb.list_boards = lambda *a, **kw: []
    _kdb.get_current_board = lambda *a, **kw: None
    _hc.kanban_db = _kdb
    sys.modules.update({"hermes_cli": _hc, "hermes_cli.kanban_db": _kdb})

import recall_api as R  # noqa: E402
import workitem_dispatch as DISPATCH  # noqa: E402

_ok = []
ALPHA = "one-creator/wi_alpha-work"
BETA = "one-creator/wi_beta-work"


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


# -- fixtures: two work items each owned by a different person, plus three kinds of project board --
class FakeStore:
    # A board is the two-segment `<project>/<unit>`, no longer the bare `wi_<id>`
    # (corrected after a follow-up review found that the old fixture's single-segment
    # shape kept `workitem_dispatch._WI_BOARD`'s check from ever catching a real
    # visibility regression).
    def list(self, project_ref=None):
        return {"items": [
            {"id": "wi_alpha", "created_by_ref": "principal://carter",
             "runtime": {"board_ref": "kanban://" + ALPHA}},
            {"id": "wi_beta", "created_by_ref": "principal://tseme",
             "runtime": {"board_ref": "kanban://" + BETA}},
        ], "errors": []}


MEMBERS = {"solo-proj": ["carter"], "shared-proj": ["carter", "tseme"]}
BOARDS = {
    "current": BETA,
    "boards": [
        {"slug": ALPHA, "current": False},     # carter's work item
        {"slug": BETA, "current": True},       # tseme's work item
        {"slug": "solo-proj", "current": False},    # only carter is declared
        {"slug": "shared-proj", "current": False},  # shared by both
        {"slug": "open-proj", "current": False},    # no members declared
    ],
}

_real_boards = R.K.boards
_real_resolver = DISPATCH.OwnerResolver


def _fake_resolver(*a, **kw):
    return _real_resolver(store=FakeStore(), members_of=lambda s: MEMBERS.get(s, []))


R.K.boards = lambda: dict(BOARDS)
DISPATCH.OwnerResolver = _fake_resolver
try:
    carter = R._boards_for("carter")
    tseme = R._boards_for("tseme")
    nobody = R._boards_for(None)

    def slugs(out):
        return sorted(b["slug"] for b in out.get("boards") or [])

    check("① carter 看到:自己的活板 + 自己在册的项目 + 未分区项目",
          slugs(carter) == [ALPHA, "open-proj", "shared-proj", "solo-proj"], slugs(carter))
    check("① tseme **看不到** carter 的活板", ALPHA not in slugs(tseme), slugs(tseme))
    check("① tseme **看不到** 只声明了 carter 的 solo-proj",
          "solo-proj" not in slugs(tseme), slugs(tseme))
    check("① 共享项目两人都看得到",
          "shared-proj" in slugs(carter) and "shared-proj" in slugs(tseme))
    check("★ ① 未声明 members 的项目板对两人都可见(声明期的不分区)",
          "open-proj" in slugs(carter) and "open-proj" in slugs(tseme))
    check("★ ① `current` 指向看不见的板时被抹掉(否则等于告诉你它存在)",
          carter.get("current") is None, carter.get("current"))
    check("① `current` 指向看得见的板时保留",
          tseme.get("current") == BETA, tseme.get("current"))
    check("★ ① 匿名一板不见(不是回落成全量)",
          slugs(nobody) == [] and nobody.get("current") is None, nobody)
finally:
    R.K.boards = _real_boards
    DISPATCH.OwnerResolver = _real_resolver

# -- 2. "can't see it" and "doesn't exist" get the same answer -----------------
miss = R._not_visible(ALPHA)
check("② 拒绝形状是 board-not-found(与「不存在」同一个 error code)",
      miss.get("error") == "board-not-found", miss)
check("★ ② 回答里不含任何「它存在但不给你」的线索",
      not any(k in str(miss).lower() for k in ("denied", "forbidden", "owner", "permission")), miss)

# -- 3. the work_* gate on direct by-card lookup --------------------------------
#
# `work_context` / `work_signal` / `work_alive` / `work_report` all do a **direct lookup
# by task_id**, bypassing the whole-board view -- so persona-based blindness never
# covered them at all: knowing a card's number was enough to read someone else's card
# body or send a signal to their card. This is a pre-existing hole independent of
# persona, and `scope_visible` is the gate that closes it.
import asyncio  # noqa: E402

import principal_ctx as PC  # noqa: E402
import wiring as WIRING  # noqa: E402
import work_api as W  # noqa: E402

WIRING.wire()


async def _io(fn, *a, **kw):
    return fn(*a, **kw)


def _scope(board, principal=None, public=False):
    """Run scope_visible once and return (sc, err). Passes project straight through as board, bypassing roots detection."""
    async def go():
        return await W.scope_visible(_io, None, board, board, "work_context")

    ptok = PC.set_current(principal)
    ftok = PC.set_public_face(public)
    try:
        return asyncio.run(go())
    finally:
        PC.reset_public_face(ftok)
        PC.reset(ptok)


_real_P_resolve = W.P.resolve


async def _fake_resolve(ctx, project=None, board=None):
    return {"board": project or board or "", "via": "test"}


W.P.resolve = _fake_resolve
W.DISPATCH.OwnerResolver = _fake_resolver
try:
    sc, err = _scope(ALPHA, principal="carter")
    check("③ 自己的活板:放行", err is None and sc and sc["board"] == ALPHA, (sc, err))

    sc, err = _scope(ALPHA, principal="tseme")
    check("★ ③ **别人的活板:知道卡号也进不去**(这条是 W1-b 的全部意义)",
          sc is None and (err or {}).get("error") == "board-not-found", (sc, err))

    sc, err = _scope("open-proj", principal="tseme")
    check("③ 未声明 members 的项目板:放行(不误伤存量单用户流程)",
          err is None and sc is not None, (sc, err))

    sc, err = _scope("solo-proj", principal="tseme")
    check("③ 只声明了别人的项目板:拒", (err or {}).get("error") == "board-not-found", (sc, err))

    sc, err = _scope(ALPHA, principal=None, public=True)
    check("★ ③ **公网面 + 无凭据 = 匿名 → 拒**,且拒的形状是 anonymous 不是 not-found",
          (err or {}).get("error") == "anonymous", (sc, err))

    sc, err = _scope(ALPHA, principal=None, public=False)
    check("③ 本地/tailnet 无头 → 回落进程级身份,不当匿名(单用户部署不被误伤)",
          err is None or (err or {}).get("error") != "anonymous", (sc, err))
finally:
    W.P.resolve = _real_P_resolve
    W.DISPATCH.OwnerResolver = _real_resolver

print(f"\nrecall scope selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
