# ProjectWorkspace × Hand × Runner：详细执行计划

> 状态：已完成（2026-08-31）。架构依据：[ADR 0129](../adr/0129-project-workspace-hand-runner-routing.md)。
> 实机收据：[ProjectWorkspace × Runner 双机真实链路](../evidence/project-workspace-runner-real-chain-2026-08-31.json)。
> 本计划取代 `cockpit-runtime-center-implementation-plan.md` 中所有 Task→Lane、Team selector routing、
> logical placement registry 和 Project allowed/default Lane 设计；统一 Task Session、人工接管、Workbench
> 直连和 Runtime Center 联合读模型继续执行。

## 0. 完成定义

全部完成必须同时满足：

1. Team 正式声明 Pi Hand，并至少有一个 Pi Profile；Profile descriptor 暴露兼容 harness。
2. `/do`/Task automatic 创建只选择 Profile，由 Work 写入不可伪造的 Hand 快照。
3. 每个自动化 Project 有且只有一个 confirmed ProjectWorkspace。
4. Runner 精确绑定 Machine、Hand 与 registered Omnigent Agent，可 enable/drain/disable/probe。
5. dispatcher 只按 `ProjectWorkspace.machine == Runner.machine` 且 `Task.hand == Runner.hand` 派发。
6. Attempt 冻结完整解析结果；retry 不因控制面变化换机器或 Agent。
7. Cockpit Task 页面不再让用户选择 Lane/Host/Agent；运行中心能解释完整匹配链。
8. 人工 Task 支持新建、关联、打开、解除关联 Session；automatic Session 也能从 Task/运行中心打开。
9. 北京与新加坡各完成一条 Pi/HY3 真实 Task；Runner 暂停负例证明不会跨 Machine 回退领取。
10. 已同步远端 master 并处理导航/生成物冲突；最终回归与发布收据见上述 evidence。

## 1. 目标模型

### 1.1 Task execution

```text
mode            manual|automatic
hand?           Team Hand name; automatic required
```

`assignee` 仍在 Task 顶层，必须是 Team Profile。删除新写入口中的 `lane_ref`、`hand_ref`、`host_selector`。
Kanboard metadata 新增 `oc_hand`。Adapter 在迁移窗口可读旧字段用于显示，但不得将其用于新派发。

Work application 注入窄接口：

```python
resolve_assignment(project, assignee) -> {profile, hand, compatible_harnesses}
```

automatic create/update 必须调用它；调用方不能绕过。更换 assignee 时重新冻结 Hand。

### 1.2 ProjectWorkspace

Project owner 新增 CAS aggregate：

```text
project
machine_ref
workspace                 absolute, founder-only control/read
root_fingerprint?         confirmed Project identity evidence
verification              confirmed|unverified
revision
created_by/updated_by
created_at/updated_at
```

每个 Project 只有一行。dispatcher 只接受 `confirmed`。普通 Project 页面只收到 machine label 与 readiness，
不收到绝对路径。

### 1.3 AutomationRunner

```text
runner_ref
name
machine_ref
hand
agent_ref                 registered Omnigent Agent
status                    enabled|draining|disabled
max_concurrency
revision
created_by/updated_by
created_at/updated_at
```

Application 在 enable 时阻止同一 `machine_ref + hand` 出现第二个 enabled Runner。实时 Host、Harness、Agent、
active count 和 availability 由 Runtime Center 联合读取，不落表。

### 1.4 ProjectAutomationPolicy

```text
project
enabled
max_concurrency
revision + audit fields
```

Policy 不包含 Runner/Lane/selector。enabled 只表示允许扫描；有无可用执行资源由实际交集决定。

### 1.5 Attempt snapshot

```text
runner_ref + runner_revision
project_workspace_revision
resolved_assignee + resolved_hand
resolved_machine_ref
resolved_agent_ref + resolved_agent_harness
resolved_host_ref
resolved_workspace_digest
```

不复制 Prefect/Session live state，不公开绝对 workspace。历史 Lane/route 字段保持可读，新的 Attempt 不写。

## 2. 选择算法

dispatcher 对每条 automatic Ready Task 顺序执行：

