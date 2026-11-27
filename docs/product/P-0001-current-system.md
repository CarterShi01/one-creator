---
id: P-0001
title: "One Creator 当前系统：定位、能力与边界"
status: accepted
date: "2026-11-12"
need: "超级个体需要一个共享上下文空间，在人、Agent 和机器之间连续组织主题材料、可复用方法与行动，不过载也不混淆权限。"
outcome: "Project、Team、Work 独立可用并按需组合，更换 Agent 或拆分工作不丢失业务身份与完成证据。"
owner: founder
personas: [超级个体, 被授权协作者, 私有实例所有者]
success_metrics:
  - "项目材料和工作终态刷新后仍可从所属资源找到。"
  - "自动 Task 有明确持有者、有效租约、人的控制与完成证据。"
  - "未接入、未授权、未送达与未完成不会被呈现为成功。"
  - "更换执行 Agent 不要求迁走 OC Project、Task DAG 和长期材料。"
tags: [current-system, context, project, team, work, agent]
---

# One Creator 当前系统

## 1. 问题与用户价值

超级个体同时管理个人成长、日常事务、知识和业务项目，工作发生在多个 Agent、机器与会话里。难点不是
缺少一个会执行工具的 Agent，而是意图、材料、权限、工作状态和交付证据分散，切换接收者时不断丢失上下文。

OC 是**超级个体的共享上下文空间**：Project 组织主题与材料，Team 积累职责与方法，Work 推进可接力的具体事项。
三者可以单用，不是必须先配齐的三张配置表；需要联合使用时，以稳定引用、精确版本和当前授权按需组合。
面向人减少需要判断的信息；面向 Agent 只给出当前意图真正需要、预算内且足够保真的上下文。
共享不等于默认公开，不意味着接管完整聊天或本机现场。创业和一人公司只是输入场景，不是唯一服务对象。

## 2. 当前读者与场景

| 用户 | 现在用 OC 完成什么 | 不必交给 OC 什么 |
|---|---|---|
| 超级个体 | 组织项目与材料、规划工作、判断阻塞、回答问题、审阅结果 | 模型选择、全部聊天、供应商工具凭据 |
| 被授权协作者 | 在授予的实例/项目范围内查看、协作或以 Agent 操作资源 | 其它成员的私有实例或未经授权的目录 |
| 私有实例所有者 | 获得实例、管理访问、检查连接与数据、备份恢复 | 把私有业务数据交给官方托管 |

协作能力由当前身份与资源权限决定，不承诺所有安装物或账号默认拥有全部管理入口。

## 3. 产品结构与统一名词

| 名词 | 产品含义 |
|---|---|
| OC 实例 | 用户自己的业务事实与数据运行边界；本机或私有服务器均是实例，不是两个产品 |
| Account | 访问身份与凭据；官方账户和私有实例的授权不是同一个数据保管边界 |
| Project | 组织主题、材料与决策的上下文目录；子主题仍是递归 Project，普通材料子目录不自动升级；不强制先有目标、仓库或固定文种 |
| Work / Task | Work 组织可接力事项；只有一种 Task，Root 是稳定事项身份与最终集成责任，成员归属和前置依赖分开 |
| Task Lease | Agent 领取 Task 后的有期限执行权；不是 OC 托管的进程 |
| Agent / Hand | 用户实际使用的外部执行者；Hand 强调执行角色，不代表另一类 OC 内置运行时 |
| Workspace | Agent 侧执行目录与现场；由 Agent 自己决定和管理，OC 不登记目录，也不接管现场 |
| Team / Profile / Role | Team 积累可复用职责与方法；通用 Role/Skill 不必绑定执行器，Profile 只是其中可分配的子集，不是在线 Agent 或账号池 |
| Task Context / 长期材料 | 前者是工作的上下文与证据，后者是 Project 内受治理的可复用材料；完成 Task 不等于自动取得长期信任 |
| Storage | OC 数据的物理保管、备份与恢复边界，不包含所有外部 Agent 私有状态 |

技术定义和精确标识在 [Design 词表](../design/glossary.md)及 owner 章节中维护；界面步骤使用 Handbook
所列可见入口，不把代码目录名当用户必须理解的产品。

