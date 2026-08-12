"""brain-mcp: red/green tests for the dispatch gate and the lease
mechanism.

Guards "you can never claim someone else's work," plus a real, once-
measured case of duplicate work being done:

  1. two users concurrently dispatching against the same board get a
     result set with zero intersection between them
  2. someone else's card isn't marked leased, it doesn't appear at all
     — neither in awaiting nor in leased
  3. a card whose ownership can't be resolved is dispatched to nobody,
     and the response reports this plainly
  4. two machines under the same user: the second one sees the first's
     card as leased, preserving the original semantics
  5. the same user reconnecting from the same machine no longer sees
     its own card as leased — a documented, previously known limitation
     of the lease mechanism, fixable only once hands gained stable
     identity
  6. an unavailable lease store dispatches nothing at all — the
     deliberately reversed fail-closed direction; never revert this
     back to dispatching everything

"""
import os
import shutil
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_TMP = tempfile.mkdtemp(prefix="oc-dispatch-selftest-")
os.environ["OC_LEASE_DB"] = os.path.join(_TMP, "oc.db")

import work_lease as LEASE  # noqa: E402
import workitem_dispatch as DISPATCH  # noqa: E402

_ok = []
ALPHA = "one-creator/wi_alpha-work"
BETA = "one-creator/wi_beta-work"
NOBODY = "one-creator/wi_nobody-work"


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


# ownership resolution, using a fake store and fake members, never
# touching real data
class FakeStore:
    """Two pieces of work: one belonging to carter, one belonging to tseme.

    A board is the two-segment project/unit form, no longer a bare
    single-segment id — a fixture correction made after a closeout
    review found that an old single-segment fixture shape kept the
    board-matching pattern from ever catching a real visibility
    regression: a single segment never matches a two-segment pattern, so
    a WorkItem's live board would fall entirely into the "project board
    with undeclared members defaults to visible" branch instead.
    """

    def list(self, project_ref=None):
        return {"items": [
            {"id": "wi_alpha", "created_by_ref": "principal://carter",
             "runtime": {"board_ref": "kanban://" + ALPHA}},
            {"id": "wi_beta", "created_by_ref": "principal://tseme",
             "runtime": {"board_ref": "kanban://" + BETA}},
        ], "errors": []}


MEMBERS = {"solo-proj": ["carter"], "shared-proj": ["carter", "tseme"], "empty-proj": []}


def members_of(slug):
    return MEMBERS.get(slug, [])


def resolver():
    return DISPATCH.OwnerResolver(store=FakeStore(), members_of=members_of)


check("活板 → WorkItem 的 owner", resolver().owner_of_board(ALPHA) == "carter")
check("另一件活板 → 另一个 owner", resolver().owner_of_board(BETA) == "tseme")
check("项目板 + 唯一成员 → 归他", resolver().owner_of_board("solo-proj") == "carter")
check("★ 项目板 + 多成员 → **不猜**(判不出比猜错好)",
      resolver().owner_of_board("shared-proj") == "")
check("项目板 + 零成员 → 判不出", resolver().owner_of_board("empty-proj") == "")
check("未知 board → 判不出", resolver().owner_of_board("no-such-board") == "")

# read-side visibility — a different question from owner
#
# owner (exclusive) decides who can edit, cancel, or claim; visibility
# (shareable) decides who can see. So in the assertions below, a shared
# project is visible to both people (explicit sharing), while its own
# owner-of-board resolution still comes back empty (the never-guess-
# with-multiple-members rule above still holds) — the two coexist
# without contradiction
check("① 活板:自己的可见", resolver().visible(ALPHA, "carter") is True)
check("① 活板:**别人的不可见**(硬边界)", resolver().visible(ALPHA, "tseme") is False)
check("① 活板:归属判不出 → 不可见(fail-closed)",
      resolver().visible(NOBODY, "carter") is False)
check("② 项目板 + 声明了 members + 我在里面 → 可见",
      resolver().visible("solo-proj", "carter") is True)
check("② 项目板 + 声明了 members + **我不在里面 → 不可见**",
      resolver().visible("solo-proj", "tseme") is False)
check("② 共享项目:两人都可见(visibility 可共享,与 owner 判不出并行不悖)",
      resolver().visible("shared-proj", "carter") is True
      and resolver().visible("shared-proj", "tseme") is True)
check("★ ② 项目板**未声明 members → 可见**(声明期的不分区;没声明就是没分区,"
      "不是空集。实测今天 5 个声明项目里 0 个写了 members,读成空集会让存量板对所有人消失)",
      resolver().visible("no-such-board", "carter") is True)
