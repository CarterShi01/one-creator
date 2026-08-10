"""brain-mcp · projection/adapters/kanban — 看板只读适配器(FIELD-MAP §1.3 / §1.2)。

真相源:kanban(`brain-mcp/domains/execution/kanban_tools.py`)。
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


def scan_boards(boards=None):
    """**该被扫的板** —— 所有扇出的唯一入口(ADR 0087 修订)。

    改成一个 WorkItem 一块板之后,`known_boards()`(= 存在过的所有板)会随历史
    线性增长且**永不回落**(Hermes 没有删板原语)。热路径必须只扫**活板**。

    `boards` 显式传入时原样用;`None` 时问 `workitem_boards.live_boards()`;
    它答"不知道"(None)才退回 `known_boards()` —— 退回是**兜底**,不是常态,
    因为那条路会把已结束的活的板重新拖回来。
    """
    if boards is not None:
        return list(boards)
    try:
        _repo.ensure_brain_mcp()
        from workitem_boards import live_boards
        live = live_boards(project_boards=_project_boards())
    except Exception:  # noqa: BLE001 -- 活板算不出就退回全量,宁可多扫不可漏扫
        live = None
    if live is not None:
        return list(live)
    return list(_tools().known_boards() or [])


def _project_boards():
    """项目板(存量 WorkItem 的卡 + 不属于任何活的临时卡都在这里)。

    与 `workitem_service.live_authorities()` 用同一条路取项目,保持一处真相。
    """
    try:
        projects = _repo.project_api().Project.normalized()
    except Exception:  # noqa: BLE001 -- 拿不到就只靠 WorkItem 自己的板
        return []
    return [item.get("board") or item["slug"] for item in projects]


def digest(board=None, since_event_id=0, limit=20):
    """整板快照 + 事件。返回 `board_digest()` 原样,由 egress 负责裁剪。"""
    K = _tools()
    return K.board_digest(board=board, since_event_id=since_event_id, limit=limit)


def boards(limit=200, board_list=None):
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
    for slug in scan_boards(board_list):
        # ADR 0097 W5:一块板一条连接跑完 —— 改造前这里是 3 次 list_cards()
        # (running/blocked/ready 各一次) + 1 次 board_activity(),每次各开各关一条连接;
        # 现在一次 list_cards_by_status() 一条 SQL 拿全部状态,board_activity() 复用同一条连接。
        with K.open_connection(board=slug) as conn:
            grouped = K.list_cards_by_status(
                board=slug, conn=conn, per_status=limit,
                statuses=("running", "blocked", "ready"))["columns"]
            act = K.board_activity(board=slug, conn=conn)
        out[slug] = {
            "running": [c["id"] for c in grouped["running"]],
            "blocked": [c["id"] for c in grouped["blocked"]],
            "ready": [c["id"] for c in grouped["ready"]],
            "oldest_blocked_at": act.get("oldest_blocked_at"),
            "last_move_at": act.get("last_move_at"),
        }
    return out


def runs(limit=500, board_list=None):
    """全部活板的活跃 Run 元数据。真相仍在 Hermes kanban,这里只读并展平。"""
    K = _tools()
    out = []
    for slug in scan_boards(board_list):
        out.extend(K.active_runs(board=slug, limit=limit).get("runs") or [])
        if len(out) >= limit:
            break
    return out[:limit]


def blocked(board_list=None, limit=200):
    """**全部活板**的 blocked 卡(带标题/assignee/board)。

    ★ 这修的是一个 ADR 0087 之后的漏报:座舱收件箱的 `decision_queue` 一直取
      `board_digest(board=None)` —— 那是**单块板**(`kb.get_current_board()`),
      而一活一板之后活卡都在 `wi_*` 板上。**手 blocked 的卡因此进不了收件箱。**
      同一份快照里 `boards` / `boards_detail` / `runs` / `board_graphs` 早就是全板扫的,
      只有喂收件箱的这一路还是单板 —— 迁移时漏掉的一条。

    看板不可达 → 抛(由 `probe()` 兜成 `sources.blocked.ok=false`);
    刻意不返回 `[]`:空列表 = "查过了没有 blocked",与"查不了"是两回事。
    """
    K = _tools()
    out = []
    for slug in scan_boards(board_list):
        for card in K.list_cards(status="blocked", board=slug, limit=limit)["cards"]:
            out.append({"board": slug, "id": card.get("id"), "title": card.get("title"),
                        "assignee": card.get("assignee"), "priority": card.get("priority")})
    return out


def pending(board_list=None, limit=200):
    """**全部活板**上现在等人答的待人项(HITL)。

    ★ 复用 `domains/execution/pending.py` 的**同一套**解析与状态机 —— 手面
      (`work_pending`)与座舱走同一份实现。这正是「真相源一个、触发点两个」那条:
      在这里另写一份解析,两个面迟早给出不同的答案。

    陈旧过滤(run 已被取代的项不诈尸)也复用 `work_api.is_stale_request`,同理。
    """
    K = _tools()
    _repo.ensure_brain_mcp()
    import pending as PEND
    import work_api as WORK
    out = []
    for slug in scan_boards(board_list):
        # ADR 0097 W5:一块板一条连接 —— 每张 blocked 卡此前要各开两条连接
        # (comments_of + card_observation),现在都复用扫这块板时开的那一条。
        with K.open_connection(board=slug) as conn:
            blocked_cards = K.list_cards(status="blocked", board=slug, limit=limit,
                                         conn=conn)["cards"]
            for card in blocked_cards:
                items, _resolved = PEND.parse(
                    K.comments_of(card.get("id"), board=slug, conn=conn))
                if not items:
                    continue
                obs = K.card_observation(card.get("id"), board=slug, conn=conn)
                live = ((obs.get("card") or {}).get("current_run_id")
                       if isinstance(obs, dict) else None)
                for item in items:
                    if WORK.is_stale_request(item, live):
                        continue
                    out.append({**item, "board": slug, "card": card.get("id"),
                                "card_title": card.get("title"), "assignee": card.get("assignee")})
    return out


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

    ⚠️ `event_limit` 参数保留但**不生效**(与改造前逐字节相同 —— 那时它经
    `board_digest(limit=event_limit)` 传下去,而 `board_digest` 内部只拿这个 `limit`
    去查 running/ready/blocked 三栏,`events_since` 永远是硬编码 `limit=200`;
    这个函数从没消费过 digest 的那三栏,所以 `event_limit` 从一开始就是死参数。
    这里如实保留同一个死参数,不假装修好一个从未生效过的东西)。

    为什么不用 `board_digest()`:它只给 running/ready/blocked 三栏(它是给大脑每轮
    注入用的摘要,不是给人看的板)。人要看的板必须**六列齐全** —— 少了 triage/todo,
    「还没被分诊」和「已就绪」就分不开了。

    ⚠️ 多取一条(`per_column + 1`)只为判断"是否被截断",出境时由 egress 砍回 per_column。
    看板最容易骗人的方式就是只显示前 N 张却让人以为是全部。

    ADR 0097 W5:改造前这里是 6 次 `list_cards()` + 1 次 `board_digest()`
    (后者内部**又**是 3 次 list_cards + 1 次 events_since)—— 十次连接,而
    `board_digest()` 的 running/ready/blocked 三栏从未被这个函数用过(下面只取了
    它的 `board`/`cursor`/`recent_events`),那三次是纯浪费。现在一块板一条连接:
    一次 `list_cards_by_status()` 拿六列,一次 `events_since()` 直接拿游标 —— 2 次查询。
    """
    K = _tools()
    with K.open_connection(board=board) as conn:
        batch = K.list_cards_by_status(
            board=board, conn=conn, per_status=per_column, statuses=_COLUMNS)
        evs = K.events_since(
            since_event_id, board=board, limit=200, conn=conn,
            kinds={"completed", "discovery", "blocked", "fail"})
    cursor = max([e["id"] for e in evs], default=since_event_id)
    return {
        "board": batch["board"],
        "cursor": cursor,
        "columns": batch["columns"],
        "recent_events": evs,
    }


