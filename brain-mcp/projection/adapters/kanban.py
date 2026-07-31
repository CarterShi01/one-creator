"""brain-mcp · projection/adapters/kanban — 看板只读适配器(FIELD-MAP §1.3 / §1.2)。

真相源:kanban(`brain-mcp/native/kanban/kanban_tools.py`)。
读法:`board_digest()` 一个函数就给全 running / ready / blocked + 自游标以来的事件 + 新游标。

⚠ **persona 约束(FIELD-MAP §2.4)**:`recall_board` 的整板视图对"手"是 denied 的
(ADR 0011 失明,全板视野不给打工手)。本适配器绕开 MCP 意图层、**直调 native 层**
`kanban_tools`,因此不受 persona 门限制——但这也意味着**它必须只在私域脑宿主上跑**。

本模块【只读】,绝不写看板。写动作一律路由到座舱工具(`kanban_complete/block/claim`)。
"""
import _repo


def _tools():
    _repo.ensure_brain_mcp()
    # eager import hermes_native;裸 host 无 hermes 时抛 —— 由 probe 兜成 ok:false
    import kanban_tools as K
    return K


def digest(board=None, since_event_id=0, limit=20):
    """整板快照 + 事件。返回 `board_digest()` 原样,由 egress 负责裁剪。"""
    K = _tools()
    return K.board_digest(board=board, since_event_id=since_event_id, limit=limit)


def boards(limit=200):
    """**每块板**的卡状态 + 时间维度(ADR 0065 裁决 A · brief B5)。

    补的是 `oc-cockpit/PLAN.md` §7 未决 5 的另一半:`work_pipeline` 是**单块板**的快照,
    于是只有恰好等于 `pipeline.board` 的那一个项目拿得到真数,其余 N−1 个全是 0 ——
    而 0 与"不知道"在类型上无法区分。这个函数给出全部板,让投影侧能按项目自己的 board 取。

    返回 `{board_slug: {running, blocked, ready, oldest_blocked_at, last_move_at}}`。
    **看板不可达 → 抛**(由 `probe()` 兜成 `sources.kanban.ok=false`)——
    刻意不返回 `{}`:空字典的意思是"查过了,一块板都没有",与"查不了"是两回事。
    """
    K = _tools()
    out = {}
    for slug in (K.known_boards() or []):
        cards = {st: K.list_cards(status=st, board=slug, limit=limit)["cards"]
                 for st in ("running", "blocked", "ready")}
        act = K.board_activity(board=slug)
        out[slug] = {
            "running": [c["id"] for c in cards["running"]],
            "blocked": [c["id"] for c in cards["blocked"]],
            "ready": [c["id"] for c in cards["ready"]],
            "oldest_blocked_at": act.get("oldest_blocked_at"),
            "last_move_at": act.get("last_move_at"),
        }
    return out


def runs(limit=500):
    """全部板的活跃 Run 元数据。真相仍在 Hermes kanban,这里只读并展平。"""
    K = _tools()
    out = []
    for slug in (K.known_boards() or []):
        out.extend(K.active_runs(board=slug, limit=limit).get("runs") or [])
        if len(out) >= limit:
            break
    return out[:limit]


def graph(root_id, board=None, limit=500):
    """一张 Card 执行子图(ADR 0083)。原样返回 `subgraph()`,裁剪归 egress。"""
    K = _tools()
    return K.subgraph(root_id, board=board, limit=limit)


# 六列 = Hermes 上游 BOARD_COLUMNS 原序。**不在这里归并** —— 归并(含 legacy 值)是
# egress 的事,适配器只负责"把六列取全"。列名与 egress.BOARD_COLUMNS 必须一致,
# 由 selftest 断言守住(两处分别写死会漂)。
_COLUMNS = ("triage", "todo", "ready", "running", "blocked", "done")


def board_columns(board=None, per_column=200, since_event_id=0, event_limit=50):
    """一块板的六列 + 事件游标(ADR 0083 看板面)。

    为什么不用 `board_digest()`:它只给 running/ready/blocked 三栏(它是给大脑每轮
    注入用的摘要,不是给人看的板)。人要看的板必须**六列齐全** —— 少了 triage/todo,
    「还没被分诊」和「已就绪」就分不开了。故这里按列 `list_cards()` 取。

    ⚠️ 多取一条(`per_column + 1`)只为判断"是否被截断",出境时由 egress 砍回 per_column。
    看板最容易骗人的方式就是只显示前 N 张却让人以为是全部。
    """
    K = _tools()
    columns = {}
    for status in _COLUMNS:
        got = K.list_cards(status=status, board=board, limit=per_column + 1)
        columns[status] = list((got or {}).get("cards") or [])
    digest = K.board_digest(board=board, since_event_id=since_event_id, limit=event_limit)
    return {
        "board": (digest or {}).get("board"),
        "cursor": (digest or {}).get("cursor") or 0,
        "columns": columns,
        "recent_events": (digest or {}).get("recent_events") or [],
    }


def boards_detail(per_column=200, max_boards=20):
    """全部已知板的六列投影。

    **看板不可达 → 抛**(由 `probe()` 兜成 `sources.boards_detail.ok=false`)——
    刻意不返回 `[]`:空列表 = "查过了,一块板都没有",与"查不了"是两回事。
    """
    K = _tools()
    out = []
    for slug in (K.known_boards() or [])[:max_boards]:
        out.append(board_columns(board=slug, per_column=per_column))
    return out


def graphs(max_graphs=20, node_limit=500):
    """全部板的执行子图,按 sink 卡(图的天然根)枚举。

    **看板不可达 → 抛**(由 `probe()` 兜成 `sources.board_graphs.ok=false`)——
    刻意不返回 `[]`:空列表 = "查过了,一张图都没有",与"查不了"是两回事,
    而前端要靠这个区别决定是渲染空态还是渲染源故障。

    单张图的节点上限交给 `subgraph()`;图的**张数**上限在这里 —— 快照是给人一双眼睛看的,
    一次塞 200 张图既撑爆快照也没人看得完。
    """
    K = _tools()
    out = []
    for slug in (K.known_boards() or []):
        for root_id in (K.graph_roots(board=slug, limit=max_graphs).get("roots") or []):
            out.append(K.subgraph(root_id, board=slug, limit=node_limit))
            if len(out) >= max_graphs:
                return out
    return out
