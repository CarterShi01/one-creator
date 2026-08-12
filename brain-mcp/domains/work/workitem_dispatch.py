"""brain-mcp · domains/work/workitem_dispatch — 卡 → owner 的归属解析(实施计划 W3)。

## 这个模块解决什么

`work_next` 要按 owner 派卡,但**Backlog Card 本身没有 owner 字段**。
Card 的执行真相在 Storage `work.unit`，归属来自 principal `work.runtime-db`
中的 WorkItem。所以需要一条从「一张卡」回溯到「谁的活」的链。

## 解析链(逐级回落,每一级都写明理由)

    ① 卡所在的 board → 该 board 是某个 WorkItem 的活板(`wi_*`)
       → 读那件 WorkItem 的 `created_by_ref` → owner            ← 主路径
    ② board 是**项目板**(存量卡 / 不属于任何活的临时卡)
       → 该项目只有一个成员 → 归他                              ← 无歧义时才用
    ③ 都判不出 → **无主**(返回 None)

## 为什么 ③ 是"无主"而不是"归创始人"

派错人**不会报错**,只会安静地让 A 做了 B 的活;而漏派会有人喊。
所以判不出时一张都不派,并让响应里带一条 `unattributed` 提示 —— 让它**刺眼**,
而不是让它悄悄落到某个人头上。

这与 `work_lease` 的 fail-closed 是同一条判据,见那个文件的 §③。

## 缓存

board → owner 的映射在一次 `work_next` 里会被查多次(每张卡一次)。
这里做**逐次调用内**的记忆化,不做跨请求缓存 —— 跨请求缓存要考虑失效,
而归属会变(回填、项目成员变更),陈的归属比慢一点危险得多。
"""
import os
import re
import sys

from ports import PortSet

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402

# 活板的形状:`<project>/wi_<id>-<slug>`(ADR 0087 的一活一板;新后端两段,ADR 0110 §4-3)。
# 单段 slug 只是 Project scope,不是 Card board。
#
# ⚠️ 2026-08-11 订正(ADR 0112 收尾复查发现):这条原来是 `^wi_[a-z0-9]...$`(单段) ——
# 那是 Hermes 板名的形状。新后端的板恒是 `<project>/<unit>` 两段,单段正则**永远不匹配**,
# 于是下面两个函数(`owner_of_board` / `visible`)的 `_WI_BOARD.match(key)` 恒 False,
# WorkItem 执行板会整体落进"项目板"分支,而那条分支对"未声明 members"的默认是**放行**——
# 一活一板本该 fail-closed(判不出归属就不可见),却被静默降级成对任何人可见。
# 这不是本次改动引入的:它是 ADR 0110 阶段 D 翻默认后端时就存在的可见性回归,
# 直到本次收尾复查才被发现。
# fresh cutover 不保留 legacy 混合板；必须同时满足 Project slug 和 WorkItem unit 形状。
_WI_BOARD = re.compile(
    r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?/"
    r"wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*$", re.I)
_PORTS = PortSet(project_members=lambda slug: [])


def register_project_members(fn):
    _PORTS.configure(project_members=fn)


def register_role_hand(fn):
    _PORTS.configure(role_hand=fn)


def _ref_owner(ref):
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


