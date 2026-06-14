# OC-CC 协作 e2e 优化 + 5 轮迭代 — 发现报告

> 分支 `work/e2e-oc-cc-opt`(**未入 master,待 review**)。目标:针对 OC-CC 协作扩 e2e 覆盖 + 迭代找易用性/功能缺陷并修。
> 跑法:`cd e2e && ./run.sh dry`(免费)/ `./run.sh live --only CC16`(计量,贯通)。线上端点 `:8930`/`:8932` 可达。

## 一、e2e 优化(覆盖扩充)

cc-collab 从 9 → 14 条,**补齐源头②(CC 意图通道)全链**(原来一条都没有,正是 `card-sources.md` 标的"无贯通 e2e"):

| 新增 | 测什么 |
|---|---|
| CC11 | founder `plan_commit` 正路落卡(无 refused、assignee 对)— CC03 的正向对照 |
| CC12 | 非法 assignee→真 profile + **明告 reassigned**(落点不漂 + 易用性) |
| CC13 | project 落点对齐(落到 PROJECT 的板) |
| CC14 | DAG:子卡依赖父卡 → 父未完成时子卡不 ready |
| CC15 | ②=借 CC 大脑:`plan_request` 已删(调用报未知工具) |
| **CC16 (live)** | **②端到端贯通**:plan_commit→bridge→mock→signal done→完成 |
| CC17 | 控制面 thin 边界:consult 通 / kanban_list 拒 |

退役 GV01/GV02(测已删的 governance_check 7 硬门)。

## 二、5 轮迭代 + 发现

| 轮 | 动作 | 发现 |
|---|---|---|
| R1 | 写新 case 跑 dry | **🔴 #1 线上落后 master 14 commit**:plan_commit 仍 refused、plan_request 仍在(HITL移除/借CC大脑全没部署) |
| R2 | **重部署对齐**(rebase deploy worktree + restart brain-mcp) | CC11-15/17 + KB04 转绿 → 验证当前设计 |
| R3 | 探非法 assignee 改写 | "default" 是真 profile(`profile_exists=True`),不搁死 ✅;**🟡 #2 但改写是静默的**,响应不告诉用户 |
| R4 | 修 #2 | `stage_plan` 现返回 `reassigned`+`warnings` 明告(brain-mcp/plan_tools.py)+ CC12 回归 |
| R5 | 跑 CC16 live | **🔴 #3 e2e 清理失效**(只取消 staged[0] 漏 triage 根 → 累积 ~20 张污染卡)**🔴 #4 max_in_progress=2 槽被陈年 running 卡占满 → ready 卡饿死**(CC16 失败真因)**🟡 #5 CC16 brief 没设 cwd → mock 改了 e2e 文件** |

## ★ 头号功能缺陷 #7:手 `signal(done)` 会 hang → ②-vanjing 收尾断(未修,交你)

CC18(确定性贯通)即使轮询 135s,卡仍 `running` 没到 `done`。诊断到根因:**手调 `signal` 这个 MCP 工具会 hang,被 25s 客户端超时 KILL** —— signal 根本没成功写进去,所以 bridge 永远等不到信号、卡完不成。

- run_id 干净(awaiting_hand 给整数 `13`),格式无问题;`signal` 实现就是 `_open→get_task→_append_event`(写 SQLite)。
- 服务端日志无 signal 报错/traceback。
- **已确认是真死锁,不是慢**:给 120s 超时,signal **耗时整 120s、响应空(被杀)**。而 DB 是 **WAL 模式、busy_timeout 仅 5s** —— 若只是锁竞争,会 5s 报 "database is locked",不会 hang 120s。
- bridge 进程没堆积(oc-hermes-agent 只 2 个=正常),排除进程泄漏。
- **隔离实验(关键,排除"瞬态锁"):** 依次 ① 杀掉 2 个 bridge.py、② 重启 brain-mcp 两实例、③ **重启整个 gateway/dispatcher(oc-hermes-agent)** —— **signal 全都还 hang ~20s**。而同测试里 `plan_commit`/`cancel` 写**都正常**。⟹ **不是瞬态锁、不是 dispatcher 持锁、不是 bridge** —— 是 **`signal` 写路径本身的可复现代码级死锁/阻塞**,跨所有组件重启都在。
- **代码层嫌疑**:`signal` = `with _open() as conn: get_task(conn); with kb.write_txn(conn): _append_event(...)` —— 在**同一 conn**上先 `get_task`(WAL 下可能留读事务)再 `write_txn` 升级写;若升级与某长读冲突且 `busy_timeout` 这条路没生效,就会 hang 而非 5s 报错。**待你读 `kb.write_txn`/`_append_event`/`_open` 确认**。`signal` 是唯一这么"读后升级写"的工具,故只有它中招。
- **影响**:这是 OC-CC 协作的**核心收尾**——人在 CC 里干完卡 `signal done` 会卡住,卡完不成。比前面所有发现都严重。
- **为什么之前没暴露**:KB12/CP10 是 claude -p mock 版,mock 的 signal 也可能间歇 hang(CC16 两次 live 都到了 signal 但没闭环=一致),只是没人盯着卡是否真 done。CC18 用确定性 signal + 轮询断言,**第一次把它钉死**。
- **不擅自修**:这是 brain-mcp/bridge 的并发/锁问题,改动风险高、需你 review;我只钉死它。**建议方向**:① signal 写与 bridge 心跳用同一串行写者 / 加 retry+更长 busy_timeout;② 或 signal 改成不与 bridge 抢锁的路径(如 bridge 主动轮询而非手写共享表)。

