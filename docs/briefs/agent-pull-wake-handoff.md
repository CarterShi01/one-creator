# Agent 领任务与唤醒：交接清单（给部署测试机）

Date: 2026-11-09
Branch: `feat/agent-pull-wake`（基于 `origin/master@f1ce4203`，未推送）
Worktree: `.claude/worktrees/agent-pull-wake`
Design: [详细设计](agent-pull-wake-detailed-design.md) · [实施计划](agent-pull-wake-implementation-plan.md) ·
[ADR 0154](../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md)（proposed）·
[调研](../research/agent-wake-ladder-and-coverage-2026-11-09.md)

这份清单写明已经做了什么、开发机上验证过什么、必须在测试部署机验证什么、哪些事需要创始人决定。

---

## 0. 结论

- 领任务合同、人机往返、唤醒载体、接入合同的**后端已落地**，对应实施计划的阶段 0—4，外加阶段 6 的第一步。
- **默认不改变任何现有行为。** 向 Agent 发放自动 Task 由 `OC_WORK_PULL_DISPATCH` 控制，默认关闭；
  Omnigent 与 Prefect 的旧路径原样保留。
- **没有删除 Omnigent 的任何功能。** 删除属于阶段 7，前置是测试机上的验证实验通过并得到创始人确认。
- **没有做界面。** Cockpit 尚无租约、时间线、Agent 可达性的界面；HTTP 接口已就绪，属于阶段 5。
- 开发机只跑了与改动直接相关的检查，完整门禁与真机实验留给测试部署机。

## 1. 提交

| 提交 | 内容 |
|---|---|
| `243c56b6` | 调研、设计、实施计划 |
| `0f0d43e1` | Work 租约：领取、汇报、提问、提交、放弃、回收、暂停、在线记录、Message、HTTP 路由 |
| `7bcf56e5` | 经真实组合的检查；汇报在并发改动时重试 |
| `0edb95c8` | 接入合同：唤醒方式目录与 `/api/setup` 的 `dispatch` 段；重建客户端与 Hand 发布包 |
| `e45c9287` | 把空执行后端与后端选择函数搬出 Omnigent 包 |
| `38f69ef0` | 人手动完成或归档 Task 时结束租约 |
| `d0e8bf36` | ADR 0154、交接清单、计划状态、公开的 `WorkLeaseAPI` 合同 |
| 之后的提交 | 服务进程里的定时提醒；独立评审发现的修正（见 §3.1） |

## 2. 新增与改动

### 2.1 对外接口

MCP 角色 `work/claim`（Agent 用）：

| 工具 | 作用 |
|---|---|
| `register-agent` | 声明 Agent 种类与唤醒方式，并开始一次可达性探测 |
| `next-task` | 领取下一张可执行的自动 Task |
| `claim-task` | 领取指定的就绪 Task |
| `report-progress` | 汇报并续租，返回当前指令 |
| `ask-human` | 提问并等待 |
| `submit-task` | 提交完成 |
| `release-task` | 放弃 |

`work` 角色新增（人或其主 Agent 用）：`task-lease`、`control-task`、`answer-task-question`、
`dispatch-status`、`set-dispatch-pause`、`ping-agent`。

HTTP：`GET /v1/work/lease`、`POST /v1/work/lease/control`、`POST /v1/work/lease/answer`、
`GET /v1/work/dispatch`、`POST /v1/work/dispatch/pause`、`POST /v1/work/dispatch/sweep`、
`POST /v1/work/agents/ping`。

Message 类型（producer `work.dispatch`）：`work.dispatch.available`、`work.dispatch.unclaimed`、
`work.lease.waiting`、`work.lease.blocked`、`work.lease.completed`。

`/api/setup` 新增 `dispatch` 段；每个 Agent 与接入目标新增 `wake`。只增不改。

### 2.2 数据

新迁移 `work.leases.v1`，追加在迁移清单末尾，依赖 `work.tasks.v1`。五张表：
`work_task_lease`、`work_task_lease_event`、`work_task_offer`、`work_dispatch_control`、`work_agent_presence`。
不触碰任何旧表，不迁移旧数据。

### 2.3 环境变量

