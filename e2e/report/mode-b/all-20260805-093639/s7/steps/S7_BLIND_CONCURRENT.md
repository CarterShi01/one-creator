**CC:** 让我查询看板上的所有卡片。

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__recall_board", "max_results": 1}

`tool: mcp__brain-mcp__recall_board` args≈{"view": "list", "status": ""}

**CC:** 当前我的 persona 是 `hand`，无法直接拉全板视图（整板列表是编排面权限）。让我试试通过 `workitem_list` 工具查询。

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__workitem_list", "max_results": 1}

`tool: mcp__brain-mcp__workitem_list` args≈{}

`tool: mcp__brain-mcp__recall_board` args≈{"view": "mine"}

**CC:** `recall_board(view='list')` 被拒（需要 orchestrator 权限），但 `workitem_list` 返回了我可见的内容，同时提示有 5 条被过滤（不属于我）。

以下是我能看到的全部工作项（每条对应一张根卡），共 **30 条**，另有 **5 条**不属于我无法展示，总计至少 **35 张**。

---

**项目：`oc-e2e-demo`**（全部 30 条均在此项目）

| # | 标题 | 创建时间 |
|---|------|----------|
| 1 | S7 协作探针 | 08-05 01:56 |
| 2 | S8 通知链探针 | 08-05 01:47 |
| 3 | P1 全景探针 P1-093103 | 08-05 01:31 |
| 4 | P1 全景探针 P1-092539 | 08-05 01:25 |
| 5 | P1 全景探针 P1-092211 | 08-05 01:22 |
| 6 | P1 全景探针 P1-091824 | 08-05 01:18 |
| 7 | P1 全景探针 P1-091436 | 08-05 01:14 |
| 8 | e2e KB04 probe | 08-04 10:06 |
| 9 | e2e CC18 det-vanjing | 08-04 10:04 |
| 10 | e2e CC14 DAG | 08-04 10:04 |
| 11 | e2e CC13 | 08-04 10:04 |
| 12 | e2e CC12 | 08-04 10:04 |
| 13 | e2e CC11 | 08-04 10:04 |
| 14 | e2e CC03 | 08-04 10:04 |
| 15 | manual done-then-extend probe | 08-04 09:48 |
| 16 | manual extend probe | 08-04 09:48 |
| 17 | e2e CC18 det-vanjing (2) | 08-04 09:46 |
| 18 | manual cross-board probe B | 08-04 09:38 |
| 19 | manual cross-board probe A | 08-04 09:38 |
| 20 | e2e CC18 det-vanjing (3) | 08-04 09:37 |
| 21 | manual cross-board probe B (2) | 08-04 09:36 |
| 22 | manual cross-board probe A (2) | 08-04 09:36 |
| 23 | e2e CC18 det-vanjing (4) | 08-04 09:36 |
| 24 | e2e CC14 DAG (2) | 08-04 09:36 |
| 25 | e2e CC13 (2) | 08-04 09:36 |
| 26 | e2e CC12 (2) | 08-04 09:36 |
| 27 | e2e CC11 (2) | 08-04 09:36 |
| 28 | e2e CC03 (2) | 08-04 09:36 |

（另有 2 条：manual cross-board probe A/B 各一批）

---

**说明：**

- 以上是**工作项（WorkItem）层**，每条对应各自看板的根卡。每张板内部可能还有子卡，但我作为 `hand` 没有整板 `list` 权限，看不到各板的子卡总数。
- **`filtered_not_mine: 5`**：系统告知还有 5 条工作项因不属于我而被过滤，我无法看到其内容。
- 若需要完整的逐卡明细（含子卡），需要通过 OC 编排面（orchestrator persona）查询。