## 4. 当前能力、用户旅程与实现合同

下面是跨层能力清单的唯一详细维护处。每项都带当前条件；没有满足前提就不视为用户已得到该能力。

<!-- CAPABILITY-MAP:START -->
| 能力与价值 | 当前可用边界 | 用户旅程 | 实现合同 |
|---|---|---|---|
| 获得自己的 OC 实例 | 安装形态、平台与通道决定能否取得可运行产物；连接服务器不等于获得一台执行 Agent | [开始使用](../handbook/00-start-here.md)、[连接与机器](../handbook/02-connect-machine.md) | [实例部署](../design/50-delivery/instance-deployment.md)、[交付门](../design/50-delivery/delivery.md) |
| 受授权地访问与协作 | 登录、成员/资源授权、Agent 授权分别生效；Agent 只经 OAuth 接入，可单独断开或改名；退出登录让这次会话令牌立即失效；知道地址不等于有权限 | [账号](../handbook/01-account.md)、[所有者管理](../handbook/14-owner-administration.md) | [身份与协作模块](../design/20-modules/collaboration.md)、[授权边界](../design/10-application/security.md) |
| 组织 Project 与可复用上下文 | 项目与类型管理分开；Type 保留其业务职责规则，资料 doc_type/tags 不强制六文种或目录。单一目录树读写普通材料、空目录与附件，经 owner 移动、回收、恢复，来源与本地认可分开 | [方向](../handbook/03-direction.md)、[Project](../handbook/04-project.md) | [项目模型](../design/20-modules/portfolio.md)、[资料合同](../design/20-modules/knowledge.md) |
| 规划和跟踪工作 | 可先只记标题再准备开工，Project/Team 可选；稳定事项拆分不换 ID，共享前置不吞并归属。状态词一套，整体进展为只读投影；自动完成仍受租约和证据约束 | [计划与跟踪](../handbook/07-plan-and-track-work.md)、[选择工作方式](../handbook/05-choose-a-work-mode.md) | [Work](../design/20-modules/work.md) |
| 精选共享依据并接力 | 先候选后精选，最多固定 32 个资料/方法引用与版本，按字节预算读取；必需缺口显式阻断，不全量拼接或静默拿最新版。完成、留下成果、本地认可、分享分别确认 | [交互工作](../handbook/08-interactive-work.md)、[资料](../handbook/11-information-and-knowledge.md) | [共享上下文](../design/10-application/context.md)、[两阶段规划](../design/20-modules/work-planning-two-stage-disclosure.md) |
| 在自己的 Agent 中使用 OC | 外部 Agent 接入 Runtime MCP，按身份获得能力；会话、模型和工具由 Agent 自管 | [交互工作](../handbook/08-interactive-work.md) | [MCP](../design/30-interfaces/mcp.md)、[Agent 接入边界](../design/40-runtime/agent-adapters.md) |
| 从页面把一件事交给 Agent | Agent按钮复制一句话，由你交给自己的Agent；已授权目标内的可恢复修改不逐文件逐版本索批，事后查实际报告。扩大范围、不可逆影响及owner明确门另确认；页面直做动作同表登记 | [交互工作](../handbook/08-interactive-work.md) | [能力声明](../design/10-application/capabilities.md)、[HTTP](../design/30-interfaces/http.md)、[Cockpit](../design/30-interfaces/cockpit.md) |
| 让 Agent 领取并交付 Task | 必须有符合资格、主动连接的 Agent；OC App 不代为启动；停止意图不等于强杀 | [自动工作](../handbook/09-automatic-work.md) | [租约与控制 API](../design/30-interfaces/task-automation-api.md)、[租约运行机制](../design/40-runtime/task-automation-runtime.md) |
| 查看 Agent 与自动化事实 | 注册、观测和外部自动化记录可供判断；声明不是实时验证，记录不是 OC App 运行的 cron | [Agent 与自动化](../handbook/10-agent-and-automation.md) | [运行时边界](../design/40-runtime/runtime.md)、[集成边界](../design/40-runtime/integrations.md) |
| 处理信息并保留知识 | 信息入口与外部处理器需接入和授权，OC 自己不调用模型做抽取；工作证据需显式治理才成为长期材料；Agent 会话只保存概括与提炼结果，归档方案经你批准才写入 | [信息与知识](../handbook/11-information-and-knowledge.md) | [Information](../design/20-modules/information.md)、[知识与材料](../design/20-modules/knowledge.md) |
| 组织可复用 Team 能力 | 我的团队与专家市场分开；通用职责可无 Hand，方法可直接借用或固定为工作依据，只有 Profile 可分配执行。能力变更保留 typed draft 与精确原生事务；新包版本明确，不导入凭据、不自动执行方法 | [Team](../handbook/12-team.md) | [协作模块](../design/20-modules/collaboration.md)、[规划披露](../design/20-modules/work-planning-two-stage-disclosure.md) |
| 在用户间分享Project和Team | 用户中心的收发件箱独立于Agent工作消息；私有草稿/附件副本用CAS编辑，人类复核后Send。需已认领实例及已启用的官方分享服务；当前仅安全匹配绑定账号，不冒充其他实例成员 | [账号](../handbook/01-account.md)、[Project](../handbook/04-project.md)、[Team](../handbook/12-team.md) | [身份与分享](../design/20-modules/collaboration.md) |
| 查看一次目标的实际改动 | 持久Operation默认聚合报告，可展开文件/资源及有界diff；底层版本与实时刷新保留，无额外改动审批；跨Agent调用显式携带Operation，不按会话或时间猜测 | [交互工作](../handbook/08-interactive-work.md) | [Cockpit](../design/30-interfaces/cockpit.md)、[Storage](../design/60-data/storage.md) |
| 部署到自己的云机器 | 官网向导明确host、安全安装、可达、claim及客户端连接；仍用签名native运行时。准备状态是用户自查，不伪装官网已实测目标机；云商网络/TLS另验 | [私有云](../handbook/16-private-cloud.md) | [实例部署](../design/50-delivery/instance-deployment.md) |
| 保管数据与恢复现场 | 恢复范围以 OC 自有状态、文件和实际备份为准；外部仓库、凭据与 Agent 状态需独立恢复 | [恢复](../handbook/13-recovery.md)、[所有者管理](../handbook/14-owner-administration.md) | [数据权威](../design/60-data/authorities.md)、[Storage](../design/60-data/storage.md) |
<!-- CAPABILITY-MAP:END -->