| 变量 | 默认 | 含义 |
|---|---|---|
| `OC_WORK_PULL_DISPATCH` | 关 | 是否向来领的 Agent 发放自动 Task，并产生可领与无人领取的 Message |
| `OC_WORK_LEASE_TTL_SECONDS` | 900 | 租约时长 |
| `OC_WORK_LEASE_WAIT_SECONDS` | 604800 | 等待人回答时的时长 |
| `OC_WORK_LEASE_MAX_EXPIRIES` | 3 | 连续过期多少次后阻塞 |
| `OC_WORK_UNCLAIMED_ESCALATION_SECONDS` | 1800 | 无人领取多久后提醒人 |
| `OC_WORK_LEASE_PER_AGENT` | 1 | 每个 Agent 同时持有的租约数 |

Message 的收件人沿用 `OC_MESSAGE_RECIPIENT_REF`；未配置时不产生 Message，租约功能不受影响。

### 2.4 同步更新的生成物与台账

图种子（471 → 485 个节点）、指令评审 pin（新增 `work/claim`，更新 Architecture 的 Work 节点）、
MCP 角色地图与其设计文档、能力清单、契约台账（341 个工具、172 条路由、20 项事实、19 条模块依赖）、
部署契约基线、客户端与 Hand 发布包。测试里固定的数量已同步：角色 79、工具 341、程序 144、导航片段 177。

## 3. 开发机已验证

用主仓库的虚拟环境在 worktree 里运行，全部通过：

- 租约合同：`python -m oc_app.tests.check_work_leases`
- 真实组合（服务、Message、审计、MCP 工具）：`python -m oc_app.tests.check_work_lease_composition`
- Work 既有检查：`check_work`、`check_work_context`、`check_work_planning`、`check_work_architecture`、
  `test_work_objectdb_store`
- Message：`check_message`、`check_message_mcp`、`check_message_http`、`check_message_producers`
- 图与评审：`test_runtime_instruction_reviews`、`test_graph_managed`、`generate_graph_seed.py --check`、
  `generate_mcp_role_map.py --check`、`check_application_root`、`check_routing_surface`
- 契约与边界：`check_oc_app_contracts.py`、`check_domain_layout.py`、`check_vertical_ownership.py`、
  `check_external_agent_core_exit.py`、`check_agent_interface_dependencies.py`、
  `check_final_architecture_readiness.py`、`check_repository_hygiene.py`、`product_source_boundary.py`
- HTTP：`check_http_api`、`check_single_facade_host`、`check_public_surface`
- 接入与分发：`test_agent_setup_entry`、`test_agent_entry_adapters`、`test_distribution_entrypoints`、
  `check_distribution_facade`、`selftest_v2.py`、`selftest_agent_adapters.py`、`selftest_architecture_profile.py`、
  三个发布包的 `--check`、`compile_capability_manifest.py --check`
- 执行后端相关：`check_runtime_provider`、`check_runtime_center`、`check_runtime_http`、`check_runtime_host_http`、
  `check_hands_control_cards`、`check_task_sessions`、`check_task_automation`、`check_task_execution`、
  `check_personal_runtime_profile`、`check_product_topology`、`test_product_provider_separation`、
  `test_worker_provider_capabilities`、`ops.tests.test_external_agent_separation`
- 原生运行时：`deployment.tests.test_native_runtime`、`tools.verification.test_product_artifact_gate`

开发机上未通过但与本次改动无关：

| 检查 | 原因 |
|---|---|
| `check_oc_app_architecture.py` | `origin/master` 上已存在：`oc_app/bootstrap/graph_admin.py:22` 使用 argparse |
| `check_node_catalog_introspection` | worktree 里没有物化 Contexture 源码 |
| `test_architecture_instruction_reviews` 的 1 个用例 | 同上，缺 Contexture 的 schema 文件；其余 4 个通过 |
| `check_agent_adapter_admission` | 需要受管 Team 来源的地址与凭据 |

开发机上没有运行：`e2e/run.sh`、前端的全部测试、`contexture check`、
`agent_interface_gate.py offline` 整体、原生安装包构建、任何真机或真实 Agent。

### 3.1 独立评审

