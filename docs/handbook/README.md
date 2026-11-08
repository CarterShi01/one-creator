---
title: OC Handbook
status: normative
audience: user
last_reviewed: 2026-11-07
---

# OC Handbook

这是 OC 唯一的用户使用手册，也是 Cockpit Next、Agent 接入和自动执行体验的产品合同。用户文档按真实使用顺序维护；`docs/design/` 解释系统设计，ADR 记录裁决，runbook 服务运维人员，都不能替代这里的用户旅程。

## 先记住一句话

**进入一个 Project，说清想完成什么，再选择“先问清楚”“现场做”或“自动做”。**

```text
获得账号 → 接入一个 Agent（MCP）→ 按需授权通知或受管机器 → 打开 Project
                                                          ↓
                                          先问清楚 / 现场做 / 自动做
                                                          ↓
                                          验收结果 → 沉淀项目知识 → 继续下一步
```

## 按顺序阅读

| 顺序 | 文档 | 读完能完成什么 |
| ---: | --- | --- |
| 0 | [从这里开始](00-start-here.md) | 用 30 分钟完成首个可工作的闭环 |
| 1 | [账号、激活与登录恢复](01-account.md) | 建立身份，安全恢复或退出会话 |
| 2 | [接入 Agent 和机器](02-connect-machine.md) | 用同一句引导语连接 MCP，并按需启用通知或受管 Session |
| 3 | [方向：Project 层级、Tag 与 Resource](03-direction.md) | 用同一棵 Project 树表达方向和约束；普通新成员可跳过 |
| 4 | [打开、创建或接管 Project](04-project.md) | 建立 Project 身份并关联真实仓库目录 |
| 5 | [选择正确的使用方式](05-choose-a-work-mode.md) | 在“先问清楚、现场做、自动做”之间选择 |
| 6 | [每天从“今天”开始](06-daily-loop.md) | 处理需要自己决定的事项并恢复上次现场 |
| 7 | [从一句意图到可验收工作](07-plan-and-track-work.md) | 直接完成小事，或创建 Task / DAG |
| 8 | [使用交互式 Agent](08-interactive-work.md) | 在本机 Agent 或 Cockpit 执行现场持续开发 |
| 9 | [让 OC 自动执行](09-automatic-work.md) | 配置一次项目运行路线并处理 HITL |
| 10 | [使用外部 Agent 与自动化](10-agent-and-automation.md) | 连接可替换 Agent、处理批准和管理自动化 |
| 11 | [信息、Project Resource 与 Notebook](11-information-and-knowledge.md) | 把项目材料放入统一目录，并保留独立 Notebook |
| 12 | [团队能力与治理](12-team.md) | 咨询角色、审核能力草案并持续改进团队 |
| 13 | [诊断、恢复与安全退出](13-recovery.md) | 判断故障层次并安全恢复工作 |
| 14 | [Owner：成员、权限与凭据](14-owner-administration.md) | 邀请成员、配置权限和撤销访问 |
| 15 | [速查表与术语](15-reference.md) | 快速找到页面、命令、状态和权威来源 |

## 三条入口，同一套事实

| 你在哪里 | 最适合 | 入口 |
| --- | --- | --- |
| Cockpit Next | 查看全局状态、做选择、审核结果、进入现场 | `https://oc.enjoyapier.cloud/` |
| 已连接的 Agent | 讨论、读取和回写 OC；受管代码 Agent 还可在真实仓库执行 | 直接用自然语言；高级用户可用命令速查 |
| 外部程序或机器人 | 受限地调用 OC 能力 | “系统 → 接入与权限 → 程序访问”签发独立凭据 |

三种入口共享同一个账号范围和 OC App 业务规则。浏览器缓存、Agent 聊天记录、运行日志和本地文件都不能成为第二份 Project、Task 或权限事实。

当前产品面向一个小型、互信的单组织团队。Project 是方向、工作和长期材料的共同归属；成员只看到当前账号获授权的 Project，以及其中的 Task、Resource 和团队工作现场。能力权限决定能否使用 Assistant、Automation、Runtime 等高风险能力；账号秘密、个人 Schedule、Notebook 权限和尚未绑定团队 Task 的 Session 仍按各自 authority 隔离。`private/public` 描述 Project 是否允许向组织外出境，不代替组织内授权。

## 文档约定

- “完成标准”是用户可以观察和复核的结果，不是接口返回成功。
- 每次写入都必须能在刷新、重登或新 Session 后恢复。
- 页面中出现“未知”“不可达”“尚未确认”时，按原样处理；OC 不把缺失信息显示成正常。
- 主流程不要求复制密码、token 或内部 ID。一次性秘密只在签发当下显示一次。
- 每个旅程章节末尾都给出一个推荐下一步和少量条件分支；沿链接继续，不需要返回模块菜单自行拼接流程。
- 产品内唯一网页手册是 `https://oc.enjoyapier.cloud/handbook/`；它在发布时由本目录生成，不单独维护网页正文，也不跳转到第二个前端域名。
- 文中的理想流程是产品目标。当前实现与目标的差距及体验 review 路径见 [产品差距与 Review](90-product-review.md)。