1. 验证 Project policy enabled 和项目并发容量。
2. 验证 Task assignee 是适用于该 Project 的声明 Profile。
3. 验证 Task Hand 快照等于当前 Profile Hand；不一致则 block/skip 并提示重新分配，不静默改写。
4. 读取 confirmed ProjectWorkspace。
5. 查找唯一 enabled Runner：同 Machine、同 Hand。
6. 验证 Runner 并发容量。
7. 通过 HostLink 把 Machine 解析成唯一 Omnigent Host。
8. 验证 Host online、Agent 存在、Agent harness 与 Hand 相容且 Host harness ready。
9. reserve Attempt 并冻结上述结果，再启动 Prefect Flow/Omnigent Session。

扫描阶段和 begin 阶段使用同一 resolver。两阶段之间发生修改时，begin 重新验证 revision；已 reserve 的 retry
只使用快照。没有候选、多个候选、HostLink 多义或 provider unknown 都 fail closed，并在 Runtime Center 显示
具体原因。

## 3. 后端施工阶段

### M1 · Team 与 Squad 收口

- 删除 Squad 的 active repository/application/tool/storage catalog surface，保留历史文件和 legacy uninstall。
- 添加 Pi Hand、compatible harness `pi` 和 Pi Profile。
- `TeamApplication.resolve_assignment(project, assignee)` 成为 Work/Automation 共用窄合同。
- 更新生成的 Role map、wire baseline、模块/术语文档。

验收：Pi 出现在 roster 与 Hands；Project scope 错误、未知 Profile、selector 遗留均 fail closed。

### M2 · ProjectWorkspace authority

- 在 Project domain/application/repository/API 增加 get/set/confirm 用例与 CAS。
- 增加 Object DB schema；Machine ref 必须存在于 Substrate declaration。
- founder Human API 增加 placement mutation；worker 获得只读窄接口。
- 提供旧 `OC_AUTOMATION_PLACEMENTS_JSON` 的 dry-run/apply migration。
- 对北京/新加坡执行远端 identity/path 核验，只有核验通过的当前 workspace 标 confirmed。

验收：Project 指向不存在 Machine、相对路径、revision 冲突、未确认位置均被拒绝。

### M3 · Runner control

- 新增 `AutomationRunner` domain/repository/application/API；`automation_runner` 为新表。
- Policy 升 v2，只保留 enabled/max_concurrency。
- create/update/enable/drain/disable/probe 均 founder-only、CAS、Audit。
- enable 时验证 Team Hand、Machine、Agent/harness，并保证 Machine+Hand 唯一 enabled。
- 写 lane→runner/policy migration；删除未投入生产的 route migration WIP。

验收：机器不匹配的 Runner 永远不是候选；draining/disabled 不接新任务但不破坏已有 Attempt。

### M4 · Task contract

- Kanboard metadata 加 `oc_hand`；contract/UI/API 改为 `execution.hand`。
- Work application 在 automatic create/update 时从 Team Profile 派生 Hand。
- `/do` 与 Cockpit 只提交 assignee；删除 Lane/Host/Agent 输入。
- 存量 automatic Task dry-run 推导；无法推导时列出并保持不可派发。

验收：调用方伪造 Hand、缺 assignee、Profile 不适用 Project 时创建失败；manual Task 保持兼容。

### M5 · Resolver、dispatcher 与 Attempt

- 建立唯一 `AutomationResourceResolver`，组合 Team、ProjectWorkspace、Runner、HostLink 与 live Provider。
- dispatcher 和 TaskAutomationApplication 共用 resolver，不各写一套路由。
- 并发统计从 Lane 改为 Runner；Prefect tag 改为 `oc-runner`、`oc-hand`、`oc-machine`。
- Attempt schema v4 写新快照；Task Session binding 使用 runner ref 作为来源审计，历史 lane 只读。
- 完成/multi-HITL/takeover/retry/usage 判据保持不变。

验收：新加坡 Agent 即使在线，只要 `one-creator` ProjectWorkspace 在北京，就不能领取；更改 Workspace/Runner
不改变已存在 Attempt 的 Host/Agent。

## 4. Cockpit 施工阶段

「运行中心」与「工作台」始终是两个独立一级入口，不合并页面：前者承载全局资源、调度与活跃现场总览；
后者承载单个 Omnigent Session 的对话、HITL、终端、文件和 diff。两者只用 Session deep-link 互通，
Project Task 详情也只展示执行摘要并提供“打开现场”，不嵌入或复制工作台能力。

### M6 · Project Task 与统一 Session

