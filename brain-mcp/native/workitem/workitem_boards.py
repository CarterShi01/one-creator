"""活板集合 —— 「哪些 Hermes 看板还值得被扫」的唯一真相(ADR 0087 修订)。

## 为什么需要它

改成**一个 WorkItem 一块板**之后,板数不再等于项目数,而是等于「历史上创建过的活数」。
而 Hermes **没有任何删除或归档看板的原语**(全仓零命中):`accept()` / `cancel()` 只归档
卡,板目录留着,`kb.list_boards()` 会**永远**把它列出来。

在此之前,四条投影扇出 + 一个 5 分钟的 housekeeping cron 都是直接吃 `known_boards()` 的。
不改的话,每次快照构建、每 5 分钟一次的 sweep,都会去遍历所有**已经结束的**活的板 ——
成本随历史线性增长,且永不回落。

所以本模块给出的是「**活**板」:status 仍为 `active` 的 WorkItem 的板,并上项目板
(存量 WorkItem 的卡在那里,不属于任何活的临时卡也在那里)。终态 WorkItem 的板
**不进这个集合** —— 这是在没有回收原语的前提下,唯一诚实的补偿:
**板删不掉,但没有任何东西再去枚举它。**

## 边界(别误用)

- 这**不是**「存在哪些板」。要那个仍然用 `kanban_tools.known_boards()`。
- 它是「该被扫的板」。两者在改板粒度之后**不再等价**,混用就是把成本重新加回来。
"""

import _repo


def _open_store():
    _repo.ensure_brain_mcp()
    from workitem_store import WorkItemStore
    return WorkItemStore()


def _board_slug(manifest):
    """`kanban://<slug>` → `<slug>`;形状不对就丢掉(投影层不猜)。"""
    ref = str((manifest.get("runtime") or {}).get("board_ref") or "")
    if not ref.startswith("kanban://"):
        return None
    slug = ref[len("kanban://"):]
    return slug or None


def live_boards(store=None, project_boards=(), limit=2000):
    """活板 slug 的有序集合。

    `project_boards` 由调用方给(项目注册表里的 `board ?? slug`)—— 本模块不反向依赖
    project registry,保持可离线测试。

    失败时**返回 None,不返回空集**:空集会让调用方把「查不到」当成「一块板都没有」,
    从而静默地什么都不扫。None = 不知道 → 调用方自己决定要不要退回 `known_boards()`。
    """
    boards = set()
    for value in project_boards or ():
        text = str(value or "").strip()
        if text:
            boards.add(text)
    try:
        source = store or _open_store()
        # ★ ADR 0097:`status="active"` 下推到索引(`ix_wi_status`)。
        #   改造前这里是"列全量再在 Python 里过滤" —— 成本跟**历史总量**走而不是跟活的数量走,
        #   而本函数存在的全部理由就是"让死板退出热路径"。取数还是全量的话,
        #   省掉的只是后面扫板的钱,取数这一笔照付。
        #   实测 106 件:全量列 1309 ms;而 104 件 active 里真正要的只是 board_ref。
        listing = source.list(status="active", limit=max(1, int(limit)))
    except TypeError:
        # 老实现(或注入的假 store)不认新参数 → 退回全量再过滤,行为不变。
        listing = (store or _open_store()).list()
    except Exception:  # noqa: BLE001 -- 上游不可达时交出"不知道",由调用方兜底
        return None
    for manifest in list(listing.get("items") or [])[:max(1, int(limit))]:
        # 只收 active。accepted / canceled 的板从此不再被任何扫描碰到 ——
        # 板还在磁盘上,但它退出了所有热路径。
        if manifest.get("status") != "active":
            continue
        slug = _board_slug(manifest)
        if slug:
            boards.add(slug)
    return sorted(boards)


