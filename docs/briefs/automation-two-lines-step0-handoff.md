# 自动化两条线 · 第 0 步交接（给测试部署机上的 Codex）

> **已并入 [实现交接](automation-two-lines-handoff.md) 第四节，以那份为准。** 本文保留作背景。
> 真实 Agent 的测试只用专门的测试账号，绝不用个人账号（创始人 2026-11-25）。

Date: 2026-11-24

设计：[概要](automation-two-lines-design.md)、[详细设计](automation-two-lines-detailed-design.md)。
调研依据：[调研报告](../research/agent-control-tools-2026-11-24/report.md) 与 `docs/research/agent-control-tools-2026-11-24/notes/`。

## 1. 这一步要回答什么

设计已确认，但它的每一条都只来自读代码和读文档，没有在真实 Agent 上运行过。
实现开始之前，需要在有真实 Agent、真实登录的机器上回答两组问题：

- **A 组（托管）**：能不能用 ACP（Agent Client Protocol，agentclientprotocol.com）在 Windows 上启动并驾驶
  Claude Code、Codex 和至少一个原生支持 ACP 的 Agent，完成一个真实任务。
- **B 组（中控）**：OpenClaw 和 Hermes 能不能按现有流程接入当前的 OC、当上中控、每 5 分钟回来一次。

这一步**只做验证和记录，不改产品代码**。产出是一份报告（第 6 节），实现的人照它填设计稿里所有标了
"待第 0 步"的地方。

## 2. 约束

- 不修改 `oc_app/`、`frontend/`、`autopilot/`、`distribution/` 下的任何文件。探测脚本放在 `tools/spikes/acp/`。
- 协议细节以官方文档和官方 `schema.json` 为准，不要以设计稿或本文里的描述为准；两者不一致时记下来。
- GitHub Actions 额度紧张：提交信息带 `[skip ci]`，不要为了验证去触发 CI。推送前先 fetch。
- 报告里不写任何凭据、令牌、账号邮箱、本机绝对路径里的用户名。
- 遇到需要付费、需要改账号设置、或会影响真实数据的操作，停下来记录，不要自行决定。

## 3. 环境

| 项 | 要求 |
|---|---|
| 系统 | Windows 为主（必做）；有 Mac 就再做一遍 A1–A4；Linux 可选 |
| OC | 测试部署的 OC，当前 master；能在浏览器登录 |
| Agent | Claude Code、Codex 已安装并用订阅登录；再装一个原生支持 ACP 的（建议 OpenCode 或 Gemini CLI） |
| 中控候选 | OpenClaw、Hermes，各一个能长期运行的实例 |
| 运行时 | Python 3.12（探测脚本只用标准库）；Node（记录版本，适配器可能需要） |

开始前记录每样东西的版本号和安装方式。

## 4. A 组：用 ACP 驾驶 Agent

### A1 写探测脚本

`tools/spikes/acp/probe.py`，只用标准库：启动一条命令作为子进程，在它的 stdin/stdout 上讲 ACP v1
（按行分隔的 JSON-RPC 2.0），把双向的每条消息连同时间戳写进一个 `.jsonl`，并打印一份摘要。

它要能做：

1. `initialize`：声明协议版本 1，客户端能力里**不提供**文件系统和终端。记录返回的
   `agentCapabilities`（尤其是是否支持载入会话、是否支持 HTTP 形式的 MCP）、`authMethods`、Agent 名称与版本。
2. `session/new`：`cwd` 指向一个临时的 git 仓库；`mcpServers` 里放一个 HTTP 形式的 MCP 服务器并带一个请求头
   （A5 之前可以用任意可达的测试 MCP 服务器）。
3. `session/prompt`：发一条提示，收完所有 `session/update` 直到这一轮结束，记录结束原因。
4. 收到 `session/request_permission` 时，按命令行参数选择：自动允许、自动拒绝、或停下等人输入。
   完整记录请求里的工具调用种类、标题和选项。
5. `session/cancel`；以及在新进程里 `session/load` 接回刚才的会话（Agent 支持时）。
6. 遇到 `auth_required` 时不要尝试登录，记录错误与 `authMethods` 后退出。

方法名、字段名、能力名一律从官方文档和 `schema.json` 取。把用到的 `schema.json` 版本存进同一目录。

### A2 逐个 Agent 跑

每个 Agent 跑同一组三个提示：
(a) "列出这个目录里的文件并说出有几个"；(b) "新建 hello.txt，内容是今天的日期"；(c) "运行 `git status` 并告诉我结果"。

必做：Claude Code（经 `claude-agent-acp` 适配器）、Codex（经 `codex-acp` 适配器）、一个原生 ACP 的 Agent。
选做：Cursor、Copilot CLI、Qwen Code、Kimi、Goose、Kiro 里手头有的。