check("② 声明了 members 但是空列表 → 视同未分区(与未声明同档)",
      resolver().visible("empty-proj", "tseme") is True)
check("③ **匿名一律不可见**(ADR 0091:认不出身份=匿名,不是创始人)",
      resolver().visible("solo-proj", None) is False
      and resolver().visible("no-such-board", "") is False)
check("③ 匿名对活板同样不可见", resolver().visible(ALPHA, None) is False)
check("空 board 名 → 不可见(不当成通配)", resolver().visible("", "carter") is False)
check("模块级 can_see 与 resolver().visible 同义",
      DISPATCH.can_see(ALPHA, "carter", store=FakeStore(), members_of=members_of) is True
      and DISPATCH.can_see(ALPHA, "tseme", store=FakeStore(), members_of=members_of) is False)

# complexity: the WorkItem store is listed exactly once per call
#
# this isn't performance fastidiousness, it's functional. A board-
# listing view queries ownership once per board; an earlier
# implementation did a full store listing per board queried, and
# measured against 51 real boards, a single call grew to roughly 13
# seconds — past a preflight health check's own 12-second timeout,
# presenting as an unreachable endpoint and skipping every dependent
# e2e scenario wholesale.
#
# only a full e2e run could ever catch this: the fake store above holds
# two records, so listing it 51 times is still millisecond-scale — a
# complexity problem invisible on a small fixture. So rather than timing
# it, which would be flaky, this counts the number of calls made instead
class CountingStore(FakeStore):
    def __init__(self):
        self.calls = 0

    def list(self, project_ref=None):
        self.calls += 1
        return super().list(project_ref)


_cs = CountingStore()
_r = DISPATCH.OwnerResolver(store=_cs, members_of=members_of)
for _b in (ALPHA, BETA, "one-creator/wi_gamma-work",
           "solo-proj", "shared-proj", ALPHA):
    _r.visible(_b, "carter")
check("★ 一次调用里 WorkItem store 只列**一次**(问 6 块板也只列 1 次)",
      _cs.calls == 1, _cs.calls)

_cs2 = CountingStore()
_r2 = DISPATCH.OwnerResolver(store=_cs2, members_of=members_of)
for _b in (ALPHA, BETA, ALPHA):
    _r2.owner_of_board(_b)
check("owner_of_board 走同一份索引,不各列各的", _cs2.calls == 1, _cs2.calls)

# member-list lookups follow the same reasoning: re-scanning the whole
# declaration layer on every project-board query would mean 51 full
# parses across 51 boards
_mcalls = []


def _counting_members(slug):
    _mcalls.append(slug)
    return MEMBERS.get(slug, [])


_r3 = DISPATCH.OwnerResolver(store=FakeStore(), members_of=_counting_members)
for _ in range(5):
    _r3.visible("solo-proj", "carter")
check("同一块项目板的成员名单只查一次(逐次调用内记忆化)", len(_mcalls) == 1, _mcalls)

CARDS = [
    {"id": "t1", "board": ALPHA},      # carter's
    {"id": "t2", "board": BETA},       # tseme's
    {"id": "t3", "board": "solo-proj"},     # carter's, sole member
    {"id": "t4", "board": "shared-proj"},   # unresolvable
]

mine_c, orphan_c = resolver().split(CARDS, "carter")
mine_t, orphan_t = resolver().split(CARDS, "tseme")

check("① carter 只见自己的两张", sorted(c["id"] for c in mine_c) == ["t1", "t3"],
      [c["id"] for c in mine_c])
check("① tseme 只见自己的一张", [c["id"] for c in mine_t] == ["t2"], [c["id"] for c in mine_t])
check("★① 两个用户的派发集合**交集为空**(2026-07-14 那个场景的直接断言)",
      not ({c["id"] for c in mine_c} & {c["id"] for c in mine_t}))
check("② 别人的卡既不在 awaiting 也不在 orphan —— 根本不出现",
      all(c["id"] != "t2" for c in mine_c + orphan_c))
check("③ 判不出归属的卡进 orphan(谁都领不到,但要刺眼)",
      [c["id"] for c in orphan_c] == ["t4"] and [c["id"] for c in orphan_t] == ["t4"])

old_team_tools = sys.modules.get("team_tools")
sys.modules["team_tools"] = types.SimpleNamespace(
    role_hand=lambda role: {"team-consult": "hermes", "dev": "claude-code"}.get(role))
