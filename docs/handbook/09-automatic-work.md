# 让 OC 自动执行

自动执行把一张材料完整、可验收的 Task 交给已确认的 Project 运行路线。第一次需要配置 Project；之后用户只选择“自动执行”，不再逐次拼装 Machine、Agent、Runner 和路径。

这条路线属于团队 Project。Project 固定目录由 Agent 创建/绑定流程确定；自动化只在其上补充默认 Agent、并发和启用状态。修改这些策略会影响之后的 automatic Task，因此需要独立权限、预览和 receipt。

## 一次性 Project 准备

从 Project 首页选择“配置自动执行”，按顺序完成：

1. **核实固定目录**：只读显示创建 Project 时确认的 Workspace 与机器；
2. **选择默认执行身份**：只列出目标机器上可用的团队身份，例如“后台 Copilot”或
   “Windows 工作区 Copilot”；系统再解析它唯一对应的 Runner/Agent；
3. **开启自动执行**：展示最终路线 `Project → Workspace → Machine → Agent` 和并发上限；
4. **运行 readiness 检查**：Workspace confirmed、Host online、Agent harness usable、中心 worker ready 全部成立后才能标为可用。

Runner 默认 disabled。设置默认 Agent 和开启自动执行都是独立可审查写入。目录迁移回到 Agent 的 Project 生命周期完成，不在 Cockpit 自动化配置中切换。

## 创建自动 Task

在规划预览中选择“自动执行”。每个 automatic Task 必须具备：

- 明确 outcome；
- 可逐项判定的 acceptance；
- 完整 brief 和所需上游材料；
- 已解决的能力分配；
- Project 默认运行路线可用。

Task 不保存机器路径、Runner、Agent 或 Host claim。物理路线来自 Project Workspace、Task 的 Team Profile/Hand
和 Machine/Host 关联，派发时再次实时检查。同一个 Hand 有多个通道时精确 Profile 绑定优先；不存在精确绑定时
才使用兼容的通用执行位，绝不按名称或在线状态偷偷换 Agent。

配置尚未就绪时允许创建 Task，但必须显示“等待运行配置”和缺失项；不能显示成已经在运行。

## 运行时会发生什么

1. Task 依赖完成且材料提交后成为 Ready。
2. 中心 dispatcher 选择 Project 的唯一有效路线。
3. Prefect 为该次执行创建 Attempt，负责重试、暂停和恢复。
4. Omnigent 在精确 Host/Agent/Workspace 上创建 Session。
5. Agent 读取 Task Context，执行并发布 `findings.md` 与 `acceptance.md`。
6. Session 回到 idle、有真实用量、验收全部通过后，完成门将 Task 移到 Done。

一个 Task turn 应对应一个 Attempt 和一个 Session。跨机器 fallback 必须显式失败，不得悄悄换机。

## 监控自动执行

“工作台 → 运行中心 → 自动化现场”按以下优先级展示：

- 已停止或失败；
- 等待你处理；
- 进行中；
- 最近完成。

每项至少显示 Project、Task、Attempt、机器、Agent、Session 和当前控制模式。普通健康运行不进入“今天”的待办。

## HITL：回答、接管与归还

### 回答一个问题

当 Agent 只缺一个决定时，在等待项中查看问题、上下文和将受影响的 Task，填写答复后选择“继续自动执行”。系统恢复同一 Attempt，不创建平行 Session。

### 人工接管

需要直接进入现场时选择“人工接管”。CAS 成功后自动 worker 暂停，页面明确显示控制权属于你。完成必要操作后：

- 选择“归还自动控制”，让原 Attempt 继续完成；或
- 明确结束自动 Attempt 并把 Task 转为人工执行。

接管与归还失败时必须回读当前控制方，不允许前端乐观地显示成功。

## 失败与重新执行

- 模型、网络、工具或验收失败会将 Task 阻塞，并保留 outcome reason。
- “重新执行”创建新的 Attempt，沿用当前 Task 内容和最新 Project policy；旧 Attempt/Session 保留为历史证据。
- 若 Workspace 或 Agent 已变化，先在运行配置中重新确认，再重试。
- 自动 Task 不能由普通看板动作直接标记完成。

## 完成标准

- 路线精确落在已确认的机器、Workspace 和 Agent，不发生隐式 fallback。
- 每次执行只有一个活动控制方、一个 Attempt 和一个 Session。
- findings 与逐项 acceptance 支撑完成状态，且刷新后仍可查看。
- 失败、HITL、接管、归还和重试均保留可追溯 receipt。

## 下一步

- **推荐**：自动任务完成后回到 Root Task 验收，再回到[“今天”](06-daily-loop.md)确认待办已经消失。
- 结果会改变未来 Project 工作时，按[信息与知识](11-information-and-knowledge.md)建立唯一长期落点。
- 自动路线或 Attempt 不成立时，沿原对象进入[诊断与恢复](13-recovery.md)，不要重新创建平行 Task。