class OwnerResolver:
    """一次 `work_next` 调用内的归属解析器(自带记忆化)。"""

    def __init__(self, store=None, members_of=None):
        self._store = store
        self._members_of_raw = members_of or _project_members
        self._cache = {}
        # 成员名单的**逐次调用内**记忆化。与 `_cache`(board → owner)同一条判据:
        # 一次调用里会被问很多次,而跨请求缓存要考虑失效,陈的归属比慢一点危险得多。
        #
        # ⚠️ 这不是可选优化,是**功能性的**:`_boards_for` 会对每一块板问一次
        #   `visible()`,而项目板那条路每次都要 `projects_registry.declarations()`
        #   (读+解析全部项目声明)。实测 51 块板 → `recall_board{view:"boards"}`
        #   从毫秒级涨到 **~13 秒**,直接超过 preflight 的 12s 探活超时,
        #   表现成"端点不可达"、进而让依赖它的 e2e 场景被整片 skip。
        #   —— 一次全量 e2e 抓到的,单测抓不到(假 members_of 是纯函数,不慢)。
        self._members_cache = {}
        self._owner_index = None

    def _members_of(self, slug):
        key = str(slug or "")
        if key not in self._members_cache:
            self._members_cache[key] = self._members_of_raw(key) or []
        return self._members_cache[key]

    def _workitem_store(self):
        if self._store is None:
            from workitem_store import WorkItemStore
            self._store = WorkItemStore()
        return self._store

    def _board_owner_index(self):
        """`board_ref → owner` 的索引,**一次调用里只列一次 WorkItem**。

        ⚠️ 这里原本是"每问一块板就 `store.list()` 一次全量" —— 单块板时没人看得出来,
        而 `recall_board{view:"boards"}` 要对**每一块板**问一次归属:实测 51 块板
        → 51 次全量列举 → 单次调用 **~13 秒**,直接超过 preflight 的 12s 探活超时,
        表现成"端点不可达",再让依赖它的 e2e 场景被整片 skip。

        **这是一次全量 e2e 才抓得到的回归**:单测里 store 是个返回两条记录的假对象,
        列 51 次也是毫秒级 —— 复杂度问题在小夹具上不显形。
        """
        if self._owner_index is None:
            index = {}
            try:
                listing = self._workitem_store().list()
                for manifest in listing.get("items") or []:
                    ref = str(((manifest.get("runtime") or {}).get("board_ref")) or "")
                    if ref:
                        index[ref] = _ref_owner(manifest.get("created_by_ref"))
            except Exception:  # noqa: BLE001  取不到 = 判不出,不是崩溃
                index = {}
            self._owner_index = index
        return self._owner_index

    def _owner_via_workitem(self, board):
        """活板 → 那件 WorkItem 的 owner。找不到 → ""。"""
        return self._board_owner_index().get("kanban://%s" % board, "")

    def owner_of_board(self, board):
        """board → owner id,判不出返回 `""`。"""
        key = str(board or "")
        if key in self._cache:
            return self._cache[key]

        owner = ""
        if _WI_BOARD.match(key):
            owner = self._owner_via_workitem(key)
        else:
            # ② 项目板:成员唯一时才归他。**两个及以上成员时刻意不猜** ——
            #    猜错的代价是串台,而不猜的代价只是"这张卡没人领,去看一眼"。
            members = self._members_of(key)
            if len(members) == 1:
                owner = members[0]
        self._cache[key] = owner
        return owner

    def visible(self, board, viewer):
        """`viewer` 能不能**看见**这块板上的东西(ADR 0091 的读侧规则)。

        ⚠️ 与 `owner_of_board` 不是同一个问题。0091 §2 把两件事分开:
        **owner(排他)决定谁能改/撤/领;visibility(可共享)决定谁能看。**
        所以读路径用这个,写路径才用 owner。

        三档:

            ① `wi_*` 活板 —— **运行期**资源,一活一板。归属判得出且等于 viewer 才可见;
               判不出 → 不可见(fail-closed,与 work_next 的"无主一张都不派"同向)。
            ② 项目板 —— **声明期**容器。
               · 声明了 `members` → `viewer ∈ members` 才可见(这就是"显式共享的可见性");
               · **没声明 `members` → 可见**。
            ③ 匿名(viewer 为空)→ 一律不可见。

        ### ② 那条"没声明就可见"是**刻意的**,不是漏判

        0091 §2 的原则是「**声明期的不分区**,运行期的归人」——`members` 没写,
        就是这个项目**没有被分区**,不是"分区了但成员是空集"。把未声明读成空集
        会让每一块存量项目板对所有人消失(实测:今天 5 个声明项目里
        **0 个**写了 `members`),那是把一条声明层的留白当成了拒绝。

        想要项目板隔离,就去项目声明里写 `members` —— 一处声明,立刻生效。
        这条"声明即分区"的可逆性,正是它敢默认放行的理由。
        """
        who = str(viewer or "").strip()
        if not who:
            return False
        key = str(board or "")
        if not key:
            return False
        if _WI_BOARD.match(key):
            return self.owner_of_board(key) == who
        members = self._members_of(key) or []
        return (not members) or (who in members)

    def split(self, cards, viewer):
        """cards → (mine, unattributed)。别人的卡**两个列表都不进** —— 不出现即不存在。"""
        mine, orphan = [], []
        for card in cards or []:
            board = (card or {}).get("board") or (card or {}).get("project") or ""
            owner = self.owner_of_board(board) if board else ""
            if not owner:
                orphan.append(card)
            elif owner == viewer:
                mine.append(card)
            # else: 别人的 —— 静默丢弃,不进任何列表
        return mine, orphan


def _project_members(slug):
    """项目声明层的 `members`。声明层读不到 → 空列表(判不出,不猜)。

    ★ 走 `projects_registry.members_of()` 而**不是** `read()`:后者在项目
      "本手未物化"时返回 None,而成员资格是声明层的事实,与物化无关。
      用 read() 会让一台没物化该项目的机器判出"零成员",进而把卡判成无主。
    """
    try:
        return (_PORTS.get("project_members") or (lambda _slug: []))(str(slug or "")) or []
    except Exception:  # noqa: BLE001
        return []


def _role_hand(role):
    role_hand = _PORTS.get("role_hand")
    if role_hand is not None:
        return role_hand(role)
    module = sys.modules.get("team_tools")
    if module is not None and hasattr(module, "role_hand"):
        return module.role_hand(role)
    return None


def resolve(cards, viewer, store=None, members_of=None):
    """便捷入口:一次性建解析器并切分。"""
    return OwnerResolver(store=store, members_of=members_of).split(cards, viewer)


def filter_by_executor(cards, executor):
    """按 assignee 的执行器过滤卡。

    runner 用它避免抢走别的执行底座(CC/Codex/人工)的卡。普通 `/next` 不传 executor,
    保持既有派发行为。
    """
    value = str(executor or "").strip()
    if not value:
        return list(cards or []), 0
    kept = []
    dropped = 0
    for card in cards or []:
        role = str((card or {}).get("assignee") or "").strip()
        if role and _role_hand(role) == value:
            kept.append(card)
        else:
            dropped += 1
    return kept, dropped


def can_see(board, viewer, store=None, members_of=None):
    """便捷入口:`viewer` 能不能看见这块板(读侧,见 `OwnerResolver.visible`)。"""
    return OwnerResolver(store=store, members_of=members_of).visible(board, viewer)
