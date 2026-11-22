# OC 数据与动作全量盘点（代码级）

> 基线：master `37e73a45e`，2026-11-21。
>
> 来源：逐模块阅读 `oc_app/`、`frontend/`、`desktop/`、`autopilot/`、`hands/`、`integrations/` 的实现，加三份生成物（`oc_app/architecture/mcp-role-map.v2.json`、`oc_app/http_api/routes.py`、各模块建表语句）。没有运行服务或测试。
>
> 读法：频次均为按操作性质的估计，开发机没有真实使用数据。标「未核实」的格子表示没有读到足以下结论的代码。各章「发现」里的结论来自读代码；第 0.3 节列出我另行对照代码抽查过的几条。
>
> 用途：这是「数据 + 动作」模型精简和前端统一交互设计的基本盘，本身不含设计方案。

## 0. 总览

### 0.1 总量

| 层 | 数量 | 说明 |
|---|---|---|
| 数据对象 | 约 230 行 | 项目 32、工作 46、团队 33、自动化与消息 26、Agent 与托管 37、连接与身份 56；含数据库表、文件种类、凭证种类和重要派生视图 |
| 建表语句 | 92 处 | 含迁移中途的临时表和已退役的表，逐张的存废见各章 T1 |
| Runtime MCP 节点 | 440 | Role 77 / Skill 67 / Tool 296；团队占 251 |
| 引导动作（复制一句话） | 14 | 页面上实际能点到 13 个，`project/create` 从不显示 |
| HTTP 路由 | 约 260 行 | 通用路由 139（GET 64 / POST 75），其余在账号、OAuth、消息、通知、空间、查询等专用控制器 |
| 内部自动过程 | 约 120 行 | 多数是读取时计算、迁移和启动检查；OC 进程内按时钟运行的只有 Work 派发清扫线程（默认 300 秒）等少数几个 |
| 前端视图 | 152 | 项目 15、工作 13、团队 20、Agent 9、自动化 17、系统 23、外壳 20、客户端连接 17、网页与手机专有 18 |
| 前端交互控件 | 673 行 | 页面手工写入 230、只读 188、导航 174、本机操作 51、复制命令 9、「交给 Agent」复制一句话约 18（另有 3 个「收起」） |

### 0.2 各模块 MCP 节点数

| 模块 | Role | Skill | 只读 Tool | 写 Tool |
|---|---|---|---|---|
| agent | 1 | 2 | 0 | 0 |
| project | 3 | 5 | 11 | 13 |
| project-intent | 1 | 0 | 6 | 7 |
| reconciliation | 1 | 0 | 3 | 5 |
| work | 9 | 9 | 21 | 27 |
| infrastructure | 2 | 0 | 3 | 0 |
| team | 49 | 47 | 75 | 80 |
| information | 1 | 0 | 2 | 4 |
| automation | 2 | 1 | 6 | 8 |
| account | 1 | 0 | 6 | 4 |
| resident | 6 | 3 | 10 | 4 |
| audit | 1 | 0 | 0 | 1 |

### 0.3 我对照代码抽查过的结论

| 结论 | 证据 |
|---|---|
| 移除托管电脑时吊销凭据的路径写错，服务器会返回 404，桌面端吞掉错误，凭据仍有效 | `frontend/workspace/src/query/agent.api.ts:25`、`frontend/client/host/main.cjs:381` 调 `/v1/account/hands/hand/<label>`；`oc_app/http_api/account.py:428-437` 把 `hand/<label>` 整体当作名称 |
| 「新建项目」引导动作从不显示 | `frontend/workspace/src/query/views/agent-actions.ts:18-22` 的过滤规则；项目页唯一的 `ModuleActions` 带了 target（`space-surface.tsx:155`） |
| 「稍后提醒」的消息仍计入待处理 | `oc_app/modules/automation/application/service.py:102` 读取时固定包含已推迟的消息 |
| 常驻上报的 Provider 默认是空列表 | `oc_app/modules/resident/adapters/configuration.py:19`、`oc_app/runtime/compose.yaml:48` |
| 自动化、系统两个 tab 的未读点没有页面会清掉 | `useSeen` 只在项目、团队、任务详情三处调用 |
| 未登记 Agent 的详情指向不存在的「成员与凭证」页 | `frontend/workspace/src/surfaces/agent/agent-connections.tsx:80` |

### 0.4 跨模块的主要事实

**动作入口**

- 三种入口并存：页面手工写入（230 个控件）、引导动作（约 18 处按钮）、Agent 直接调 Tool（296 个）。
- 引导动作点完没有回执：页面不知道 Agent 是否执行，只靠通用变更流和导航未读点间接刷新。
- 14 个引导动作全部是存、理、看，没有「取用上下文」这一类。
- MCP 与 HTTP 能力不对称：项目的删除、移动、建目录、上传只有 HTTP；项目的暂停、恢复、归档只有 MCP；工作的规划和整套领取协议只有 MCP，看板和完整依赖图只有 HTTP。

**同一份数据的多条路径**

- 项目文件有四条读路径、四个名字（Context / Resource / Document / Space file）。
- 项目决策记在四处：意图图、`adr` 类文档、`memory.md` 摘要、沉淀审核。
- 同一批任务有 9 种读法；回答问题、下指令、建任务各有 3 个入口。
- 「等我处理的」有两套读法，结果不同：页面读带归属判断的接口，引导动作 `automation/review` 读原始消息。
- 同一批 Agent 显示在五处；接入说明有三份措辞不同的副本。