每个 Agent 记录一行（报告里的表 1）：

| 要记录的 | 说明 |
|---|---|
| 启动命令 | Windows / Mac / Linux 各自能用的确切命令与参数 |
| 怎么装的 | 适配器是 npm 包、二进制还是别的；是否需要 Node，最低版本；体积 |
| 登录 | 没做任何额外操作时是否直接沿用了 CLI 已有的登录；`authMethods` 的内容 |
| 能力 | 载入会话、HTTP 形式 MCP、是否能带请求头；一个进程能否开多个会话 |
| 无客户端文件系统 | 不提供文件系统和终端能力时，三个提示是否都能完成 |
| 权限请求 | (b)(c) 是否触发；工具调用种类的取值（读、改、执行等）；选项的种类与文案；不回答时是否一直阻塞 |
| 结束与取消 | 一轮结束的原因值；取消后多久停下；直接杀进程后有没有残留子进程 |
| 接回会话 | `session/load` 是否成功，是否重放历史 |
| Windows 的坑 | `.cmd` 垫片能否直接启动、要不要经 `cmd /c`；路径、换行、编码问题 |
| 耗时 | 从启动到第一条更新的秒数 |

### A3 Claude 订阅的计费与条款（最重要的一条）

来源互相矛盾：有报道说 2026 年 2 月起订阅令牌只限 Claude Code 和 Claude.ai 使用；T3 Code 与 Paseo 则说走
Agent SDK 计入正常套餐。要查清：

1. 读 Anthropic 当前的官方说明（记录链接与日期）：订阅登录能否用于 Claude Agent SDK / 第三方 ACP 客户端。
2. 用订阅登录跑 A2，观察：是否被拒、是否要求 API key、用量记在套餐额度还是额外用量。
3. 给出结论：`可以用订阅` / `只能用 API key` / `条款不允许` / `不确定`，并附证据。

同样看一眼 Codex：`codex-acp` 是否沿用 ChatGPT 登录；Codex app-server 文档里关于认证"不允许用于商业或托管服务"
那句话的原文和适用范围，原样摘录。

### A4 把 OC 传进会话

用测试 OC 的 `/mcp` 作为 `session/new` 里的 MCP 服务器，带一个托管凭据的 `Authorization` 头
（凭据从测试 OC 现有的托管登记流程取得，不要写进报告）。让 Agent 列出它能看到的 OC 工具。

记录：哪些 Agent 直接可用；哪些不支持 HTTP 形式或不带请求头。对后者，试一个 stdio 形式的转发
（任何现成的 stdio↔HTTP MCP 转发工具即可）是否可行。

### A5 端到端：一个真实的托管任务（选做，强烈建议）

在测试 OC 建一个小的托管任务。不经现有托管组件，直接用探测脚本开一个 ACP 会话，
把 `autopilot/oc_autopilot/prompts.py` 的首条消息内容（含租约令牌）发给 Agent，看它能否自己
`report-progress`、发布证据、`submit-task`。Claude Code 和 Codex 各一次。

### A6 适配器用应用自带的 Node 运行

在装了 OC 桌面客户端的机器上，试着用客户端自带的运行时（`ELECTRON_RUN_AS_NODE=1` 加客户端可执行文件）
启动 `claude-agent-acp` 与 `codex-acp` 的入口。记录能否运行、客户端的 Node 版本是否够。

这一条决定一个硬要求能否成立：托管的全部能力必须打包在客户端安装包里，用户机器上不需要预装 Node 或 Python，
点「开启托管」时不下载任何东西（详细设计 2.6）。所以还要记录：

- 两个适配器各自的形态（纯 JS、带原生模块、还是独立二进制）、解包后的体积、许可证。
- 适配器是否自带或依赖用户已装的 Agent 可执行文件（例如是否内含一份 Claude Code，还是调用 PATH 里的）。
- 它们运行时是否会联网下载东西（首次运行拉依赖、自动更新等）；有的话能否关掉。
- 带原生模块时，Windows x64、macOS arm64、Linux x64/arm64 各自是否有预编译产物。

### A7 一个疑似缺陷

现有托管驱动器登记电脑时仍传 `detail` 参数（`autopilot/oc_autopilot/oc.py:230`），而
`work/claim/register-agent` 已不接受它（`oc_app/capabilities/work/claim.py:17-26`）。
在 Linux 上用当前版本开启一次托管，看这台电脑是否出现在「托管中的电脑」里，记录组件日志里的相关一行。

## 5. B 组：OpenClaw 与 Hermes 当中控

对两个 Agent 各做一遍，全程计数用户的动作（每次复制、粘贴、点击、同意各算一次）。

### B1 接入

到 OC 的 Agent 页复制通用的那句话，粘贴给它。记录：

