<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.svg">
  <img src="docs/assets/readme/logo-light.svg" width="112" height="112" alt="ContextOctopus 标识：一只举着珊瑚色圆点的章鱼">
</picture>

# ContextOctopus

**你和 AI 一起做的事，看得清，留得住。**

你和你用的每一个 AI Agent 共用的私有上下文空间。<br>
它运行在你自己的电脑或服务器上，本身就是一个可以直接打开的普通文件夹。

[English](README.md) · **简体中文**

[开始使用](docs/handbook/00-start-here.md) ·
[使用手册](docs/handbook/README.md) ·
[产品说明](docs/product/README.md) ·
[系统设计](docs/design/README.md) ·
[决策记录](docs/adr/README.md)

![状态](https://img.shields.io/badge/%E7%8A%B6%E6%80%81-%E5%86%85%E6%B5%8B%E9%A2%84%E8%A7%88-ff6652)
![桌面](https://img.shields.io/badge/%E6%A1%8C%E9%9D%A2-Windows%20%C2%B7%20macOS-087985)
![服务器](https://img.shields.io/badge/%E6%9C%8D%E5%8A%A1%E5%99%A8-Linux%20x86__64%20%C2%B7%20ARM64-087985)
![Agent](https://img.shields.io/badge/Agent-%E4%BB%BB%E6%84%8F%20MCP%20Agent-5f6f7a)

</div>

## ContextOctopus 是什么

你的项目、任务、技能和决定，散落在 Claude Code、Codex、Copilot 以及之后出现的各种 Agent 里。
每个 Agent 各记一点，格式各不相同，会话结束就没了。

ContextOctopus（简称 OC）是它们共用的那一个地方。你能看清有什么、做到了哪一步；
每个 Agent 读到的是同一份资料，背景不用再讲第二遍；换一个 Agent，工作仍然留在你这里。

> 用 **Project** 保留背景，用 **Team** 积累做法，用 **Work** 接力推进。<br>
> 参与者换了，上下文不断；事情做完了，价值留下。

OC **不是**另一个 Agent 运行时、模型网关或编排平台。它自己没有模型，也不会自己动手。
模型、会话、工具和凭据，始终由你的 Agent 自己保管。

## 为什么需要它

|  |  |
|---|---|
| **看清你拥有什么** | 来自所有 Agent 的项目、任务、技能和决定，都在一个清楚的视图里。 |
| **资产在你自己手里** | 所有内容就是你机器上的一个普通文件夹，可以打开、导出、备份、搬家。 |
| **一份资料，每个 Agent 都能用** | 任何支持 MCP 的 Agent 都接入同一个空间，随时加入新的或换掉旧的。 |
| **决定权在你** | Agent 提出，你来决定。每次改动都有记录，可以按差异逐项查看。 |

## 三个基本概念

三者都可以单独使用，只在事情需要时才组合。

| | 保存什么 | 回答什么问题 | 它不是 |
|---|---|---|---|
| **Project 项目** | 一个主题及其子主题、资料和决定 | 这件事的背景和资料在哪里？ | 代码仓库或固定模板 |
| **Team 团队** | 可复用的职责和方法 | 我有什么本事，应该怎么做？ | 在线 Agent 或账号池 |
| **Work 工作** | 一件具体事项及其状态、交接和证据 | 这次要做什么，做到哪里了？ | 聊天会话或工作流引擎 |

<p align="center">
  <img src="docs/assets/readme/team.png" width="900" alt="团队：职责与方法，以及一条等所有者决定的提案"><br>
  <sub><b>团队</b> · 长期积累的职责与方法</sub>
</p>

<p align="center">
  <img src="docs/assets/readme/work.png" width="900" alt="工作：一个任务和它的依赖图"><br>
  <sub><b>工作</b> · 任何 Agent 都能接着做的任务</sub>
</p>

<p align="center">
  <img src="docs/assets/readme/project.png" width="900" alt="项目：主题目录、资料、改动记录和等你决定的事项"><br>
  <sub><b>项目</b> · 一个主题和它的资料、决定</sub>
</p>

## 怎么用

整个产品只有一个范式：**数据加动作**。看在 OC，做在 Agent。

1. **在 OC 里点一个动作。** OC 替你复制好一句话，例如「请按 OC 的整理流程处理项目『官网改版』。」
2. **对你的 Agent 说这句话。** Agent 通过 MCP 从 OC 读到具体步骤，改动之前先问你。
3. **结果出现在 OC 里。** 改了什么都存进你的空间，你和其他 Agent 都能看到。

较长的事项由 Agent 主动领取：带有期限的租约，过程中汇报进展，完成时附上证据。
一个任务同一时间只由一个 Agent 持有。

## 功能

- **项目即上下文目录**：可嵌套的主题、自由组织的资料与附件、类型和标签、历史与恢复。
- **由职责和方法组成的团队**：自己的专家加上专家市场；方法有版本，改动先审阅再生效。
- **可以交接的工作**：任务看板、依赖图、租约、提问与回答、暂停与停止、完成证据。
- **接入任何 MCP Agent**：一个 MCP 入口，OAuth 授权，每个 Agent 可单独改名或断开。
- **可选的自动化**：常驻的中控 Agent、定时，以及在你自己电脑上驱动 Agent 的本机托管。
- **明确的分享**：把项目或团队发给别人之前，由你亲自核对要发送的确切版本。
- **桌面、网页和手机**：桌面客户端是完整工作台；网页和手机负责进展、回答与控制。
- **数据自己管理**：导出、导入、备份、恢复和带签名的更新。

## 架构

<div align="center">
<img src="docs/assets/readme/architecture.zh.svg" width="960" alt="架构：你和你的 Agent 分散在不同的机器上，各自向你的 OC 实例发起连接；可选的自动化增加一个中控 Agent，以及一台通过 ACP 驱动本机 Agent 的托管电脑">
</div>

- **一个实例，多台机器。** 你的 Agent 分散在你工作的各个地方：笔记本、工作站、云主机。
  每一个都自己经 MCP 连到你的 OC，并用 OAuth 授权。人通过桌面客户端、浏览器或手机，经 HTTP 使用同一个实例。
- **Agent 主动来取，OC 从不推送。** Agent 读取上下文、领取任务、汇报并提交。
  OC 不调用模型，不设定时器，也不会伸手进任何 Agent 的会话。
- **可选的自动化，分两条线。** *中控 Agent* 是一个常驻的 Agent，按约定定时回来签到并处理你的消息。
  *托管*是桌面客户端里的一个组件：它向 OC 保持一条向外发起的唤醒流，领取托管任务，
  再通过 [Agent Client Protocol](https://agentclientprotocol.com)（stdio）驱动同一台电脑上已安装的 Agent。
  这是整个系统里唯一“反向操作 Agent”的地方，而且只发生在你主动开启托管的那台电脑本机上。
  需要你确认的权限问题，会作为消息回到你这里。
- **数据在你自己的机器上。** 实例把所有内容保存在一个属于你的普通文件夹里。
  官方服务只保存你的账户和套餐，不中转、不保存你的项目、对话或文件。

OC 是一个模块化单体，构建在 [Contexture](https://github.com/CarterShi01/Contexture) 之上。
Contexture 是一个声明角色、技能和工具并通过 MCP 提供给 Agent 的框架。
人和 Agent 从不同的入口进来，走的是同一套业务规则。

## 开始使用

> [!NOTE]
> OC 目前处于**内测预览**阶段。官网下载暂时需要邀请；仓库里有源码，不代表每个平台都已发布安装包。

| 部署在哪里 | 适合谁 | 从这里开始 |
|---|---|---|
| **装在这台电脑上** | 大多数人。像装普通软件一样安装。 | [从这里开始](docs/handbook/00-start-here.md) |
| **装在你自己的 Linux 服务器上** | 需要全天在线，并从手机和其他电脑访问。 | [私有云](docs/handbook/16-private-cloud.md) |
| **已经有一个 OC** | 用账号加入，再接入自己的 Agent。 | [账号](docs/handbook/01-account.md) · [连接](docs/handbook/02-connect-machine.md) |

之后三步就能用起来：**安装**、**登录并启动**、**接入第一个 Agent**。
OC 会给你一小段话，粘贴给你的 Agent，它就会自己连上。

平台现状：Windows x64 是当前活跃的桌面预览；macOS 已有构建，但发行通道暂停；
Linux 服务器运行时支持 x86-64 与 ARM64。准确的平台矩阵见[交付设计](docs/design/50-delivery/delivery.md)。

## 目录结构

| 目录 | 内容 |
|---|---|
| `oc_app/` | 应用本体：项目、团队、工作、自动化等业务模块，它们的动作，以及 HTTP 和 MCP 接口 |
| `frontend/` | 人看到的界面：共享工作区、桌面客户端，以及轻量的网页和手机视图 |
| `hosting/` | 可选的本机组件：领取托管任务，并通过 ACP 驱动 Agent |
| `hands/` | Agent 目录：每种受支持的 Agent 怎样接入 OC，托管时怎样启动 |
| `distribution/` | 把 Agent 所在的宿主接到 OC 的引导安装器，以可回滚的文件事务完成 |
| `deployment/` | 电脑或 Linux 服务器上的原生运行时：安装、更新、备份和恢复 |
| `storage/` | OC 保管数据的地方：文件、历史、导出、导入和恢复 |
| `docs/` | 产品、手册、设计和决策记录 |

## 文档

同一个系统，分层阅读：

| 层 | 入口 | 读完知道什么 |
|---|---|---|
| 全景 | 本页 | 它是什么、边界在哪里、怎样获得 |
| 产品 | [docs/product](docs/product/README.md) | 为谁服务、现在能做什么、不做什么 |
| 使用 | [docs/handbook](docs/handbook/README.md) | 怎样完成每一段旅程，失败后怎样恢复 |
| 实现 | [docs/design](docs/design/README.md) | 模块、HTTP 与 MCP 合同、数据、运行和交付 |
| 决策 | [docs/adr](docs/adr/README.md) | 系统为什么这样构建 |

## 设计理念

- **看在 OC，做在 Agent。** 复制了一句话，不会被显示成事情已经做完。
- **没有模型，不主动行动。** OC 不调用任何大模型，只有你让 Agent 去做时才会变化。
- **数据留在你这里。** 它是你掌控的机器上的一个普通文件夹；官方服务不托管你的数据。
- **状态如实呈现。** 未接入、未授权、未送达、未完成，都不会被显示成成功。
- **各自独立，按需组合。** 可以只用一个概念，也可以三个一起用，没有必须走完的向导。
- **做减法。** 一种任务、一套状态、一个标识，不另造第二套工作流引擎。

## 参与和许可

项目处于内测预览阶段，暂不接受外部代码贡献；欢迎内测用户提交问题和反馈。
许可证尚未发布，在发布之前保留所有权利。

<div align="center">
<sub>Keep the work. Change the agent.</sub>
</div>
