# 从这里开始

本章给第一次使用 OC 的人一条最短、完整、可恢复的路径。完成它以后，你拥有账号、一个已连接的 Agent 和一个 Project。需要在真实仓库工作时，再为代码 Agent 启用受管机器并关联目录。

## 你不需要先学什么

不需要先理解 Host、Harness、Runner、Prefect、Omnigent、Contexture 或 MCP。它们是系统实现和诊断概念。第一次使用只需要知道：

- **Project**：一项会持续发展的真实工作对象，例如一个代码仓库、产品或运营项目。
- **工作目录**：该 Project 在某台机器上的真实目录。
- **三个选择**：“先问清楚”“现场做”“自动做”。这是同一份意图的三种执行深度，不是三套彼此分离的产品。

## 第一次使用的六步

### 1. 激活账号

从官网或实例 Cockpit 打开“登录”，使用 Owner 预授权邮箱对应的 Google 账号或邮箱验证码完成验证。确认右上角显示的是自己的账号。不要把验证码或登录凭据发给 Agent。

完成标准：刷新页面后仍保持登录；退出后能用同一身份提供商重新进入。

### 2. 接入 Agent

打开“系统 → 接入与权限”，选择“＋ 接入 Agent”，把页面提供的一句话发给现有 Agent。Agent 会读取所选 OC 的安装合同，先连接 MCP，再按自己的产品能力停在以下一档：

- `connected`：只能由 Agent 主动访问 OC；
- `notified`：还可接收 OC 的事项提醒，但 OC 不控制它的 Session；
- `managed`：在你单独同意后，OC 才能管理声明的代码 Agent Session。

WorkBuddy、千问办公、Grok/Grok Bot 和百度搭子不会安装 Provider Host。Claude Code、Codex、Pi 和 Copilot 只有在你明确同意后台执行时才进入 `managed`；否则也只连接 MCP。需要设备批准时，在浏览器核对 OC 地址、机器和 Agent，再把一次性验证码交回发起请求的同一段对话。

完成标准：Agent 能通过 MCP 读取当前账号获准的 OC 数据，并明确报告“MCP、通知、Session 管控”三项状态。只有 `managed` 才要求“机器与 Agent”显示机器在线、Agent 可用。

### 3. 打开现有 Project 或创建一个

进入“空间 → Project”。你会看到当前账号获授权的 Project；直接打开最相关的一项。团队确实还没有对应工作范围时，可以从页面或 Agent 创建 Project。Project 可以先作为方向、计划或资料目录存在；需要真实代码现场时，再绑定当前机器上的 Workspace。

完成标准：刷新后仍能从项目列表打开同一个 Project，且能看到目标和归属。

### 4. 按需核实固定工作目录

若使用受管代码 Agent，可在仓库目录中创建 Project，并在同一步确认和登记目录。接管已有 Project 时，在已接入的机器上进入仓库目录，告诉 Agent：“把当前目录关联到 OC 的 `<project>`。”Agent 必须先展示将关联的 Project、目录和变更预览，得到确认后再写入绑定。

只处于 `connected` 或 `notified` 的办公 Agent 可以处理 Project、Task、Message 和资料，但不能把自己的桌面会话或本机目录伪装成受管 Workspace。需要真实代码现场时，另选支持 `managed` 的代码 Agent。

回到 Project 页核实首个绑定。Cockpit 开始新工作时选择 Project、本次使用的已绑定 Workspace 和 Agent；浏览器不会创建新的目录绑定。

只使用办公 Agent、暂时不需要本地仓库时可以跳过目录绑定。需要真实代码现场时，完成标准是页面同时显示 Project、机器和工作目录为“已确认”；目录中的 `.oc` 锚只负责 Project 身份，不保存账号秘密。

### 5. 完成第一件工作

在 Project 页选择“开始工作”，用一句话描述目标和验收条件。OC 先判断：

- 当前对话就能完成：直接做，不创建 Task；
- 需要跨时间或恢复：创建一个 Task；
- 有独立产物、可并行部分或交接边界：预览一个 Task DAG。

使用受管代码 Agent 时先选“现场做”。如果这次能在当前 Session 完成，选择一个 Project Workspace 后直接进入现场，不创建 Task；如果需要跨 Session 跟踪、交接或正式验收，再启用跟踪并创建一个 Task。从 Task 进入时额外带入 Task Context。

只使用 `connected/notified` 办公 Agent 时，直接在原 Agent 中打开同一 Project：小事在当前对话完成，需要恢复或交接时创建 Task。不要为了进入“现场做”而伪造 Machine 或 Workspace。

完成标准：受管 Session 能从运行中心恢复；未受管 Agent 的结果能够回写同一 Project 或唯一 Task。刷新后 OC 中的状态与材料仍存在，不依赖 Agent transcript。

### 6. 回到“今天”继续

下一次登录从“今天”进入。这里只显示：等待你决定的事项、可继续的现场和当前 Project 下一步。正常运行中的自动任务不会制造噪声。

完成标准：你能在一屏内回答“现在需要我做什么”和“上次工作从哪里继续”。

## 最短失败恢复

| 卡住的位置 | 先做什么 |
| --- | --- |
| 邮箱尚未获准或验证邮件失效 | 请 Owner 核对预授权邮箱，或从登录页重新发送验证码 |
| Agent 已连 MCP 但机器不出现 | 先核对目标是否只支持 `connected/notified`；只有明确启用 `managed` 才应出现受管机器 |
| 受管机器不出现 | 回到原 Agent 完成浏览器批准，再在“机器与 Agent”重新检查 |
| 没有收到 Agent 提醒 | 核对目标是否支持 `notified`、是否完成第二次供应商授权；OC 中的 Message 不会因此丢失 |
| Agent 显示需要登录 | 在目标机器使用 Agent 自己的官方登录方式登录 |
| 找不到工作目录 | 在目标目录重新启动一次 OC Agent，再刷新 Project 设置 |
| 现场工作开始变长 | 从原 Session 建立一个 Task 并附加现场，不复制整段对话或另开替代 Session |
| Task 有结果但没有完成 | 打开 Task 的验收区，确认每条验收证据；自动 Task 不能由人直接绕过完成门 |

## 下一步

- **推荐**：下一次登录从[“今天”](06-daily-loop.md)恢复工作，不重复首次设置。
- 仍想亲自与 Agent 协作：继续读[交互式工作](08-interactive-work.md)。
- 想把明确任务交给 OC：继续读[自动执行](09-automatic-work.md)。
- 想先讨论、整理或安排周期工作：继续读[外部 Agent 与自动化](10-agent-and-automation.md)。
- 找不到结果该放哪：读[信息、文件、记忆与知识](11-information-and-knowledge.md)。
