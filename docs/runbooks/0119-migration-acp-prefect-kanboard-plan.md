# 执行计划:L1/L2/L3 归还生态迁移(ACP · Prefect · Kanboard)

> 配套设计裁定:[ADR 0119](../adr/0119-runner-truth-execution-realign-acp-prefect-kanboard.md)
> 目标:自研 ~4800 行 → ~600 行 adapter;接 agent=配置;全程 SQLite;UI 归 cockpit。
> 原则:**契约冻结 · 竖切先行 · 双读对账 · L2 先于 L3 · adapter 越薄越对**。

---

## 0. 总览与门禁

```
Phase 0  契约冻结 + 基线快照        ── Gate-0: 契约测试全绿(黄金样本)
Phase 1  L1 ACP 收薄               ── Gate-1: 单一 ACP driver 跑通一个执行体
Phase 2  L2 Prefect PoC(竖切,不接主流程) ── Gate-2: claim→run→pause→resume 端到端
Phase 3  L2 Prefect 接主流程        ── Gate-3: HITL 权威迁至 Prefect,双读对账归零
Phase 4  L3 Kanboard PoC(竖切,不接主流程) ── Gate-4: 一张真卡语义全覆盖
Phase 5  L3 Kanboard 接主流程       ── Gate-5: read-model 逐字段 diff 归零后切写
Phase 6  退役自研旧码 + 收尾         ── Gate-6: adapter ≤600 行,旧目录删除
```

**每个 Gate 未过不得进入下一 Phase。** 任何阶段对外 MCP 工具签名零改动。

**不可破坏面(全程冻结)**:
`work_next` `work_context` `work_signal` `work_alive` `workitem_create` `team_commit`;
`kanban_tools`(卡18+run9+混合9);cockpit `snapshot.py` 的 read-model 形状。

---

## Phase 0 · 契约冻结 + 基线(1–2 天)

**目的**:在动任何实现前,把"正确"钉死成可执行测试,后续每个 Phase 都拿它当准入门。

1. **抓黄金样本**:对现网跑一遍典型链路(`/do` 建卡→ready→claim→run→一次 HITL→验收),把每个 MCP 工具的请求/响应 JSON 存为 `runner/tests/contract/golden/*.json`。
2. **写契约测试** `runner/tests/contract/test_tool_contract.py`:回放黄金样本,逐字段断言。这是 Gate-0~6 的公共门禁。
3. **登记语义清单**:把 `work_execution` 4222 行按 ADR 0119 §5 标注每段属于「退役/瘦身/保留」,产出 `docs/work/0119-semantic-inventory.md`(迁移进度看板)。

**Gate-0**:契约测试对现有实现全绿(证明测试本身可信)。
**回滚**:纯新增测试与文档,无回滚需求。

---

## Phase 1 · L1 ACP 收薄(2–3 天)

**目的**:`drivers/` 只留一个通用 ACP driver + bridge,删 per-agent 定制。

1. 保留 `drivers/hermes_acp.py` 的 ACP 会话逻辑,抽出**执行体无关**的 `drivers/acp.py`(连接、message/tool/approval/clarify/respond)。
2. 把 `gateway_acp.py`、`process_json.py`(claude -p / codex exec)改写为**配置 profile**,而非独立 driver 代码。
3. `runner.yaml` 里以 `drivers.<name>.transport: acp` + endpoint 配置声明执行体。新增 agent = 加一段配置。
4. 删除 per-agent 特判分支。

**Gate-1**:任选一个执行体(Hermes ACP)经统一 driver 跑通一次 run;契约测试全绿。
**回滚**:git revert `runner/oc_runner/drivers/`,不涉及 oc_app。

---

## Phase 2 · L2 Prefect PoC — 竖切,不接主流程(3–5 天)

**目的**:证明 Prefect 能吃掉 supervisor/lease/HITL,拿到手感。**零改 oc_app,SQLite 不动。**

1. `pip install prefect`,起本地 Prefect(SQLite backend,`PREFECT_HOME` 指向 `oc-storage/prefect`)。
2. 新建 `runner/poc_prefect/flow.py`,一条 flow:
   - `@task claim` → 调**现有** `mcp_client` 的 `work_next`(读现网真相,只读)。
   - `@task acp_run` → 起 Phase 1 的统一 ACP driver。
   - `pause_flow_run(wait_for_input=...)` 等 HITL → 模拟从外部 resume。
   - `@task signal_done` → 调 `work_signal`(可指向影子板,不写现网)。
3. 手工 kill Prefect worker,验证 `resume` 后 flow 从 pause 点继续(durable 验证)。

**Gate-2**:`claim→acp_run→pause→(重启 worker)→resume→signal` 端到端跑通。
**产出**:一页《Prefect 能替代的 runner 机制清单》,对照 `supervisor/policy/execution/hitl.py` 逐项打勾。
**回滚**:删 `runner/poc_prefect/`,零影响。

---

## Phase 3 · L2 Prefect 接主流程(1–2 周)

**目的**:HITL 与 run 态权威从 WorkExecution 迁到 Prefect;`runner` 机制码退役。

1. **兼容层先行**:`oc-adapter/execution.py` 把 `work_signal/work_alive/kanban run 语义` 的调用转译到 Prefect flow;对外签名不变。
2. **HITL 权威切换**:pending 状态机(`pending.py`)改为**投影** Prefect pause 态;`/next` 待人项读 Prefect,Kanban comment 仅人看投影(修订 0094)。
3. **双读对账**:run 态同时写旧 `run.py` 与 Prefect,`docs/work/` 记录 diff;连续 N 次归零后,旧 `run.py/lease.py/events.py/mailbox.py` 置为只读→删除。
4. **契约测试**全程守门。