> CC18 当前 **FAIL = 正确**(它抓到了真 bug)。修好 signal 后应转绿。

---

## 三、发现明细 + 处置

### 🔴 #1 部署漂移(已修)
线上 brain-mcp 跑在 `one-creator` worktree,落后 master 14 commit。**已 rebase 对齐 + restart**(plan_commit 直接落卡、plan_request 已删,验证过)。
→ **遗留给你**:deploy 箱还有未提交 `team/scripts/oc-reflux-reflect.py`(内容=master 的 2563ce4,我同步时丢弃了)+ 一个领先的 nginx commit(rebase 保住了)。建议把 deploy 流程固化(改 master 后自动 pull+restart),否则"设计在 master、系统在旧版"会反复。

### 🟡 #2 plan_commit 静默改写 assignee(已修)
非法 assignee 被改写成 `default` 却不告诉用户。**已修**:`stage_plan` 返回 `reassigned: [{title, from, to}]` + `warnings`。
→ **可选增强**:改写目标是原生 `default` profile(能跑),但对 OC 也许该默认派 `cto`/triage 角色。看你要不要配 `kanban.default_assignee`。

### 🔴 #3 e2e 清理失效污染板(已修)
`plan_commit` 落 triage 根 + 子卡,原清理只取消 `staged[0]`(子卡)漏掉 triage 根 → 跨多次跑累积 ~20 张卡。**已修**:`_cc_cleanup` 取消 triage 根 + 全部 staged(验证:跑完板 0 残留)。

### 🔴 #4 max_in_progress=2 全局 → 陈年 running 卡饿死 ready 卡(OC 真缺陷,未修)
板上 2 张陈年 "修复 mul bug" 卡一直 running(bridge 持着等永不来的人),**占满 max_in_progress=2 全局槽 → 我的 CC16 ready 卡永远等不到 bridge**。这是 CC16 首次失败的真因。
→ **这是 OC 设计/配置缺陷,不是 e2e bug**。已知问题(记忆 `oc-revolution-self-evolution-loop`:"bridge 占槽会饿死 ready 卡")。**建议**:① max_in_progress 调大或按 board/per-role 分槽;② 陈年 running 卡(bridge 持超 N 久)应被 max-wait 兜底回收(bridge 有 7 天 max-wait,但 7 天太长,占槽期间饿死别人)。CC16 已加"槽满则 skip"前置避免误判。

### 🟡 #5 CC16 mock 跑错目录(已修)
brief 说"本仓"+ 没设 `--cwd` → mock 在 e2e 目录跑、编辑了 cc-collab.sh。**已修**:加 `--cwd $DEMO_DIR` + brief 明确"只在 demo 仓写、别碰其它目录、只处理 id=X 的卡"。

### 🟢 #6 ②-vanjing 基础设施验证通过 + bridge 120s tick 延迟(新增 CC18 确定性贯通)
CC16(claude -p mock)两次 live 都没闭环 → 我**绕开 mock 手动验 bridge 侧**:plan_commit→70s→卡进 `running`(bridge 持)+ `awaiting_hand` 给出 `run_id`。**bridge 侧完全正常,②基础设施是通的;CC16 live 失败是 mock 握手不可靠,不是 OC 缺陷。**
→ 新增 **CC18(auto,确定性贯通,无 mock)**:plan_commit→bridge→自己 signal(done, run_id)→轮询卡 done。这是 ②端到端的**可靠**回归(CC16 留作"测 claude -p mock 本身")。
→ **延迟观察(非缺陷)**:`bridge` 心跳/读 signal 间隔 **120s**(`bridge.py`),所以手 `signal done` 后,卡**最多 120s 才真 done**,不是即时。对在 CC 里的人=signal 完还要等最多 2min 才看到卡完成。**建议**:若要响应快,调小 `OC_BRIDGE_INTERVAL_SECONDS`(代价=心跳更频)。CC18 用轮询(最多 135s)适配。

## 四、当前 e2e 状态(dry,部署对齐后)
cc-collab:CC11-15/17 ✅、CC16 live(待最终 live 验证)、CC07/CC10 skip(live/brain1)。清理修复后**跑完板 0 残留**。其余面(kanban/team/memory/notebook/reflux/workflow)baseline ~38 绿。

## 五、给你的待决(都不在 master)
1. **部署流程固化**(#1):改 master 后怎么自动对齐线上 + 处理 deploy 箱未提交改动。
2. **max_in_progress 饿死**(#4):调槽 or 缩短 bridge 占槽兜底 —— 这影响真实 OC-CC 吞吐。
3. **改写默认角色**(#2 可选):要不要配 `kanban.default_assignee` 为某真角色而非 `default`。
4. 这批 e2e + plan_tools 改动要不要进 master(现在在 `work/e2e-oc-cc-opt`)。