## 5. 能力事实不能混用

| 状态 | 什么足以支持这个结论 | 不能由它推出什么 |
|---|---|---|
| 已实现 | 当前装配的代码、公开 API、schema、测试覆盖相应合同 | 已经打包或已在线运行 |
| 已进入交付物 | 当前 bundle/source manifest、前端构建集合、安装器与 workflow 包含它 | 某个发布主机当前已经开放下载 |
| 用户当前可用 | 对应通道有可用产物，且平台、身份、权限、配置与外部依赖均满足 | 任意用户、平台和 Agent 都已验收 |
| 不支持或受门禁限制 | 当前入口、校验或平台门明确拒绝，或缺少必要前提 | 可以把候选实现写成无条件产品承诺 |

业务界面和 `/v1`、Runtime MCP、独立 Architecture MCP、原生部署与桌面管理都有源码与合同依据；
它们的交付范围和发布条件并不相同。精确的当前平台矩阵由
[交付设计](../design/50-delivery/delivery.md)维护；用户安装路径由
[开始使用](../handbook/00-start-here.md)维护。本说明不以 tag、版本说明或测试清单证明远端当前可下载，
也不把隔离合同测试称为线上全量验收。

当前交付条件还需要分别阅读：

- **默认实例**：原生业务服务与界面是一条交付链；只有安装成功、身份和资源权限有效，才有实际用户能力。
- **Windows 桌面**：当前活跃平台是 Windows 预览；下载描述不等于签名候选已经发布，更不等于已验证远端文件可下载。
- **macOS**：发行通道冻结，不作为当前用户可取得安装器的承诺。
- **Linux 私有云**：原生安装、签名与更新链有实现；官网是否提供安装选项还受实际 publication 门控制。
- **官方 Sharing**：在既有官方身份进程中显式启用，需独立密钥和存储预算；未配置时私有草稿仍可编辑，
  不把关闭/离线显示为发送成功。TLS与服务端加密不等于E2EE；撤回/到期不能召回已收到的副本。