**Gate-3**:HITL/run 权威在 Prefect;双读对账归零;契约测试全绿;`runner/oc_runner/{supervisor,policy,execution,hitl}.py` 退役。
**回滚**:兼容层开关 `OC_EXEC_BACKEND=legacy|prefect`,可即时切回旧实现。

---

## Phase 4 · L3 Kanboard PoC — 竖切,不接主流程(3–5 天)

**目的**:验证 Kanboard(SQLite)能装下 OC 卡语义。**隔离容器,不接主流程。**

1. `docker-compose` 加 `oc-kanboard` 服务(headless,SQLite 卷 `oc-storage/kanboard`),仅内网。
2. `pip install kanboard`(官方 client),新建 `oc-adapter/poc_kanboard/probe.py`,对一张真卡验证:
   - **依赖边** → `createTaskLink`(blocks/is blocked by)→ adapter 内拓扑出 ready 集。
   - **run_id / 验收 / autonomy** → task `metadata`(任意 KV)。
   - **HITL 投影** → task `comment` + `column=blocked`。
   - **原子认领** → `updateTask` 乐观并发(替代 `lease.py` 的 F2 修复)。
3. 拿 Phase 0 黄金样本里的卡结构,逐项映射,产出 `docs/work/0119-kanboard-field-map.md`。

**Gate-4**:黄金样本中每个卡语义在 Kanboard 上都有承载点,无遗漏;并发认领无双领。
**若某语义装不下** → 记入 ADR 0119 §5「真护城河」,单独裁定,不硬塞。
**回滚**:停 `oc-kanboard` 容器,删 poc 目录。

---

## Phase 5 · L3 Kanboard 接主流程(1–2 周)

**目的**:Task 存储从 `backlog.md`/object_db 切到 Kanboard;卡实现码退役。

1. **兼容层**:`oc-adapter/cards.py` 把 `kanban_tools` 18 个卡函数落到 Kanboard client;对外签名不变。
2. **双写→双读对账**:卡写入同时进旧 backlog 与 Kanboard;cockpit `snapshot.py` 的 read-model 用两个后端各生成一份,逐字段 diff。
3. 对账连续归零后,`kanban_tools` 读路径切 Kanboard,旧 `backlog.py/cards.py/graph.py` 存储部分置只读→删。
4. **DAG 拓扑**从 Kanboard task links 计算,保留在 adapter(~60 行)。

**Gate-5**:read-model 逐字段 diff 归零;cockpit 板/DAG 渲染无变化(cytoscape-dagre 不改);契约测试全绿。
**回滚**:`OC_TASK_BACKEND=backlog|kanboard` 开关即时切回。

---

## Phase 6 · 退役旧码 + 收尾(3–5 天)

1. 删除已只读的 `runner/oc_runner/{supervisor,policy,execution,hitl}.py`、`work_execution/{backlog,cards,run,lease,events,mailbox}.py` 的退役部分。
2. 清点 `oc-adapter/` 总行数。
3. cockpit:确认只读 OC 契约面(底层已 Kanboard/Prefect),弃用 Kanboard PHP UI(不暴露)。
4. 更新 ADR 0094 的 superseded 部分交叉引用;`status: proposed → accepted`(ADR 0119)。

**Gate-6**:`oc-adapter/` ≤ ~600 行;`docs/work/0119-semantic-inventory.md` 每项落「退役/瘦身/保留」终态;契约测试全绿;`/do` `/next` cockpit 用户零感知。

---

## 关键风险与守则

| 风险 | 守则 |
|---|---|
| adapter 膨胀成新单体 | 破 ~1000 行即停,裁定「重造轮子」还是「真护城河」(ADR 0119 §5) |
| 对外契约漂移 | 契约测试是每个 Gate 的硬门;先兼容层后迁实现,签名零改 |
| L3 先于 L2 白搬 | 严格 Phase 2/3 在 4/5 之前——Prefect 先剥走 run 态,L3 才薄 |
| Kanboard webhook 弱 | HITL 权威在 Prefect;cockpit 可轮询 Kanboard,事件延迟不影响正确性 |
| 被迫上 Postgres | Prefect 与 Kanboard 都强制 SQLite 配置;CI 校验无 PG 依赖 |
| 无法回滚 | 每层留后端开关(`OC_EXEC_BACKEND`/`OC_TASK_BACKEND`),灰度可即时切回 |

## 时间线(粗估,单人)

```
P0 契约冻结      1–2 天   ┐
P1 ACP 收薄      2–3 天   │ 低风险,可并行
P2 Prefect PoC   3–5 天   ┘
P3 Prefect 接入  1–2 周   ← 关键路径,删码最多
P4 Kanboard PoC  3–5 天
P5 Kanboard 接入 1–2 周   ← 动 Task 真相,双读对账最谨慎
P6 退役收尾      3–5 天
                 合计 ≈ 6–8 周
```

## 首步(今天可做)

1. `docs/work/0119-semantic-inventory.md` 建表,把 `work_execution` 逐文件标退役/瘦身/保留。
2. 抓 Phase 0 黄金样本 + 写契约测试骨架。
3. 起 Phase 2 的 `runner/poc_prefect/flow.py`(零改 oc_app,先摸 Prefect 手感)。
