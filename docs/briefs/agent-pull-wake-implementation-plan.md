# Agent 领任务与唤醒：实施计划

> 状态：阶段 0—4 的后端与阶段 6 的第一步已在分支 `feat/agent-pull-wake` 落地（开发机只跑了相关单项检查，
> 没有做界面）；其余未开始。
> 设计见 [`agent-pull-wake-detailed-design.md`](agent-pull-wake-detailed-design.md)，
> 当前进度与待办见 [`agent-pull-wake-handoff.md`](agent-pull-wake-handoff.md)。

## 原则

1. **先接上新路径，再拆旧的。** 阶段 1—4 只新增，不改变旧路径的任何行为；阶段 5 切换；阶段 6—8 删除。
2. **每个阶段结束时分支可运行。** 不留半删状态。
3. **不迁移旧数据。** 旧的尝试、会话绑定、Runner 记录随旧路径一起删除。
4. **完整门禁在测试部署机上跑。** 本机只跑与改动直接相关的检查。
5. **不推送、不触发 CI**，除非得到明确许可。

## 阶段总览

| 阶段 | 内容 | 性质 | 状态 |
|---|---|---|---|
| 0 | 调研、设计、计划、交接文档 | 文档 | 完成 |
| 1 | 领任务合同：租约、时间线、暂停开关、MCP 工具 | 新增 | 完成 |
| 2 | 人机往返：提问与回答、停止与改方向、HTTP 路由、Message | 新增 | 完成 |
| 3 | 唤醒：可领与无人领取的 Message、在线记录、叫一声、回收与定时提醒 | 新增 | 完成 |
| 4 | 接入合同：两档能力、唤醒方式目录、心跳指令模板 | 新增 | 完成 |
| 5 | 切换：自动执行改道、结果写入校验租约、Cockpit 改读新接口 | 改造 | 未开始，需先通过验证实验 |
| 6 | 搬走寄居代码、改造连带功能 | 改造 | 第 1 步完成，其余未开始 |
| 7 | 删除 Omnigent：界面、接口、客户端、部署、provider | 删除 | 未开始 |
| 8 | Prefect 退役 | 删除 | 未开始 |
| 9 | L1 MCP Events、钩子包 | 新增 | 未开始，依赖外部条件 |

## 阶段 1：领任务合同

交付：

- `oc_app/modules/work/policies/task_lease.py`：状态集合、期限、资格判定、控制指令的纯规则。
- `oc_app/modules/work/adapters/objectdb_leases.py`：四张表的 SQL 与仓储；迁移 `work.leases.v1`。
- `oc_app/modules/work/application/leases.py`：`WorkLeaseApplication`。
- `oc_app/capabilities/work/claim.py`：角色 `work/claim` 与 Agent 侧工具。
- `oc_app/bootstrap/storage.py`、`services.py`：登记迁移与组合。
- `oc_app/tests/check_work_leases.py`：合同检查。

验收（本机可跑）：

- 两个调用者并发领取同一 Task，只有一个成功。
- 到期回收后 Task 回到待领；连续过期达到上限后阻塞。
- 旧令牌在租约结束后被拒绝。
- 证据不全时提交被拒绝且状态不变；齐全时 Task 完成并返回新就绪的下游。
- 暂停开关生效。

## 阶段 2：人机往返与控制

交付：

- 提问、回答、停止、暂停、继续、改方向，及其事件与 revision 确认。
- `oc_app/modules/work/application/lease_messages.py` 与 Message 目录里的新类型。
- 人侧 MCP 工具（Work 角色）与 HTTP 路由。
- 审计收据。

验收：

- 提问后产生一条待处理 Message；回答后 Message 结束，Agent 下次汇报拿到答案。
- 停止后旧令牌失效，Task 阻塞。
- 改方向的说明在下一次汇报返回，Agent 回传 revision 后记为已送达。

## 阶段 3：唤醒

交付：

- `work.dispatch.available` 与 `work.dispatch.unclaimed` 的发布与结束。
- Agent 在线记录、`register-agent`、`ping-agent`、可达性派生。
- 回收过期租约（每次租约操作顺带完成）与处理无人领取提醒的 `sweep` 操作；
  发放开关打开时由服务进程定时执行（`oc_app/hosts/service/dispatch_sweeper.py`）。

验收：

- 项目出现可领 Task 时恰好一条 `available`；领完后结束。
- 超过阈值无人领取时出现 `unclaimed`；被领取后结束。
- 叫一声后，下一次 `next-task` 记为应答并得到用时。

## 阶段 4：接入合同

交付：