def board_projects(store=None, limit=2000):
    """`{board_slug: project_slug}` —— **板属于哪个项目**。

    ## 为什么需要它

    `work_next` 回的卡此前只带 `board`,而 ADR 0087 之后 board 长成
    `wi_47ea0c61…` 这种不透明的 id —— **人和执行体都看不出这张卡属于哪个项目**。
    于是 runner 只能从"自己配置里的项目"反推(`card.get("project") or cfg[projects][0]`),
    那是**从执行体那边编的**,不是从卡那边来的:板与项目一旦对不上就静默错标,
    而错标的后果是**在错的项目目录里改代码**。

    项目是**卡的属性**(卡 → board → WorkItem → `project_ref`),链条一直是完整的,
    只是没人用它。这个函数把它接上。

    读不到就返回 `{}` —— 调用方据此**不填 project 字段**(而不是填一个猜的)。
    """
    try:
        source = store or _open_store()
        listing = source.list()
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for manifest in list(listing.get("items") or [])[:max(1, int(limit))]:
        slug = _board_slug(manifest)
        ref = str(manifest.get("project_ref") or "")
        if slug and ref.startswith("project://"):
            out[slug] = ref[len("project://"):]
    return out


def _ref_owner(ref):
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


# 一次领卡最多扫几块板。50 是**成本闸**不是正确性闸:每块板一次 `connect + list_tasks`,
# 活跃项目同时开着 50 件活已经极不寻常。超出时按 `updated_at` 取最近的,并**明说截断了** ——
# 静默截断会表现成"我的卡怎么没来",而那是最难反查的一种失败。
PICKUP_BOARD_LIMIT = 50


def pickup_boards(project_board, owner=None, store=None, limit=PICKUP_BOARD_LIMIT):
    """领卡该扫哪些板 → `(boards, truncated, dropped)`。

    ## 组成

        项目板(保底,永远在第一个)
      + 本项目**本人**名下 status=active 的 WorkItem 的 `wi_*` 板

    ## 三条边界,每条都有理由

    ① **按项目收窄。** `/work [n] [project]` 本来就是项目作用域的命令;跨项目把别的项目的
       活混进来,既不符合语义,也会让 `reachability.gate`(按项目判 substrate)失去意义。
    ② **按 owner 收窄** —— 但只在**有身份时**。无身份(私域本地 stdio / 未归属 token)
       那条路上没有第二个用户,贸然全滤会让单用户部署一张卡都领不到;这与 `work_api`
       派发闸的既定判据逐字一致。
       ⚠️ 这一层是**省扫描**,不是安全边界。真正的归属闸在 `workitem_dispatch.resolve()`,
       合并之后仍然要过 —— 两者是纵深,不是替代。
    ③ **上游读不到就只回项目板**,不回空:空集会让调用方以为"没有板可扫"。
       退回项目板 = 退回改造前的行为,最坏也只是"看不见 wi_ 板上的卡"(今天的现状),
       而不是"一张卡都领不到"。
    """
    base = str(project_board or "").strip()
    boards = [base] if base else []
    try:
        source = store or _open_store()
        listing = source.list()
    except Exception:  # noqa: BLE001 -- 读不到 WorkItem 就只扫项目板(退回改造前行为)
        return boards, False, 0

    want_project = "project://%s" % base if base else None
    who = str(owner or "").strip()
    candidates = []
    for manifest in listing.get("items") or []:
        if manifest.get("status") != "active":
            continue
        if want_project and str(manifest.get("project_ref") or "") != want_project:
            continue                                   # ① 按项目收窄
        if who and _ref_owner(manifest.get("created_by_ref")) != who:
            continue                                   # ② 有身份才按 owner 收窄
        slug = _board_slug(manifest)
        if not slug or slug == base:
            continue
        candidates.append((str(manifest.get("updated_at") or ""), slug))

    # 最近更新的优先 —— 截断时留下的应该是你正在干的那些活,不是最老的那些。
    candidates.sort(key=lambda item: item[0], reverse=True)
    cap = max(1, int(limit))
    kept = [slug for _updated, slug in candidates[:cap]]
    dropped = max(0, len(candidates) - len(kept))
    return boards + kept, dropped > 0, dropped


__all__ = ["live_boards", "pickup_boards", "PICKUP_BOARD_LIMIT"]