- **Architecture MCP**：有独立结构服务实现，但不是默认原生实例交付的可运行服务；普通用户安装不能推出它可达。
- **OC Autopilot**：独立、可选的 Agent 侧执行伴随工具，可驱动本机会话与本机 schedules；不在默认原生服务/
  桌面附送能力中，不能以其源码存在承诺当前公开安装与真人验收。「自动驾驶」还需要受支持的 Agent 机器、
  独立 worker 和完整授权；在 Windows 客户端创建等待不代表该机器已具备 worker。

具体版本、产物描述和服务集合只在[交付设计](../design/50-delivery/delivery.md)详细维护。
当前官网是私有预览准入入口，不能承诺匿名获得安装物。公开可读的安装脚本并不证明其引用的描述、签名和
二进制可获取；授权后的实际下载与安装仍需对应现场证明。

## 6. 明确不做什么

- OC App 不作为另一个 Agent Runtime、模型网关或通用 MCP 托管平台；不替 Agent 运行推理和工具。
- OC App 不安装或托管用户所有 Agent 会话，不保管各 Agent 的供应商 MCP/Connector 凭据。
- OC App 不因为用户创建 automatic Task 就自行启动 Agent；工作要由符合资格的 Agent 主动领取。
- OC App 不承诺操作系统级强制停止外部进程；人的控制与 Agent 后续读取/响应是不同事实。独立本机驱动器
  对自己管理的会话有自身停止机制，不改变服务端回执的含义。
- OC App 不把 Agent 自动化记录变成服务端调度器，不运行外部 Agent 的 cron；独立 Autopilot 的本机 schedules
  属于它自己的执行环境，见[运行时边界](../design/40-runtime/runtime.md)。
- 不以声明、观测或缓存替代业务权威；未知、过期、未送达与失败必须可区分。
- 不默认把 Task Context 提升为长期知识，不把官方账户服务等同于用户数据托管。
- 不承诺一个 OC 备份可以完整还原所有外部目录、Git 仓库、工具账号与 Agent 运行现场。

## 7. 成功标准与用户故事

当前成功标准是可观察闭环，不是未测量的效率百分比：

1. **作为项目所有者**，我能组织项目和材料；重新打开后仍能从同一项目找到它们，权限不足时明确拒绝。
2. **作为工作规划者**，我能看清 Task 依赖和阻塞，Root 汇总验收，不需要在第二套看板中维护同一状态。
3. **作为 Agent 使用者**，我能把已有工作交给自己的 Agent；OC 上的持有者、问答、进度与最终证据可追踪。
4. **作为决策者**，我能分清等待回答、暂停、停止意图、租约失效和已完成，不被“请求已保存”误导为执行已结束。
5. **作为长期使用者**，我能更换 Agent 而保有 OC 的 Project、工作事实和长期材料；外部私有状态另按其 owner 恢复。
6. **作为实例所有者**，我知道数据在哪里、备份覆盖什么，以及失败后先检查身份、连接、权限还是外部执行者。

每条故事的操作与完成标准在上表旅程，内部不变量在对应 Design；三者不能各自定义一套“完成”。

## 8. 当前依赖与验证边界

实例可用依赖实际安装和健康状态；身份、网络、目录授权、外部信息渠道、Agent 在线与执行能力都可能成为
前置。外部服务未接入时保留清楚的空态和恢复路径，不提供成功形状的替代结果。

当前系统说明以仓库装配和交付合同为依据；真实发布主机、用户账户、指定服务器和指定 Agent 的现场结果
只能由对应实际验证证明。[验证设计](../design/80-verification/verification.md)定义不同证据能支持什么；
[文档维护合同](../design/80-verification/documentation.md)定义系统变化时怎样同步这四层。
