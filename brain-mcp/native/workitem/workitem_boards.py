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
        listing = source.list()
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


__all__ = ["live_boards"]
