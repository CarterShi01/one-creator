# 团队能力与治理

OC 的 Team 不是每个 Project 临时复制的一支 Squad，而是一套可查询、可复用、经治理演进的 Role、Skill、Tool 和 Hand 声明。普通工作只选择需要的能力，不要求先“组建团队”。

## 什么时候看 Team

- 不知道谁适合完成某类工作；
- 规划 DAG 时出现能力缺口；
- 想查看某个 Role 实际可用的 Skill/Tool/Hand；
- 有证据表明现有能力需要改进；
- 需要审核 Team draft、评测结果或晋级候选。

如果只是“我要完成 X”，从 Project 的“开始工作”进入，让规划器按需选择最小能力组合。

## 能力全景

“空间 → 团队 → 能力全景”以 Runtime Role Map 为骨架，展示 Team → Role → Skill/Tool，并聚合共享资源。搜索或选择节点后按需查看：

- 职责和适用范围；
- 执行边界和权限上限；
- 所需程序/Provider；
- 被哪些 Role 复用；
- 真实 ref 和来源声明。

全景是帮助人理解的投影，不创建第二份 Team 声明。

## 咨询与议事

向 Team 提问“谁适合做”“缺什么能力”是只读咨询，不修改 Task。开放问题可用多 Role 议事，输出共识、分歧和建议；确认要执行后仍通过正常工作规划创建 Task。

advisor 只是当前规划会话中的视角，不是持久队伍，也不自动启用或禁用资源。

## Draft 治理

需要永久新增、修改或退役 Profile/Skill/Tool 时：

1. 从团队页的「沉淀能力」动作、系统观察或人工提案创建 Team draft；
2. 写清原因、预期效果、目标范围、完整候选内容和 provenance；
3. 审核者查看原文、冲突和影响；
4. 选择批准、驳回或退回修改；
5. 批准只代表允许进入后续 PR/apply，不直接篡改运行声明；
6. 应用后通过新会话和目标 Role 验证能力真的改变。

## 能力演进

“构建”接收已审核的 taskset，以限定 backend/model、任务数量和 edit budget 运行评测；“审核”比较候选、学习建议和结构体检；“运行”管理 Provider 状态、原生 routine 与 RunReceipt。

没有 scheduler 或 Provider 不具备操作时，相关按钮必须禁用并说明缺口，不能用前端假状态模拟成功。

## Project 与 Team 的关系

- Project 可以通过任务分配引用 Team Profile，但不复制 Profile 定义。
- automatic Task 的能力分配与物理 placement 是两件事：Profile 回答“需要什么职责”，Project runtime policy 回答“在哪台机器由哪个 Agent 执行”。
- 当前小型互信团队共享全部 Project；账号不是 Team Role，Project 也不复制成员 ACL。Team Role 只描述完成工作所需的可复用职责与能力。
- Session 以是否绑定团队 Task 划边界：已绑定现场是团队工作，未绑定现场仍是创建账号的个人空间；共享 Project 不等于共享所有 Provider 会话。

## 完成标准

- 普通用户无需管理 Team 就能开始工作。
- 规划能解释为什么选择某个 Profile，并揭示能力缺口。
- 每个长期能力变更都有 draft、decision、PR/apply 和验证链路。
- Provider 不可用、权限不足或 scheduler 缺失时失败关闭。

## 下一步

- **推荐**：咨询只读完成后回到原 [Project 工作规划](07-plan-and-track-work.md)，用最小 Profile 组合继续同一计划。
- Draft 已应用后，用一个新 Session 和目标 Role 复核变化，再回到[“今天”](06-daily-loop.md)。
- Provider、scheduler 或权限不成立时进入[诊断与恢复](13-recovery.md)，不通过前端假状态绕过。