提交 `d0e8bf36` 之后，我让一个没有看过实现思路的评审只读检查了租约的全部代码。它确认了 7 个缺陷和 3 个低危安全点，
都已修复并各有回归用例（`check_work_leases` 的 `check_recovery_and_boundaries`）：

| 发现 | 修复 |
|---|---|
| 租约已结束但 Task 没能移回看板时会永久卡在 running | 租约带归还标记，下一次操作或清理补做 |
| 提交使 Task 完成后，若租约同时被人改动，Agent 会收到错误且缺少完成记录 | 关闭租约时重读重试 |
| 租约到期或放弃会撤销人设置的阻塞 | 只在 Task 仍为 running 时移动 |
| 暂停或继续会清掉之前的方向说明 | 方向说明与暂停原因分开保存 |
| 重复提问会抹掉尚未读到的答案 | 先返回未读答案 |
| 人解除阻塞后，过期一次就再次阻塞 | 计数从解除之后重新开始 |
| 被持有的 Task 被移回待办后仍被当作无人领取 | 可领队列排除有持有者的 Task；离开队列时撤回提醒 |
| 任何登录用户都能触发清理 | 接口只允许 owner |
| `"false"` 这样的字符串会被当作真 | 要求真正的布尔值 |
| 持有者失去项目权限后仍能操作租约 | 每次调用重新校验 |

评审未发现令牌泄漏、越权完成任务、两个持有者并存或存储层的原子性问题。
它指出的一处未修：每个 Agent 的租约上限检查与领取不在同一事务里，同一 Agent 的两个并发调用可能超出上限，影响小。

## 4. 测试部署机要做的事

### T1 完整门禁

```bash
uv run python tools/verification/agent_interface_gate.py offline
```

通过标准：除上表第一行这一项既有失败外全部通过。重点看三处：

- 前端合同测试（`frontend/web/ui-contract/setup.spec.ts` 等）是否接受 `/api/setup` 新增的字段。
  我读过校验器 `frontend/contract/agent-setup.ts`：它只取已知字段，新增的 `dispatch` 与 `wake` 会被忽略而不是拒绝；
  但前端测试在开发机上没有运行。
- 三个发布包的 `--check`。开发机用本地环境重建了它们，若摘要不一致以测试机重建为准。
- 部署契约基线 `wire-baseline.json` 是手工加入 13 个新工具的，部署后跑一次 sweep 确认无漂移。

### T2 数据库升级

在正式实例的备份副本上执行升级，确认 `work.leases.v1` 作为清单末尾的迁移被应用，五张新表存在，
旧表与旧数据不变，服务正常启动。回滚方式是恢复备份；新表不被旧代码读取。

### T3 开关关闭时无行为变化

不设置 `OC_WORK_PULL_DISPATCH`，跑一遍现有的自动执行验收（Prefect 加 Omnigent）。
通过标准：行为与升级前一致；收件箱不出现 `work.dispatch.*` Message；
`work/claim/next-task` 返回 `reason: "disabled"`。

### T4 验证实验（决定能否进入阶段 5）

准备：给 oc-app 设置 `OC_WORK_PULL_DISPATCH=1` 并重启；确认 `OC_MESSAGE_RECIPIENT_REF` 已配置；
停用该项目的旧自动执行（避免两条路径抢同一张 Task，虽然抢也只有一方成功）。

接入两个不同的 Agent，一个 Code Agent，一个办公 Agent。对每个 Agent：连接 MCP，让它读取
`/api/setup` 的 `dispatch` 段并照做，最后由一个新会话调用一次 `next-task`。
在 `GET /v1/work/dispatch` 里确认它出现并有实测的响应时间。

主流程：建一个三步的自动任务链，A 做第一步，B 做第二步，A 做第三步。

五种意外，每种都要记录现象与是否正确收场：

