"""brain-mcp · 派发闸与租约的红绿例(实施计划 W3)。

守的是**你不能领到别人的活**,以及那条 2026-07-14 Mode B 实测过的重复劳动:

  ① 两个用户并发 work_next 同一 board → **交集为空**
  ② 别人的卡不是标成 leased,是**根本不出现**(不进 awaiting 也不进 leased)
  ③ 判不出归属的卡 → 谁都领不到,且响应里刺眼地说出来
  ④ 同一用户的两台机器 → 第二台看到 leased(原语义保留)
  ⑤ ★ 同一用户**同一台机器**重连 → 自己的卡**不再**显示 leased
     (原 work_lease 注释里那条已知缺陷,W1 给了手稳定身份之后才修得掉)
  ⑥ ★ 租约文件不可用 → **一张都不派**(fail-closed 方向反转,别改回全派)
"""
import os
import shutil
import sys
import tempfile
import types

_REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _REPOSITORY_ROOT)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_TMP = tempfile.mkdtemp(prefix="oc-dispatch-selftest-")
os.environ["OC_LEASE_DB"] = os.path.join(_TMP, "oc.db")

from oc_app.domains.work_execution.infrastructure import lease as LEASE  # noqa: E402
import workitem_dispatch as DISPATCH  # noqa: E402

_ok = []
ALPHA = "one-creator/wi_alpha-work"
BETA = "one-creator/wi_beta-work"
NOBODY = "one-creator/wi_nobody-work"


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