try:
    runner_cards, runner_dropped = DISPATCH.filter_by_executor([
        {"id": "h1", "assignee": "team-consult"},
        {"id": "c1", "assignee": "dev"},
        {"id": "x1", "assignee": ""},
    ], "hermes")
finally:
    if old_team_tools is None:
        sys.modules.pop("team_tools", None)
    else:
        sys.modules["team_tools"] = old_team_tools
check("★ work_next(executor=hermes) 只保留 Hermes 角色,避免 runner 抢 CC/Codex 卡",
      [c["id"] for c in runner_cards] == ["h1"] and runner_dropped == 2,
      (runner_cards, runner_dropped))

# lease: holder semantics
BOARD = ALPHA
mac = {"user": "carter", "hand": "mac"}
win = {"user": "carter", "hand": "win"}
cards = [{"id": "t1"}, {"id": "t2"}]

fresh, leased = LEASE.split_and_acquire(BOARD, cards, holder=mac)
check("④ 第一台机器领到全部", [c["id"] for c in fresh] == ["t1", "t2"] and leased == [])

fresh2, leased2 = LEASE.split_and_acquire(BOARD, cards, holder=win)
check("④ 同一用户的第二台机器看到 leased(避免重复劳动)",
      fresh2 == [] and sorted(c["id"] for c in leased2) == ["t1", "t2"])

fresh3, leased3 = LEASE.split_and_acquire(BOARD, cards, holder=mac)
check("★⑤ 同一台机器重连 → 自己的活**不再显示 leased**(修掉原注释里那条已知缺陷)",
      sorted(c["id"] for c in fresh3) == ["t1", "t2"] and leased3 == [],
      ([c["id"] for c in fresh3], [c["id"] for c in leased3]))

LEASE.release(BOARD, "t1")
fresh4, leased4 = LEASE.split_and_acquire(BOARD, cards, holder=win)
check("终态释放后别的机器领得到那一张",
      [c["id"] for c in fresh4] == ["t1"] and [c["id"] for c in leased4] == ["t2"])

check("holder_key:同人不同机是不同 holder",
      LEASE.holder_key(mac) != LEASE.holder_key(win))
check("holder_key:不同人碰巧同机名也是不同 holder(只用 hand 会判成同一个)",
      LEASE.holder_key({"user": "carter", "hand": "cc-mac"})
      != LEASE.holder_key({"user": "tseme", "hand": "cc-mac"}))
check("holder_key:无身份 → '?'", LEASE.holder_key(None) == "?")

# assertion six: fail-closed, the deliberately reversed direction
# once storage moved to the shared database, the fault-injection point
# changed from a file-lock helper to the lease module's own connection —
# the property guarded is completely unchanged: an unavailable lease
# storage layer must fail closed, never fall back to dispatching
# everything
def _boom(*_a, **_k):
    raise OSError("lease store unavailable")


_saved = LEASE._conn
LEASE._conn = _boom
try:
    fresh5, leased5 = LEASE.split_and_acquire(BOARD, cards, holder=mac)
    check("★⑥ 租约不可用 → **一张都不派**(fail-closed;旧行为是全派,多用户下会派错人)",
          fresh5 == [] and leased5 == [], (fresh5, leased5))
finally:
    LEASE._conn = _saved

check("恢复后照常工作", LEASE.split_and_acquire(BOARD, cards, holder=mac)[0] != [])

# no narrowing when identity is absent — a single-user or local stdio
# path shouldn't be collateral damage
fresh6, leased6 = LEASE.split_and_acquire("other-board", cards, holder=None)
check("无身份仍能领卡(单用户部署不被误伤)", len(fresh6) == 2)

# cross-board dispatch, a non-happy-path addition
#
# this section guards a gap that once failed silently: cards emitted
# upstream carried no board field at all, while ownership resolution
# reads exactly that field — with identity present, every card would be
# judged unowned and dispatched to nobody. The CARDS fixtures above all
# carry a board field, so that gap stayed green the whole time — a
# mismatch between test shape and production shape is exactly how this
# class of bug survives. This assertion pins the real production shape
# directly: a card with no board must be unresolvable, and verified as
# such
no_board = [{"id": "t9"}]
mine9, orphan9 = resolver().split(no_board, "carter")
check("★ 卡不带 board → 判不出归属(所以 awaiting_hand **必须**发 board)",
      mine9 == [] and [c["id"] for c in orphan9] == ["t9"])

