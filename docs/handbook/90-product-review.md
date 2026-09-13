# Handbook 产品差距与 Cockpit Next Review

这不是另一套用户流程，而是用 handbook 验收产品实现的工作表。handbook 正文描述最终应有的体验；本页记录当前差距、实现顺序、测试证据和 Founder 实际体验路径。

## 产品裁决

当前能力完整，但入口仍以内部模块和运行概念组织。最终体验采用四层渐进披露：

1. **今天**：需要我的决定、继续现场、当前主线；
2. **Project**：目标、Workspace、完整任务、结果和三个下一步；
3. **开始工作**：问清楚 / 现场做 / 自动做；
4. **高级与诊断**：Area/Goal、DAG、Machine/Agent/Runner、Team、Architecture、Authority receipt。

以下内容不再作为新用户前置知识：十个命令、Host/Harness/Runner 区别、Prefect/Omnigent 品牌、Project 声明的全部字段、先去工作台配置再回项目建 Task。

## 为什么这样排序

这套顺序不是对现有导航的翻译，依据是用户在每一步真正新增的能力：

1. 没有身份，任何状态都不能安全归属，所以账号先于一切；
2. 没有执行环境，代码 Project 无法形成真实闭环，所以先接机器，但此时不要求配置某个 Project；
3. Project 是方向、工作、知识和环境的共同 scope，所以在选择工作方式之前确定 Project；
4. Workspace 是 Project 与机器的唯一连接点，确认一次后应成为默认值；
5. “问清楚 / 现场做 / 自动做”是同一个意图的三种执行深度，不应是三个互不相干的产品入口；
6. Task 只在需要跨时间、恢复或交接时出现，避免把所有对话都强迫成项目管理；
7. 结果先验收、后沉淀，防止运行输出未经判断直接污染长期知识；
8. Team 与系统拓扑是能力治理和诊断面，放在主工作闭环之后渐进披露。

方向治理在索引中位于 Project 前，是因为 Owner 创建长期 Project 时应先知道它服务哪个 Area/Goal；但普通受邀成员和第一次快速闭环可以跳过，由现有 Project 带入方向。这是有意的双速路径，不是遗漏。

## 被否决的产品形态

| 方案 | 为什么否决 |
| --- | --- |
| 按后端模块编一本功能字典 | 用户仍要自己把 Account、Hands、Work、Automation、Memory 串起来，正是本轮要消除的问题 |
| 让所有人先学十个 Agent 命令 | 命令是客户端快捷方式，不是产品心智模型；换客户端还会暴露投影差异 |
| 登录后先展示完整全景 | 首屏库存不能回答“现在该做什么”，还会把 partial/unavailable 混进注意力 |
| 每次 Session 都手选 Machine/Agent/Workspace | 重复选择扩大误操作面；Project 已确认的路线应默认继承，仅在歧义时展开 |
| 把 Assistant、Workbench、Automation 当三套对象 | 同一意图会产生三份状态和三条恢复路径；三者只能是共享 Project/Task 事实的使用线路 |
| 用聊天记录保存项目进度 | transcript 属于 Provider，无法代替可查询、可验收、可跨 Session 的 Task Context |
| 自动任务允许人直接点完成 | 会绕过 findings/acceptance 和真实 Session 证据，页面绿色不再可信 |
| 把 Project 文件都放 Desk | Desk 是 principal 级未分类空间，会制造没有强制力的目录约定和错误归属 |

## 所有新流程的统一页面合同

每个步骤都必须同时提供：

- **目的**：用户为什么现在做它；
- **最少输入**：只收集当前决策真正需要的字段；
- **预览**：有后果的动作写入前展示目标、范围和不可逆部分；
- **进行中**：显示当前系统在等什么，不用无期限 spinner；
- **完成标准**：可见的对象、状态、时间和 receipt；
- **下一步**：只给 1 个推荐动作和少量替代；
- **就地恢复**：失败保留输入、位置和 identity，说明缺哪个前置条件；
- **持久验证**：刷新、重登或新 context 后再次读同一 authority。

没有“下一步”和“恢复”的成功页，只完成了接口调用，没有完成用户旅程。

## Handbook 治理

- 本目录只描述用户目标、操作、完成和恢复，不复制内部接口说明。
- 新的用户可达能力在发布前必须更新索引、对应章节、H-ID 和 Journey/Case 映射。
- 旧顶层 runbook 若仍有运维价值，改为面向 operator，并在开头指向 handbook；不得继续充当平行用户手册。
- 页面帮助深链使用稳定 handbook 章节，不链接 ADR、brief 或源码行。
- 文档示例不含真实账号、Host、Workspace、token 或 Provider 原文。
- 每次 Founder Review 后，把结果写入本页 Review 记录；正文只在产品裁决改变时修订。

## 当前能力与主要摩擦