def boards_detail(per_column=200, max_boards=200, board_list=None):
    """**活板**的六列投影。

    **看板不可达 → 抛**(由 `probe()` 兜成 `sources.boards_detail.ok=false`)——
    刻意不返回 `[]`:空列表 = "查过了,一块板都没有",与"查不了"是两回事。

    ★ 板粒度改成一个 WorkItem 一块之后,`max_boards` 从 20 提到 200:20 是按
      "板≈项目"定的,现在板≈活,20 会把大部分活默默切在外面。
    ⚠️ 已知缺口:**超出 `max_boards` 时仍然是静默丢弃**。`probe()` 的 meta 只有
      ok/error 两档,没有"部分"这一档,补它要动快照契约与前端 —— 不在本轮。
      已记入 docs/TODO.md。200 这个数字是"够用到该修它的时候"的意思,不是"够用"。
    """
    K = _tools()
    out = []
    for slug in scan_boards(board_list)[:max_boards]:
        out.append(board_columns(board=slug, per_column=per_column))
    return out


def graphs(max_graphs=200, roots_per_board=20, node_limit=500, board_list=None):
    """**活板**的执行子图,按 sink 卡(图的天然根)枚举。

    **看板不可达 → 抛**(由 `probe()` 兜成 `sources.board_graphs.ok=false`)——
    刻意不返回 `[]`:空列表 = "查过了,一张图都没有",与"查不了"是两回事,
    而前端要靠这个区别决定是渲染空态还是渲染源故障。

    ★ 两处修正(ADR 0087 修订):
      ① `max_graphs` 原先**同时**当作"每块板取几个 root"用,于是第一块板有 20 个 sink
         就把总预算吃光、后面的板一张都轮不到(强烈偏向 `known_boards()` 的头部,
         而那个顺序本身是不保证的)。现在每板的 root 上限独立 = `roots_per_board`;
      ② 总上限从 20 提到 200,理由同 `boards_detail`。
    ⚠️ 同样的已知缺口:超限仍是静默截断,见 `boards_detail` 的说明与 docs/TODO.md。
    """
    K = _tools()
    out = []
    for slug in scan_boards(board_list):
        if len(out) >= max_graphs:
            break
        # ADR 0097 W5:一块板一条连接 —— graph_roots() + 该板每个 root 的 subgraph()
        # 改造前各开各的;现在共享同一条(仍然是"一块板一个 sink 列表 + N 次子图查询",
        # 只是省掉 N+1 次连接开销,查询次数本身没变——sink 枚举与子图遍历天然是两类查询)。
        with K.open_connection(board=slug) as conn:
            roots = K.graph_roots(board=slug, limit=roots_per_board, conn=conn).get("roots") or []
            for root_id in roots:
                if len(out) >= max_graphs:
                    break
                out.append(K.subgraph(root_id, board=slug, limit=node_limit, conn=conn))
    return out