- `hands/adapters/entrypoints.json`：新增 `wake_levels`、`agent_wake` 与每个目标的 `wake`，schema 标识不变。
- `/api/setup` 输出 `dispatch` 段：工具引用、接入步骤、心跳间隔三档与指令模板、一键唤醒的一句话。
- `integrations/desktop-agents/README.md` 更新。
- 重新生成客户端与 Hand 发布包（它们打包了目录文件和能力清单摘要）。

本阶段只增补字段。两档能力与 `managed` 相关字段的删除放在阶段 7，避免旧客户端在过渡期失效。

## 阶段 5：切换（需先通过验证实验）

前置：在测试部署机上完成下面的验证实验并得到创始人确认。

1. 自动 Task 不再由 Prefect 派发：停用 `oc-work-dispatch` 与 `oc-work-task` 部署，`ready_tasks` 即为可领队列；
   `OC_WORK_PULL_DISPATCH` 的默认值改为开，随后删除这个开关。
2. `move_task` 中「自动 Task 只能由 Prefect 身份完成」的判断改为「只能经租约提交完成」。
3. `write-result`、`append-result`、`append-notes` 在 Task 有未结束租约时要求带令牌。
4. Cockpit：Task 执行面板改读 `/v1/work/lease`；Agent 页改读 `/v1/work/dispatch`；「今日」的等待项改用 `work.lease.waiting`。
5. `automation/messages.py` 的四种 `automation.*` Message 停止产生。
6. 官网 `work.automation` 的说法按新路径核对。

### 验证实验

1. 用两个不同的 Agent（一个 Code Agent、一个办公 Agent）跑一个三步任务：A、B、A。
2. 制造五种意外：两个会话抢同一任务；中途叫停；执行到一半关掉会话；等人回答后恢复；任务中途换会话接手。
3. 量四项指标：接入步数、派活到开始执行的时间、每天被打扰次数、每天空对话数。

## 阶段 6：搬走寄居代码与改造连带功能

1. `DisabledHandsProvider` 与 `configured_hands_provider` 移出 `hands/providers/omnigent/`（已完成，现位于 `hands/providers/`）。
2. 知识同步收缩到上传来源。
3. Team 能力获取去掉会话验证。
4. 自动化执行者列表改读 `hands/adapters/agents.json`，随后与 Runner 一起退役。

## 阶段 7：删除 Omnigent

顺序固定，每一步结束后跑相关检查：

1. 界面与接口：执行现场、运行中心、手机端工作现场入口、`oc_app/http_api/oidc/`、相关 HTTP 路由、Hands 的 MCP 角色。
2. 自动化：`automation/` 中依赖会话的部分、`hands/task_sessions/`、`hands/control/`。
3. 客户端：`oc enroll --managed`、`oc agent`、`oc omnigent`、`oc connect`、`distribution/client/omnigent_host.py`、
   `agent_runtime.py`、`agent_mcp_environment.py`、桌面端执行开关；接入合同里的 `managed` 字段。
4. 部署：原生运行时里的 `omnigent-server` 进程、`envs/omnigent`、锁文件、8443 端口、打包步骤、存储目录、备份检查、反向隧道服务。
5. `hands/providers/omnigent/` 本身、15 个补丁、专属测试与门禁。
6. 数据：新增迁移，丢弃 `task_session_binding`、`automation_attempt_binding`、Runner 与 Lane 表（丢弃前须确认）。
7. 文档：新 ADR 取代 ADR 0122、0126、0150 的相关部分；回写 `docs/design/`；四个 operator 角色配置退役。

## 阶段 8：Prefect 退役

`automation/prefect_*`、`prefect-server` 与 `work-automation` 进程、core 锁文件中只为 Prefect 存在的依赖。
定时日程若仍依赖 Prefect，需先确认替代方案。

## 阶段 9：依赖外部条件的增强

- L1：在 MCP 端点上实现 `io.modelcontextprotocol/events`，以 `work.dispatch.*` Message 为事件源。
  前置是 Contexture 传输层支持该扩展，以及 SEP-3415 的接口稳定。
- 钩子包：随 MCP 一起分发，停止钩子里调用 `next-task`，工具调用前的钩子校验租约。先做 Claude Code 与 Codex。

## 风险

| 风险 | 应对 |
|---|---|
| Agent 不按间隔汇报，租约被过早回收 | 默认时长 15 分钟；按实测调整；固定指令里写明间隔 |
| 新会话里连接器未启用，心跳空跑 | 接入时由新会话应答探测，测不通即显示「需要你提醒」 |
| 切换后自动执行回退 | 阶段 5 之前旧路径完整保留；切换以提交为界，可整体回退 |
| 删除面过大引入遗漏 | 阶段 7 按固定顺序分提交，每步跑对应门禁 |
| 新增工具改变已评审的角色指令 | 同步更新图种子、角色地图、能力清单与指令评审 pin，并在交接里列出 |