- 它能否只凭这句话自己加上 MCP 服务器并发起登录；不能的话，实际需要的确切命令或配置。
- 传输：是否要显式写 streamable-http（据文档 OpenClaw 的裸地址默认按 SSE 连）。
- OAuth：它用的是客户端元数据文档、动态注册还是别的；OC 当前的 OAuth 服务端是否都接得住；
  Agent 跑在远程主机上时回调怎么完成。失败时记录 OC 返回的错误。
- 同意页上显示的客户端名称（原样记下，目录要靠它预选 Agent 种类）。
- 它是否调用了 `work/claim/register-agent`。

### B2 设为中控并让它定时回来

在「自动化 › 中控」设它为中控，把值守那句话给它。然后让它建一个每 5 分钟运行一次的定时，内容是
"用 OC 的 automation/router 签到并处理收件箱"。记录：

- 建这个定时在它那边的**确切说法或命令**（这会原样进入产品的那句话）。
- 它允许的最短间隔；每次运行是否消耗模型调用，大约多少。
- 让它连续跑 2 小时，导出签到时间，算出实际间隔的中位数和最大值。
- 中途重启它一次，定时是否还在。

### B3 三个回路

1. 派活：对它说一件要做的事，看它是否用 `open-work` 建任务并带上你的原话。
2. 转达：让一个任务用 `ask-human` 提问，看它是否把问题转给你、并用 `relay-answer` 带原话送回答案。
3. 回报：任务完成后，它是否告诉你；它说的话是否符合说明书里"怎么跟我说话"。

### B4 权限上限

设为中控后，让它尝试打开一个项目、读一个文件、调用 `work/claim/next-task`。三样都应被拒；记录返回的原文。

### B5 唤醒（选做）

各自的入站唤醒接口（OpenClaw 的 hooks、Hermes 的 webhooks）默认是否关闭、开启要改什么、
从测试 OC 所在的机器能否打到它。只记录，不接进 OC。

### B6 顺带确认

Muse、Grok Bot、WorkBuddy 手头有哪个就试哪个：能否添加自定义的远程 MCP 服务器、能否建周期性的任务。
一句话结论加证据即可。

## 6. 产出

一份报告 `docs/briefs/automation-two-lines-step0-report.md`，结构固定：

1. **环境**：系统、各 Agent 与适配器的版本。
2. **表 1：托管 Agent 事实表**（A2 的每一行）。
3. **表 2：目录条目草稿**：按详细设计 2.1 的字段，为每个验证过的 Agent 写出可以直接用的
   `hosting.launch`、`detect`、`install_hint`、`login_hint`；为 OpenClaw、Hermes 写出 `connect` 与
   `resident.schedule_recipe`。
4. **A3 的结论与证据**。
5. **B 组**：每个 Agent 的动作计数、每一步的结果、2 小时的签到间隔数据。
6. **与设计稿不一致的地方**：逐条列出"设计稿写的 / 实际是 / 建议怎么改"。
7. **没做成的事和原因**。

探测脚本、`.jsonl` 记录（先检查并去掉凭据）和 `schema.json` 快照放在 `tools/spikes/acp/`，一并提交。

## 7. 结果怎么影响设计

| 发现 | 后果 |
|---|---|
| 三个必做 Agent 在 Windows 上都跑通 | 按详细设计实现，引擎用 ACP |
| Claude 不能用订阅走适配器 | Claude 单独换通道（无头模式或终端包装），其余不变；在报告里试一下 `claude -p` 的流式输入输出模式是否同样受限 |
| Codex 适配器不可用或条款不允许 | 同上，Codex 单独换通道 |
| 原生 ACP 的 Agent 也大面积失败 | 停下，回到引擎选型；不要开始实现 |
| 不提供客户端文件系统时 Agent 不能工作 | 引擎需要实现文件系统能力，工作量上升，在报告里估计范围 |
| 权限请求没有工具种类 | 确认档位从三档退回两档（都问 / 都不问） |
| Agent 不接受 HTTP 形式 MCP | 组件带 stdio 转发器，报告里列出需要它的 Agent |
| OpenClaw 或 Hermes 做不到每 5 分钟回来 | 报告里写明它能做到的最短间隔；产品里如实显示"来得慢"，是否仍推荐由创始人定 |
| 通用那句话不够，Agent 接不上 | 报告里给出可用的说法，产品的那句话照它改 |
| A7 确认是缺陷 | 单独记一条，实现时在改名那一包里一并修 |
| 适配器不能用客户端自带的 Node 运行，或运行时必须联网下载 | "全部打包在客户端里"不成立；报告里给出可行的替代（随包带一个 Node、换成独立二进制的适配器、或该 Agent 换通道），由创始人定 |

## 8. 不在这一步做的事

写 AcpEngine、改托管组件、改任何页面、接唤醒、处理 Mac 的签名与打包。这些都在第 0 步报告之后。