**默认安装里走不通或空转的部分**

- 执行工作区：目录绑定删除后，新工作区永远停在「已观察」，连带 2 张表、3 个 Tool、8 条路由。
- 常驻上报：Provider 默认为空，23 个 MCP 节点、10 条路由、3 个页面恒为空；`agent/inventory` 的后半段做不成。
- 知识同步：同步绑定触发必然失败；排程落点已退役但表单仍会发送。
- 信息事件：处理器固定为空，8 条路由无前端调用。
- 团队：116 个 Tool 只是转发到外部 MCP 服务，未配置网关时全部不可用；例行任务依赖的 SkillOpt 被打包清单禁止；多数草案在服务器上无法通过批准。
- 浏览器推送没有密钥；OC 不唤醒任何 Agent。

**连接**

- 四套独立流程、七种凭证：桌面设备、Agent OAuth、回贴设备码、托管安装码。
- 首屏分叉两次；本地启动要过两次名称不同的浏览器确认；用命令接入的 Agent 停在「已连接 · 尚未登记」。
- 无法单独断开一个经 OAuth 接入的 Agent，只能「撤销会话」断开全部。
- 产品是单人所有，但完整的多成员体系仍在：7 张授权表、邀请与权限路由、6 个 Tool、成员页。

**残留**

- 只有建表语句、无读写的表：`project_adoption_*`、`project_member`（无写入）、`work_board`（只写不读）、团队记录的 4 种 kind、`oc_usage_*`（无读取）、`oc_inbox`（无写入）等。
- 名称冲突：「自动化」三种含义、「消息」三种含义、`resident` 四种、托管五个名字、产品名三种写法。
- 英文和内部术语在团队和系统两个 tab 最密集（Authority、CAS、Provider、Graph、Taskset）。

### 0.5 14 个引导动作

| ref | 按钮标题 | 目标 | 复制的一句话 |
|---|---|---|---|
| `agent/inventory` | 盘点 |  | 请用 OC 的 agent/inventory 盘点你自己：你会什么、连着什么、有哪些定时任务，并记到 OC。 |
| `agent/overview` | 看全部 |  | 请用 OC 的 agent/overview 告诉我现在有哪些 Agent 连着 OC、各自在做什么。 |
| `automation/review` | 审阅 |  | 请用 OC 的 automation/review 带我过一遍等我处理的事。 |
| `project/create` | 新建项目 |  | 请用 OC 的 project/create 帮我新建一个项目。 |
| `project/distill` | 提炼 | project | 请用 OC 的 project/distill，从项目「{target}」里提炼可以复用的经验。 |
| `project/merge` | 合并 | project | 请用 OC 的 project/merge 合并项目「{target}」里重复的资料。 |
| `project/organize` | 整理 | project | 请用 OC 的 project/organize 整理项目「{target}」的资料。 |
| `project/save` | 存入 | project | 请用 OC 的 project/save，把这次对话里值得留下的内容存进项目「{target}」。 |
| `team/capture` | 沉淀能力 |  | 请用 OC 的 team/capture，把这次用到的方法沉淀成团队能力。 |
| `team/consult` | 问问团队 |  | 请用 OC 的 team/consult 帮我看看这件事适合由谁来做。 |
| `work/explain` | 讲讲结果 | task | 请用 OC 的 work/explain 给我讲讲任务「{target}」的结果。 |
| `work/next` | 等我处理的 |  | 请用 OC 的 work/next 告诉我现在有哪些事在等我处理。 |
| `work/plan` | 规划 |  | 请用 OC 的 work/plan 帮我把一件事拆成任务。 |
| `work/tidy` | 整理 |  | 请用 OC 的 work/tidy 整理我的任务。 |

---

## 章节

| 文件 | 内容 |
|---|---|
| [01-project.md](01-project.md) | 项目、空间文件夹、意图图：数据对象、MCP 节点、HTTP 路由、内部过程、发现 |
| [02-work.md](02-work.md) | 工作：任务、依赖、规划、领取与租约、派发，含状态机 |
| [03-team.md](03-team.md) | 团队：声明与记录、团队运营节点、内置业务角色与外部工具绑定 |
| [04-automation-message.md](04-automation-message.md) | 自动化、消息、通知、信息事件，含消息类型表 |
| [05-agent-hosting.md](05-agent-hosting.md) | Agent 名册、常驻上报、知识同步、托管与本机过程 |
| [06-connection-identity.md](06-connection-identity.md) | 账号、授权、凭证、OAuth、四条连接路径 |
| [07-frontend-project-work-team.md](07-frontend-project-work-team.md) | 前端项目、工作、团队三个 tab 的视图和控件 |
| [08-frontend-agent-automation-system-client.md](08-frontend-agent-automation-system-client.md) | 前端 Agent、自动化、系统三个 tab、外壳、客户端连接旅程 |
| [09-appendix-skeletons.md](09-appendix-skeletons.md) | 机器生成的全量骨架：通用路由、建表语句、440 个 MCP 节点 |
| [10-skeletons-after-round1.md](10-skeletons-after-round1.md) | 第一轮之后重新生成的骨架：通用路由、迁移后的表、273 个 MCP 节点、动作登记 |
| [11-skeletons-after-round2.md](11-skeletons-after-round2.md) | 第二轮之后重新生成的骨架：78 条通用路由、迁移后的 51 张表、256 个 MCP 节点、48 个动作 |