# leases span boards: sharded by each card's own board, never stuffed
# into one shared board
multi_cards = [{"id": "m1", "board": "wi_alpha"},
               {"id": "m2", "board": "wi_beta"},
               {"id": "m3", "board": "wi_alpha"}]
fresh7, leased7 = LEASE.split_and_acquire_multi(multi_cards, holder=mac)
check("跨板租约:三张卡分属两块板,首次全部领到",
      [c["id"] for c in fresh7] == ["m1", "m2", "m3"] and leased7 == [],
      [c["id"] for c in fresh7])
fresh8, leased8 = LEASE.split_and_acquire_multi(multi_cards, holder=win)
check("跨板租约:第二台机器在**两块板上**都看到 leased",
      fresh8 == [] and sorted(c["id"] for c in leased8) == ["m1", "m2", "m3"],
      ([c["id"] for c in fresh8], [c["id"] for c in leased8]))
check("跨板租约保持输入顺序(分组只是实现细节)",
      [c["id"] for c in LEASE.split_and_acquire_multi(multi_cards, holder=mac)[0]]
      == ["m1", "m2", "m3"])

# one board's broken lease affects only that board — it used to mean
# the entire call dispatched nothing at all
_saved2 = LEASE.split_and_acquire


def _one_board_boom(board, cards_in, holder=None):
    if board == BETA:
        return [], []                      # simulates this board
        # failing closed
    return _saved2(board, cards_in, holder=holder)


LEASE.split_and_acquire = _one_board_boom
try:
    fresh9, _leased9 = LEASE.split_and_acquire_multi(
        [{"id": "n1", "board": "one-creator/wi_gamma-work"},
         {"id": "n2", "board": BETA}], holder=mac)
    check("★ 一块板坏掉只吞那块板的卡(fail-closed 粒度变细,不再整次归零)",
          [c["id"] for c in fresh9] == ["n1"], [c["id"] for c in fresh9])
finally:
    LEASE.split_and_acquire = _saved2

# board-set resolution: project-scoped, owner-scoped, truncation
# reported explicitly
import workitem_boards as BOARDS  # noqa: E402


class BoardStore:
    def list(self, project_ref=None):
        def wi(wid, proj, owner, status="active", updated="2026-08-01T00:00:00Z"):
            return {"id": wid, "status": status, "updated_at": updated,
                    "project_ref": "project://" + proj,
                    "created_by_ref": "principal://" + owner,
                    "runtime": {"board_ref": "kanban://%s/%s-work" % (proj, wid)}}
        return {"items": [
            wi("wi_a", "one-creator", "carter", updated="2026-08-03T00:00:00Z"),
            wi("wi_b", "one-creator", "carter", updated="2026-08-04T00:00:00Z"),
            wi("wi_c", "one-creator", "tseme"),
            wi("wi_d", "other-proj", "carter"),
            wi("wi_e", "one-creator", "carter", status="canceled"),
        ], "errors": []}


def pick(project, owner, limit=BOARDS.PICKUP_BOARD_LIMIT):
    return BOARDS.pickup_boards(project, owner=owner, store=BoardStore(), limit=limit)


check("★ 只收本人本项目的 active 活板(按 updated_at 新→旧)",
      pick("one-creator", "carter")[0] == ["one-creator/wi_b-work", "one-creator/wi_a-work"],
      pick("one-creator", "carter")[0])
check("终态 WorkItem 的板不扫(canceled 的 wi_e 不在)",
      "wi_e" not in pick("one-creator", "carter")[0])
check("跨项目不混入(other-proj 的 wi_d 不在)",
      "wi_d" not in pick("one-creator", "carter")[0])
check("按项目收窄:换个项目只出那个项目的",
      pick("other-proj", "carter")[0] == ["other-proj/wi_d-work"], pick("other-proj", "carter")[0])
check("换个人只出他自己的", pick("one-creator", "tseme")[0] == ["one-creator/wi_c-work"])
check("★ 无身份不收窄(单用户 / 本地 stdio 不被误伤;归属仍由派发闸兜)",
      pick("one-creator", None)[0] == ["one-creator/wi_b-work", "one-creator/wi_a-work",
                                      "one-creator/wi_c-work"],
      pick("one-creator", None)[0])
_boards, _trunc, _dropped = pick("one-creator", "carter", limit=1)
check("★ 超上限**不静默截断**:留最近更新的 + 明确报 truncated/dropped",
      _boards == ["one-creator/wi_b-work"] and _trunc and _dropped == 1,
      (_boards, _trunc, _dropped))