- automatic Task 表单只选择 Team Profile，并就地展示“将使用 Hand: Pi/Codex/...”。
- Task 卡展示 Profile/Hand、Attempt 实际 Runner/Machine/Agent、来源徽标和失败原因。
- manual Task 完成：新建空 Session、关联已有 Session、打开现场、解除关联。
- 新建 manual Session 默认使用 ProjectWorkspace；高级 founder 操作才允许显式选择其他已确认位置。
- Workbench 继续浏览器直连 Omnigent；Panel 不代理 chat/terminal/files/diff。

### M7 · 运行中心

页面分为四块：

1. 全局状态：中心 Worker、Prefect、在线 Host、运行中/等待人工/失败 Session。
2. Project 工作区：Project、Machine、confirmed、自动化启停、项目并发。
3. Runners：Machine、Hand、Agent、enabled/draining/disabled、实时 readiness、活跃数与 probe。
4. 活跃现场：manual/automatic 来源、Task、Attempt、Profile/Hand、Runner、Machine/Host、打开工作台。

Project member 只看授权 Project 的脱敏位置和 Session；founder 才能看到绝对路径与执行资源 mutation。

## 5. 迁移与删除顺序

1. 先创建 ProjectWorkspace/Runner 新表和只读投影，不切 dispatcher。
2. dry-run 输出每个旧 Lane/Policy/Task 的确定映射与阻断原因。
3. 真实核验北京 `one-creator` workspace，写 confirmed ProjectWorkspace。
4. 从 `beijing-pi` 生成 Pi Runner，disabled 创建、probe 成功后 enable。
5. 把 canary Task 改写为 Profile+Hand；shadow 比较旧 Lane 与新 resolver 结果。
6. 切 dispatcher 与 begin 到新 resolver，运行新的真实 Pi/HY3 Task。
7. 观察成功后停止新写 Lane/selector/legacy Task 字段。
8. 删除旧 Lane/route UI/API/runtime code；DB 表和历史 Attempt 字段暂留只读。
9. 独立清理 `OC_AUTOMATION_PLACEMENTS_JSON`；不保留运行时 fallback。

回滚只切 dispatcher 版本，不回写或删除 Omnigent Session、Kanboard Task、Prefect Flow Run。

## 6. 测试矩阵

### 领域/集成

- Team Profile→Hand、Project applicability、Pi harness compatibility。
- ProjectWorkspace CAS、Machine 校验、绝对路径、confirmed gate。
- Runner CAS、唯一 Machine+Hand、状态与并发。
- resolver 的成功、无 workspace、错误机器、错误 Hand、Agent 缺失、harness 不兼容、Host offline/unknown。
- Task automatic 派生 Hand，旧字段不参与新派发。
- Attempt reserve/dedupe/retry snapshot、HITL、takeover/return、completion usage。

### Browser

- automatic Task 只选 Profile，无 Lane/Host/Agent 控件。
- Runtime Center 可查看/修改 Workspace、Policy、Runner，并展示部分上游失败。
- manual Session 四动作 desktop/mobile。
- automatic Session 深链、HITL、takeover 状态。

### 真实链路（已通过）

- 北京：`one-creator + Pi Profile + Pi Runner + HY3` 完成一条真实 Task。
- 跨机器负例：停用新加坡 Pi Runner 后，`algorithm_practice` 明确报告目标 Machine 无可用 Pi Runner，
  不会回退到仍在线的北京 Runner。
- kill/restart：Prefect worker、Omnigent Host、反向隧道各一次；不得重复 Session/模型调用。
- 最后跑 Python gates、architecture contracts、TypeScript build/lint、Playwright focused/full 和生产 smoke。

实现结果保持「运行中心」与「工作台」为独立一级入口。远端最新导航把 Project Task 的执行摘要与
Workbench deep-link 统一到同一导航体系，但没有把 Runtime Center 与 Workbench 合成一个页面。

## 7. 提交与发布

建议提交边界：

```text
docs: replace lane routing with project workspace runner model
feat(team): declare pi hand and retire squad surface
feat(project): add authoritative execution workspace
feat(automation): route tasks by project workspace and hand runner
feat(work): derive automatic task hand from team profile
feat(cockpit): manage workspaces runners and unified task sessions
chore(migration): convert lane policy and task metadata
test(runtime): prove cross-machine routing and takeover recovery
```

全部实现和真实验证完成后，拉取最新 `origin/master`、处理冲突、重跑最终回归；只在所有 gate 通过后推送
远端 master。