# ── 归属解析(用假的 store / members,不碰真数据)────────────────────────────
class FakeStore:
    """两件活:wi_alpha 归 carter,wi_beta 归 tseme。

    板是 `<project>/<unit>` 两段(ADR 0110 §4-3),不再是裸 `wi_<id>`
    (2026-08-11 订正,ADR 0112 收尾复查发现:旧夹具用的单段形状让
    `_WI_BOARD` 的判据测不出真实的可见性回归 —— 单段永远不匹配两段正则,
    于是 WorkItem 活板会整体落进"项目板未声明 members → 可见"分支)。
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

# ── 读侧可见性(ADR 0091)—— 与 owner 不是同一个问题 ──────────────────────────
#
# 0091 §2:**owner(排他)决定谁能改/撤/领;visibility(可共享)决定谁能看。**
# 所以下面这组断言里,`shared-proj` 对两个人都**可见**(显式共享),
# 但它的 `owner_of_board` 仍然是 ""(上面那条"多成员不猜"照旧成立)——两者并行不悖。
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

# ── ★ 复杂度:一次调用里 WorkItem store 只列一次 ────────────────────────────────
#
# 这条不是性能洁癖,是**功能性的**。`recall_board{view:"boards"}` 会对每一块板问一次
# 归属;原实现每问一块就 `store.list()` 一次全量,实测 51 块板让单次调用涨到 **~13 秒**,
# 直接超过 preflight 的 12s 探活超时 → 表现成"端点不可达" → 依赖它的 e2e 场景被整片 skip。
#
# 它**只有全量 e2e 抓得到**:上面那个 FakeStore 只有两条记录,列 51 次也是毫秒级 ——
# 复杂度问题在小夹具上不显形。所以这里不测耗时(不稳),测**调用次数**。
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

# 成员名单同理:项目板每问一次都重扫声明层的话,51 块板就是 51 次全盘解析。
_mcalls = []


def _counting_members(slug):
    _mcalls.append(slug)
    return MEMBERS.get(slug, [])


_r3 = DISPATCH.OwnerResolver(store=FakeStore(), members_of=_counting_members)
for _ in range(5):
    _r3.visible("solo-proj", "carter")
check("同一块项目板的成员名单只查一次(逐次调用内记忆化)", len(_mcalls) == 1, _mcalls)

CARDS = [
    {"id": "t1", "board": ALPHA},      # carter 的
    {"id": "t2", "board": BETA},       # tseme 的
    {"id": "t3", "board": "solo-proj"},     # carter 的(唯一成员)
    {"id": "t4", "board": "shared-proj"},   # 判不出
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

# ── 租约:holder 语义 ────────────────────────────────────────────────────────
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

# ── ⑥ fail-closed(方向反转的那条)──────────────────────────────────────────
# ADR 0097 W3 后存储换成 oc.db,故障注入点从 `oc_filelock.exclusive` 换成 `LEASE._conn`
# ——被守的性质完全没变:租约存储层不可用时必须 fail-closed,不是"退回全派"。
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

# ── 无身份时不收窄(单用户 / 本地 stdio 路径不该被误伤)────────────────────
fresh6, leased6 = LEASE.split_and_acquire("other-board", cards, holder=None)
check("无身份仍能领卡(单用户部署不被误伤)", len(fresh6) == 2)

# ══ 跨板领卡(非顺利路径 W0)══════════════════════════════════════════════════
#
# ★ 这一段守的是一个**曾经静默失败**的洞:`awaiting_hand` 发的卡里**没有 board**,
#   而 `OwnerResolver.split()` 读的正是 `card["board"]` → 有身份时每张卡都判成无主、
#   谁都领不到。上面 CARDS 那组用例喂的是**带 board 的假卡**,所以它一直是绿的 ——
#   测试形状与生产形状不一致,是这类 bug 能活下来的原因。
#   下面这条直接钉住**生产形状**:没有 board 的卡必须判不出归属。
no_board = [{"id": "t9"}]
mine9, orphan9 = resolver().split(no_board, "carter")
check("★ 卡不带 board → 判不出归属(所以 awaiting_hand **必须**发 board)",
      mine9 == [] and [c["id"] for c in orphan9] == ["t9"])

# 租约跨板:按卡自己的 board 分片,不是全塞进一块板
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

# 一块板的租约坏掉,**只影响那块板** —— 此前是整次调用一张都不派
_saved2 = LEASE.split_and_acquire


def _one_board_boom(board, cards_in, holder=None):
    if board == BETA:
        return [], []                      # 模拟该板 fail-closed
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

# ── 板集合解析:项目收窄 · owner 收窄 · 截断不静默 ────────────────────────────
import workitem_boards as BOARDS  # noqa: E402
import runner_policy as RUNNER_POLICY  # noqa: E402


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


# ── 无人值守 Runner 的服务端 policy gate ───────────────────────────────────
class AutomationStore:
    def list(self, project_ref=None):
        def wi(wid, autonomy, status="active", allowed=None):
            return {"id": wid, "status": status, "autonomy": autonomy,
                    "runtime": {"board_ref": "kanban://one-creator/%s-work" % wid},
                    "execution_policy": {"allowed_hand_refs": allowed or []}}
        return {"items": [
            wi("wi_auto", "mode-a"),
            wi("wi_human", "mode-b"),
            wi("wi_unset", None),
            wi("wi_closed", "mode-a", status="done"),
            wi("wi_pinned", "mode-a", allowed=["hand://cc-core"]),
        ]}


_automation_cards = [
    {"id": "a", "board": "one-creator/wi_auto-work"},
    {"id": "b", "board": "one-creator/wi_human-work"},
    {"id": "u", "board": "one-creator/wi_unset-work"},
    {"id": "c", "board": "one-creator/wi_closed-work"},
    {"id": "p", "board": "one-creator/wi_pinned-work"},
    {"id": "x", "board": "one-creator/wi_unknown-work"},
]
_eligible, _policy_stats = RUNNER_POLICY.filter_automated(
    _automation_cards, hand_ref="hand://other", store=AutomationStore())
check("★ automated 只放 active + mode-a,mode-b/未标注/未知板都不放",
      [c["id"] for c in _eligible] == ["a"], (_eligible, _policy_stats))
check("★ Brain 给每张自动 Card 附上规范化 tool_policy",
      _eligible[0]["tool_policy"]["version"] == 1
      and _eligible[0]["tool_policy"]["filesystem"] == "read-only",
      _eligible[0])
check("★ execution_policy.allowed_hand_refs 是硬闸",
      _policy_stats["hand_not_allowed"] == 1, _policy_stats)
_eligible2, _ = RUNNER_POLICY.filter_automated(
    _automation_cards, hand_ref="hand://cc-core", store=AutomationStore())
check("允许的 hand_ref 可以消费绑定的 mode-a WorkItem",
      [c["id"] for c in _eligible2] == ["a", "p"], _eligible2)
_eligible3, _stats3 = RUNNER_POLICY.filter_automated(
    _automation_cards, store=DeadStore())
check("★ policy authority 不可读 → automated 一张都不派(fail-closed)",
      _eligible3 == [] and _stats3["policy_unavailable"], (_eligible3, _stats3))


# ── work_next 的**信封**契约(2026-08-06)────────────────────────────────────────
#
# 为什么值得一条:`oc run` 的 status 一直在读 `resp["principal"]` 来显示"我在替谁干活",
# 而 `work_next` **从来没返回过这个键** —— 那段是死代码;而 `selftest_runner` 的假
# `work_next` 自己造了这个字段,所以一直绿。**测试形状 ≠ 生产形状**,与
# `selftest_work_dispatch` 自己那次「每张卡都判无主却全绿」是同一个坑。
#
# 所以这条断言必须打**真正注册出来的那个工具**,不是打一个手写的假响应。
import asyncio                                    # noqa: E402
import types                                      # noqa: E402
import typing                                     # noqa: E402

# `work_api` 顶层 import fastmcp 的 Context(只做类型注解)。本测试保持**纯离线**,
# 打桩掉的是"缺依赖"这一件事,不是被测逻辑。
if "mcp" not in sys.modules:
    _stub = types.ModuleType("mcp")
    _server = types.ModuleType("mcp.server")
    _fast = types.ModuleType("mcp.server.fastmcp")
    _fast.Context = object
    _fast.FastMCP = object
    _server.fastmcp = _fast
    _stub.server = _server
    sys.modules.update({"mcp": _stub, "mcp.server": _server, "mcp.server.fastmcp": _fast})

# `work_api -> kanban_tools` 在 import 期会经 hermes_native eager 加载 hermes_cli。
# 本段只测 work_next 信封形状,随后会 monkeypatch 所有 kanban 调用;裸 CI 上没有 vendor
# 时应打桩 import 依赖,不能让测试在到达被测逻辑前失败。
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
import pull_next                                  # noqa: E402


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
             work_api.VIEWER.resolve, work_api._pickup_boards, work_api.K.awaiting_hand_multi,
             work_api.LEASE.split_and_acquire_multi)

    async def _resolve(ctx=None, **kw):
        return {"board": "demo", "via": "explicit"}
    work_api.P.resolve = _resolve
    work_api.REACH.gate = lambda *a, **kw: None
    work_api.VIEWER.is_anonymous = lambda: False
    work_api.VIEWER.resolve = lambda: "carter"
    work_api._pickup_boards = lambda b, v: ([b], False, 0)
    work_api.K.awaiting_hand_multi = lambda boards: {"awaiting": [], "boards": boards}
    work_api.LEASE.split_and_acquire_multi = lambda cards, holder=None, default_board=None: ([], [])
    try:
        return set(asyncio.run(mcp.tools["work_next"](project="demo")))
    finally:
        (work_api.P.resolve, work_api.REACH.gate, work_api.VIEWER.is_anonymous,
         work_api.VIEWER.resolve, work_api._pickup_boards, work_api.K.awaiting_hand_multi,
         work_api.LEASE.split_and_acquire_multi) = saved


_keys = _envelope_keys()
check("★ work_next 恒回 `principal`(oc run status 靠它显示替谁干活;此前是死代码)",
      "principal" in _keys, sorted(_keys))
check("work_next 信封的必有键齐全",
      {"project", "via", "board", "boards", "principal", "count", "awaiting"} <= _keys,
      sorted(_keys))


async def _capacity_before_lease():
    """Prove limit is applied to candidates, not to already-acquired leases."""
    leased_inputs = []
    leased_holders = []
    pickup_scopes = []

    class Scope:
        @staticmethod
        async def resolve(ctx, project=None, board=None):
            return {"board": board or project, "via": "test"}

    class Reach:
        gate = staticmethod(lambda *a, **kw: None)

    class Viewer:
        is_anonymous = staticmethod(lambda: False)
        resolve = staticmethod(lambda: "carter")

    class Kanban:
        awaiting_hand_multi = staticmethod(lambda boards: {
            "awaiting": [{"id": str(i), "board": "demo/wi_auto-work"} for i in range(3)],
            "boards": boards,
        })

    class Dispatch:
        resolve = staticmethod(lambda cards, viewer: (cards, []))
        filter_by_executor = staticmethod(lambda cards, executor: (cards, 0))

    class Policy:
        filter_automated = staticmethod(lambda cards, hand_ref=None: (cards, {}))

    class Routing:
        filter_by_placement = staticmethod(lambda cards, **kwargs: (cards, {}))

    class Lease:
        TTL = 2700

        @staticmethod
        def split_and_acquire_multi(cards, holder=None, default_board=None):
            leased_inputs.extend(cards)
            leased_holders.append(holder)
            return cards, []

    class Boards:
        PICKUP_BOARD_LIMIT = 50
        board_projects = staticmethod(lambda: {"demo/wi_auto-work": "demo"})

    async def aio(fn, *a, **kw):
        return fn(*a, **kw)

    def pickup(scope, _viewer):
        pickup_scopes.append(scope)
        return (["demo/wi_auto-work", "demo/wi_other-work"], False, 0)

    out = await pull_next.run(
        aio, pickup, project="demo", board="demo/wi_auto-work",
        automated=True, runner_id="runner-a", limit=1,
        K_mod=Kanban, P_mod=Scope, REACH_mod=Reach,
        VIEWER_mod=Viewer, LEASE_mod=Lease, BOARDS_mod=Boards,
        DISPATCH_mod=Dispatch, POLICY_mod=Policy, ROUTING_mod=Routing)
    return out, leased_inputs, leased_holders, pickup_scopes


_limited, _lease_candidates, _lease_holders, _pickup_scopes = asyncio.run(
    _capacity_before_lease())
check("★ claim limit 在租约前生效(容量 1 就只占 1 张,不偷占其余卡)",
      _limited["count"] == 1 and len(_lease_candidates) == 1,
      (_limited, _lease_candidates))
check("★ automated 租约 holder 精确到 principal/runner_id(多机不被当成同一只手)",
      _lease_holders == [{"user": "carter", "hand": "runner-a"}], _lease_holders)
check("★ exact board 先按 Project 做 owner 过滤，再收窄为指定板",
      _pickup_scopes == ["demo"] and _limited["boards"] == ["demo/wi_auto-work"],
      (_pickup_scopes, _limited["boards"]))


async def _missing_runner_id_denied():
    class Scope:
        @staticmethod
        async def resolve(ctx, project=None, board=None):
            return {"board": "demo", "via": "test"}

    class Reach:
        gate = staticmethod(lambda *a, **kw: None)

    class Viewer:
        is_anonymous = staticmethod(lambda: False)
        resolve = staticmethod(lambda: "carter")

    async def aio(fn, *a, **kw):
        return fn(*a, **kw)

    return await pull_next.run(
        aio, lambda *_a: (_ for _ in ()).throw(AssertionError("must fail before scan")),
        project="demo", automated=True, P_mod=Scope, REACH_mod=Reach, VIEWER_mod=Viewer)


_missing_runner = asyncio.run(_missing_runner_id_denied())
check("automated 不带 runner_id 在扫板/领租约前 fail-closed",
      _missing_runner.get("error") == "runner-id-required", _missing_runner)

shutil.rmtree(_TMP, ignore_errors=True)
print(f"\nwork dispatch selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