class DeadStore:
    def list(self, project_ref=None):
        raise OSError("workitem store unavailable")


check("★ WorkItem 读不到 → 回空,不伪造不存在的项目级 Backlog board",
      BOARDS.pickup_boards("one-creator", owner="carter", store=DeadStore())
      == ([], False, 0))


# the dispatch loop's own response-envelope contract
#
# why this deserves its own test: a status display had been reading a
# principal key off the response to show "who am I working for," while
# the dispatch loop never actually returned that key at all — dead code
# on the reading side. A different selftest's own fake dispatch function
# fabricated that field itself, so it stayed green the whole time. Test
# shape diverging from production shape is exactly the same trap this
# file's own cross-board gap fell into.
#
# so this assertion must hit the actual registered tool, never a hand-
# written fake response
import asyncio                                    # noqa: E402
import types                                      # noqa: E402
import typing                                     # noqa: E402

# the work API module imports a framework's Context type at the top
# level, purely for type annotations. This test stays purely offline —
# what gets stubbed out is only "the dependency is missing," never the
# logic under test
if "mcp" not in sys.modules:
    _stub = types.ModuleType("mcp")
    _server = types.ModuleType("mcp.server")
    _fast = types.ModuleType("mcp.server.fastmcp")
    _fast.Context = object
    _fast.FastMCP = object
    _server.fastmcp = _fast
    _stub.server = _server
    sys.modules.update({"mcp": _stub, "mcp.server": _server, "mcp.server.fastmcp": _fast})

# an import chain eagerly loads an external CLI dependency at import
# time. This section only tests the dispatch loop's response-envelope
# shape and monkeypatches every kanban call afterward; on a bare CI
# environment with no vendored dependency, the import itself must be
# stubbed so the test doesn't fail before ever reaching the logic under
# test
if "hermes_cli" not in sys.modules:
    _hc = types.ModuleType("hermes_cli")
    _kdb = types.ModuleType("hermes_cli.kanban_db")
    _kdb.DEFAULT_BOARD = "one-creator"
    _kdb.Path = lambda p: p
    _kdb.get_current_board = lambda *a, **kw: "one-creator"
    _kdb.list_boards = lambda *a, **kw: []
    _hc.kanban_db = _kdb
    sys.modules.update({"hermes_cli": _hc, "hermes_cli.kanban_db": _kdb})
import work_api                                   # noqa: E402


class _FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(fn):
            typing.get_type_hints(fn)
            self.tools[fn.__name__] = fn
            return fn
        return decorate


def _envelope_keys():
    mcp = _FakeMCP()

    async def _io(fn, *a, **kw):
        return fn(*a, **kw)

    work_api.register(mcp, io=_io)
    saved = (work_api.P.resolve, work_api.REACH.gate, work_api.VIEWER.is_anonymous,
             work_api.PC.current_or, work_api._pickup_boards, work_api.K.awaiting_hand_multi,
             work_api.LEASE.split_and_acquire_multi)

    async def _resolve(ctx=None, **kw):
        return {"board": "demo", "via": "explicit"}
    work_api.P.resolve = _resolve
    work_api.REACH.gate = lambda *a, **kw: None
    work_api.VIEWER.is_anonymous = lambda: False
    work_api.PC.current_or = lambda default=None: "carter"
    work_api._pickup_boards = lambda b, v: ([b], False, 0)
    work_api.K.awaiting_hand_multi = lambda boards: {"awaiting": [], "boards": boards}
    work_api.LEASE.split_and_acquire_multi = lambda cards, holder=None, default_board=None: ([], [])
    try:
        return set(asyncio.run(mcp.tools["work_next"](project="demo")))
    finally:
        (work_api.P.resolve, work_api.REACH.gate, work_api.VIEWER.is_anonymous,
         work_api.PC.current_or, work_api._pickup_boards, work_api.K.awaiting_hand_multi,
         work_api.LEASE.split_and_acquire_multi) = saved


_keys = _envelope_keys()
check("★ work_next 恒回 `principal`(oc run status 靠它显示替谁干活;此前是死代码)",
      "principal" in _keys, sorted(_keys))
check("work_next 信封的必有键齐全",
      {"project", "via", "board", "boards", "principal", "count", "awaiting"} <= _keys,
      sorted(_keys))

shutil.rmtree(_TMP, ignore_errors=True)
print(f"\nwork dispatch selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
