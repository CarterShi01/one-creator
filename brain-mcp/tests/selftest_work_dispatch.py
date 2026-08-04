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

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_TMP = tempfile.mkdtemp(prefix="oc-dispatch-selftest-")
os.environ["HERMES_HOME"] = _TMP

import work_lease as LEASE  # noqa: E402
import workitem_dispatch as DISPATCH  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


# ── 归属解析(用假的 store / members,不碰真数据)────────────────────────────
class FakeStore:
    """两件活:wi_alpha 归 carter,wi_beta 归 tseme。"""

    def list(self, project_ref=None):
        return {"items": [
            {"id": "wi_alpha", "created_by_ref": "principal://carter",
             "runtime": {"board_ref": "kanban://wi_alpha"}},
            {"id": "wi_beta", "created_by_ref": "principal://tseme",
             "runtime": {"board_ref": "kanban://wi_beta"}},
        ], "errors": []}


MEMBERS = {"solo-proj": ["carter"], "shared-proj": ["carter", "tseme"], "empty-proj": []}


def members_of(slug):
    return MEMBERS.get(slug, [])


def resolver():
    return DISPATCH.OwnerResolver(store=FakeStore(), members_of=members_of)


check("活板 → WorkItem 的 owner", resolver().owner_of_board("wi_alpha") == "carter")
check("另一件活板 → 另一个 owner", resolver().owner_of_board("wi_beta") == "tseme")
check("项目板 + 唯一成员 → 归他", resolver().owner_of_board("solo-proj") == "carter")
check("★ 项目板 + 多成员 → **不猜**(判不出比猜错好)",
      resolver().owner_of_board("shared-proj") == "")
check("项目板 + 零成员 → 判不出", resolver().owner_of_board("empty-proj") == "")
check("未知 board → 判不出", resolver().owner_of_board("no-such-board") == "")

CARDS = [
    {"id": "t1", "board": "wi_alpha"},      # carter 的
    {"id": "t2", "board": "wi_beta"},       # tseme 的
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

# ── 租约:holder 语义 ────────────────────────────────────────────────────────
BOARD = "wi_alpha"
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
class Boom:
    def __enter__(self):
        raise OSError("lease store unavailable")

    def __exit__(self, *a):
        return False


_saved = LEASE.oc_filelock.exclusive
LEASE.oc_filelock.exclusive = lambda *a, **k: Boom()
try:
    fresh5, leased5 = LEASE.split_and_acquire(BOARD, cards, holder=mac)
    check("★⑥ 租约不可用 → **一张都不派**(fail-closed;旧行为是全派,多用户下会派错人)",
          fresh5 == [] and leased5 == [], (fresh5, leased5))
finally:
    LEASE.oc_filelock.exclusive = _saved

check("恢复后照常工作", LEASE.split_and_acquire(BOARD, cards, holder=mac)[0] != [])

# ── 无身份时不收窄(单用户 / 本地 stdio 路径不该被误伤)────────────────────
fresh6, leased6 = LEASE.split_and_acquire("other-board", cards, holder=None)
check("无身份仍能领卡(单用户部署不被误伤)", len(fresh6) == 2)

shutil.rmtree(_TMP, ignore_errors=True)
print(f"\nwork dispatch selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