| ID | Handbook 目标 | 当前事实 | 判断 | 修改方向 |
| --- | --- | --- | --- | --- |
| H01 | 首次登录后有连续 setup journey | 激活后直接进入通用应用壳 | gap | 增加可恢复的首次使用检查单和下一步 |
| H02 | 首个 Owner 可安全从部署引导建立 | 后端已有 CLI bootstrap，Web 无一次性首建流程 | gap | 增加 loopback/安装会话 bootstrap UI 与关闭门 |
| H03 | 机器接入后继续到 Project/Workspace | 接机页止于“查看机器与 Agent” | friction | readiness 成功后提供“选择 Project / 绑定目录”连续 CTA |
| H04 | Project 首页是一站式开始工作 | 当前项目页按 overview/intent/memory/documents/knowledge/work 分面 | friction | 增加 Start/Continue/Automate action rail 与 readiness 摘要 |
| H05 | 一次选择问清楚/现场做/自动做 | 入口分散在助理、任务创建、运行中心、执行现场 | gap | 建立统一 Start Work composer 和模式建议 |
| H06 | 机器/Workspace/Agent 只在有歧义时选择 | 运行中心要求理解多级资源和手工配置 | friction | 从 Project 预填路线，渐进展开高级配置 |
| H07 | “今天”是行动入口 | 一级导航当前名为“消息”，首页主要围绕 Signal | gap | 重命名并组合 attention/resume/focus，不加载全量库存 |
| H08 | Task → 开始工作自动带入完整 Context | 运行中心/执行现场已有 Context 参数与 binding 能力 | partial | 在 Task 详情增加单一 CTA，消除重复选择 |
| H09 | 自动配置是 Project 内三步向导 | 能力已在运行中心，页面已有三步提示 | partial | 将向导投影到 Project，并保留运行中心高级面 |
| H10 | 密码重置和设备丢失有用户闭环 | 会话 epoch、停用、凭据撤销已有；重置 UI/协议不足 | gap | 一次性 reset grant + 全会话撤销 |
| H11 | 材料落点由用途选择 | Files/Notebook/Memory/Documents/Knowledge 已有，入口分散 | friction | 在保存/沉淀时提供统一 destination chooser |
| H12 | 一个 handbook 是唯一用户帮助入口 | 用户说明散落在顶层 docs/runbooks/briefs | gap | Cockpit 帮助入口只链接本目录，旧用户文档降级为 redirect/reference |

## 实施顺序

每一批都必须形成“可见动作 → Panel/OC 传输 → Authority 终态 → 刷新恢复”证据。

### P1：首次使用与 Project 起步

- H01 首次使用检查单；
- H03 接机后的连续下一步；
- H04 Project readiness 与开始工作入口；
- H12 应用内 handbook 帮助入口。

### P2：统一开始工作

- H05 模式选择 composer；
- H08 Task 一键进入 Context 现场；
- H09 Project 内自动执行向导；
- H06 默认路线与高级披露。

### P3：日常循环与恢复

- H07 “今天”行动首页；
- H10 密码/设备恢复；
- H11 统一材料落点；
- H02 首个 Owner Web bootstrap。

## Founder Review 路径

实现批次完成后，在候选 Cockpit Next 只通过页面复做：

1. 用新邀请激活账号，确认进入 setup journey；
2. 接入一台从未注册的机器，批准设备授权，确认 readiness；
3. 从完成页直接创建/选择 Project，并在真实仓库绑定 Workspace；
4. 从 Project 首页发起同一个意图，分别检查“先问清楚”“现场完成”“自动执行”三个分支；
5. 从 Task 一键进入现场，退出、重登并恢复同一 Session；
6. 创建 automatic Task，处理一次 HITL，接管后归还，检查证据完成；
7. 回到“今天”，确认待办消失、结果与下一步出现；
8. 将一条结果分别尝试保存，确认 destination chooser 能解释为什么去 Memory/Document/Knowledge/Team draft；
9. 模拟机器离线、Provider 不可达和 CAS 冲突，确认状态与恢复动作可信；
10. 打开帮助，只能从 handbook 索引进入完整旅程。

每步记录 `符合 / 有摩擦 / 错误`，并绑定上表 H-ID 与对应 E2E Case。一次性秘密只判断出现和消失，不截图。

## 自动验证映射

| Handbook 段 | 现有 Journey | 需要新增或扩展的 Case |
| --- | --- | --- |
| 账号激活与恢复 | J01 | setup 状态跨重登；password reset |
| 接机与程序授权 | J09、J10、J11 | 接机后连续 CTA；断点恢复 |
| Project 与材料 | J02 | Project readiness；Workspace 连续绑定 |
| 规划与人工 Task | J03 | Start Work 三分支；Task 一键进入现场 |
| 自动执行 | J04、J12 | Project 内向导；默认路线少一步 |
| Resident 助理 | J05 | 对话转 Project work |
| 信息与知识 | J06、J08 | destination chooser 单写不变量 |
| Team | J07 | 从工作能力缺口到 draft 的连续路径 |
| 系统恢复 | J10 | unknown/unavailable 的就地修复与返回路径 |

运行入口保持唯一：`bash e2e/run.sh contract affected`；真实机器和模型语义再用 `full`。实现未覆盖前不得通过降低断言、mock 产品 API 或把目标流程改回现状来获得绿色。

## Review 记录

| 日期 | Revision | 范围 | 自动证据 | Founder 结论 | 遗留 H-ID |
| --- | --- | --- | --- | --- | --- |
| 待填写 | 待填写 | Handbook v1 | 待运行 | 待体验 | H01–H12 |