| 意外 | 做法 | 通过标准 |
|---|---|---|
| 两个会话抢同一任务 | 同一 Agent 开两个会话同时调用 `next-task` | 只有一个拿到租约，另一个得到 `busy` 或空 |
| 中途叫停 | 执行中调用 `control-task` 的 `stop` | Agent 下次汇报收到 `stop` 并停下；Task 变为阻塞；旧令牌失效 |
| 执行到一半关掉会话 | 直接关闭 Agent | 到期后 Task 回到待领，下一个执行者在返回里看到上一轮记录 |
| 等人回答后恢复 | Agent 调 `ask-human`，人用 `answer-task-question` 回答 | 收件箱出现并随后消失一条等待 Message；Agent 拿到答案继续 |
| 中途换会话接手 | 第二步做到一半关闭会话，由新会话接手 | 完成质量与不换会话时对比，记录差距 |

同时量四项体验指标：接入一个 Agent 的步数；派活到开始执行的时间；每天被打扰的次数；
心跳型 Agent 每天产生的空对话数。

还要观察的 Agent 行为：是否按间隔汇报；收到 `pause` 是否把进展写入 `notes.md`；
是否在发布子角色里写 `findings.md` 与 `acceptance.md` 后才提交；新会话与定时任务里连接器是否默认可用。

### T5 唤醒路由

为一条已有的厂商通知路由把最低优先级设为 `normal`，确认项目出现可领 Task 时厂商收到一次提醒，
且提醒内容不含任务标题或描述。再确认无人领取超过阈值后，人收到一条 `unclaimed` 的推送。
开关打开后服务进程每隔一段时间（阈值的四分之一，30 到 300 秒）自动检查一次；
要立即触发可调用 `POST /v1/work/dispatch/sweep`。

## 5. 已知限制

1. **没有界面。** 人目前只能通过 MCP 工具或 HTTP 接口查看与控制租约。
2. **定时提醒只在开关打开的服务进程里运行。** 多个 oc-app 进程同时运行时会各自检查，
   Message 按项目与任务去重，不会重复提醒。
3. **结果文档的写入不校验租约。** 被收回租约的 Agent 仍能写 `findings.md`，但无法使任务完成。
4. **图版本 pin。** 租约冻结了执行描述里的 Profile 版本；Agent 经 MCP 打开执行角色时是否读到同一版本，
   需要对照受管图验证。旧路径的执行者能力证据对 MCP 领任务不适用。
5. **唤醒声明全部未经真机验证**，目录里标为 `verified: false`。
6. **Message 只发给一个收件人**（`OC_MESSAGE_RECIPIENT_REF`），多人团队里不会按项目成员分发。
7. **每个 Agent 的租约上限不是原子检查。** 同一 Agent 的两个并发 `next-task` 可能各领到一张。
8. **租约时长与长时间无工具调用的步骤。** Agent 若连续 15 分钟不调用 OC，租约会被回收并重新派发。
   需要按实测调整默认值。
9. **L1（MCP Events）与钩子包未实现**，属于阶段 9。
10. **受保护发行。** 新增的 Python 模块都在已有包内，合并 `feat/protected-release` 后需确认它们被编译进原生库。

## 6. 需要创始人决定

| 事项 | 我的建议 |
|---|---|
| ADR 0154 目前是 proposed | 验证实验通过后改为 accepted，并修订 ADR 0122、0126、0150 |
| 过渡期是否保留 Omnigent | 保留到 T4 通过；现在的开关就是按这个做的 |
| Prefect 何时退役 | 阶段 5 切换后紧接着做，单独成任务 |
| 结果文档写入是否要求有效租约 | 阶段 5 一并改，注意对用户自己开的会话的影响 |
| 官网 `work.automation` 的说法 | 切换后按新路径核对一次措辞 |

## 7. 后续入口

- 阶段 5（切换）与阶段 7（删除）的逐项清单见实施计划。影响面的文件级清单见调研文档「下掉 Omnigent」一节，
  其中只有标 ✓ 的四条经过复核，动手前应再核对。
- Cockpit 可直接基于 `/v1/work/lease` 与 `/v1/work/dispatch` 做三块界面：Task 的进展时间线与问答、
  Agent 卡片与「叫一声」、暂停开关。
- 主仓库工作目录（`feat/protected-release`）里留有两份未跟踪的调研文档副本和一处
  `docs/research/README.md` 的改动，内容已在本分支提交，合并前应在那边丢弃，避免冲突。
