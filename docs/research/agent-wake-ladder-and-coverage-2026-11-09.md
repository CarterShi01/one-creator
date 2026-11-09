# 反向连接的通用解法：领任务合同 + 唤醒阶梯，及各类 Agent 覆盖结论

> ⚠️ 历史调研档：这是 2026-11-09 的调研快照与方向结论，不是现行架构权威，也未经真机验证。
> 现行接入合同以 [`../design/30-interfaces/mcp.md`](../design/30-interfaces/mcp.md) 为准；
> 本文的方向需要一份新 ADR 才成为决策。
>
> 落地设计与实施计划见 [`../briefs/agent-pull-wake-detailed-design.md`](../briefs/agent-pull-wake-detailed-design.md)
> 与 [`../briefs/agent-pull-wake-implementation-plan.md`](../briefs/agent-pull-wake-implementation-plan.md)。
>
> 接续 [`agent-connection-protocol-positioning-2026-11-09.md`](agent-connection-protocol-positioning-2026-11-09.md)
> （协议定位）与 [`oc-agent-three-tier-adapter-architecture-2026-11-07.md`](oc-agent-three-tier-adapter-architecture-2026-11-07.md)
> （三档接入）。外部事实核查于 2026-11-09，来源见文末；每条结论标了可信度。

## 结论

1. **创始人方向（2026-11-09）：彻底下掉 Omnigent。** 理由是 Host 机制太重、覆盖面窄、无法大规模商用。
   本文给出替代方案和下线前提，待 ADR 固化。
2. **反向连接改为两件事：领任务合同 + 唤醒阶梯。** OC 不进入 Agent；Agent 通过 MCP 向 OC 领任务、
   汇报、接受指令。唯一的难点是「唤醒」，按 Agent 能力从六级阶梯里选一级。
3. **目标标准是 MCP Events（SEP-3415）。** 它让 MCP 服务端主动推事件给 Agent，走已有的 MCP 连接，
   不需要在用户机器上装东西。两个方向因此踩在同一个标准上。它目前是草案，ChatGPT 已支持。
4. **覆盖面比 Host 宽得多，但控制粒度变粗。** 只要 Agent 能接自定义 MCP，至少能落到「定时心跳」或
   「人一键唤醒」。代价是不能中途打断、看不到终端和完整对话。
5. **前提是 Agent 能接自定义 MCP。** 国内几款大众聊天应用没查到这项能力，它们连正向连接都不成立，
   不在任何方案的覆盖范围内。
6. **领任务合同目前不存在。** 当前 Work 的 MCP 工具没有排他领取、续租、汇报进度；
   「只执行一次」的保证现在由自动化加 Omnigent 那条链提供。合同必须先补上，才能下线 Omnigent。
7. **体验好坏取决于唤醒级别；最大的体验风险在正向接入，不在反向。** 见「产品设计」一节。

## 为什么 Host 路线走不通

Omnigent Host 的事实（依据见协议定位文档与 `docs/design/40-runtime/agent-adapters.md`）：

| 问题 | 事实 |
|---|---|
| 只管得到「OC 开的会话」 | 用户自己敲 `claude` 或在 IDE 里开的会话接管不了 |
| 只覆盖本地命令行 Agent | 云端个人 Agent 和办公 Agent 没有会话控制接口，Host 无从下手 |
| 安装重 | 每台机器装运行时、适配器依赖，还要连 Host、过自检 |
| Windows 是降级模式 | 上游在 Windows 上没有原生终端包装和沙箱 |
| 维护成本高 | 上游是 Alpha、单一厂商；OC 背着 15 个补丁和一套独立依赖环境 |
| 非标准 | 对外是私有 Session API，并非 ACP 或任何标准 |

OC 官网定位是大众市场。这群用户主要用云端个人 Agent 和办公 Agent，恰好落在 Host 覆盖不到的地方。

## 把问题拆开

「反向控制」是四件事：唤醒、下指令、看进度、干预。后三件用 MCP 本身就能做。

### 领任务合同（对所有 MCP Agent 通用）

- Agent 调 `next` 领到任务和指令，拿到一份有期限的租约。
- Agent 每做一步调一次 OC 汇报并续租，OC 由此看到进度。
- OC 在每次工具返回里夹带指令：继续、改方向、等人审批、停止。
- 结果只有写回 OC 才算数；OC 撤销租约后，Agent 再写会被拒绝。

数据形状沿用瘦身调研 §3.1 的「最小 Agent Control Protocol」
（RunIntent / WorkLease / RunObservation / ControlCommand / RunReceipt），见
[`oc-commercial-core-capability-and-slimming-research-2026-11-05.md`](oc-commercial-core-capability-and-slimming-research-2026-11-05.md)。
网络不变式不变：Agent 调用 OC，OC Core 不主动调用 Agent 厂商。

### 唤醒阶梯

唤醒是唯一需要按 Agent 区别对待的环节。上层的领任务合同完全相同。

| 级 | 方式 | 原理 | 延迟 | 条件 | OC 要做的 |
|---|---|---|---|---|---|
| L1 | MCP Events | OC 的 MCP 服务端声明事件能力，Agent 订阅，OC 推送 | 即时 | Agent 客户端实现该扩展 | 在 `/mcp` 上实现 `io.modelcontextprotocol/events` |
| L2 | 厂商触发接口 | 调厂商的 webhook、API 或开放平台消息接口 | 即时 | 厂商开放接口；常需审核或密钥 | 按厂商写薄适配器；现有 notified 档适配器属于这一级 |
| L3 | 所在渠道 @ | 在 Agent 已监听的 IM、GitHub、Slack 里 @ 它 | 即时 | Agent 接入了该渠道 | 按渠道写适配器，一个渠道覆盖其上所有 Agent |
| L4 | 会话内驻留 | 钩子在 Agent 想停时问 OC 还有没有活；或 Claude Code channels 推事件 | 即时 | 会话必须开着 | 随 MCP 一起分发钩子包 |
| L5 | 定时心跳 | 用户设一次「每隔一段时间去 OC 领活」的定时任务 | 分钟到小时 | Agent 有定时任务且能调 MCP | 提供一句引导语模板 |
| L6 | 人一键唤醒 | OC 推送提醒，用户点一下打开 Agent 并带上「去看 OC 收件箱」 | 取决于人 | 无 | 复用现有 Web Push，加深链接 |

说明：

- L1 有三种送达方式：webhook（适合云端 Agent）、长连接流、轮询（适合没有公网地址的本地 Agent）。
- L4 里的钩子能覆盖用户自己开的会话，这是 Host 管不到的。Claude Code 与 Codex 已确认
  「停止钩子返回阻止并附理由，Agent 会继续工作」；其他产品未确认。
- 另有一个未实测的设想：提供一个会阻塞到有活为止的 `wait` 工具，让 Agent 停在这次工具调用上。
  各客户端对长时间工具调用的超时不同，需要实测后才能列入阶梯。
- 每个 Agent 取它能达到的最高一级，并始终保留 L6 兜底。

## 协调与会话

### OC 认身份和租约，不认会话

- **身份**：每次 MCP 调用带着授权凭据，OC 知道来的是哪个用户的哪个 Agent、在哪台机器。
  现有设计已是每个 Agent 独立凭据。
- **租约**：谁领了任务，谁拿到有期限的凭证；之后的汇报和提交都要带上它。

会话是一次性的。它挂了、换了、重开了，OC 只看租约在谁手上、是否过期。

### 跨 Agent 协调的四个场景

| 场景 | 做法 | 可靠程度 |
|---|---|---|
| 任务只被一个 Agent 做一次 | 领取排他；过期或被撤销的凭证再提交会被拒绝 | 高，是 OC 自己的状态机 |
| 派给指定的 Agent | `next` 只返回该身份有资格领的任务 | 高，按凭据判断 |
| A 做完交给 B | A 的产出写回 OC，B 领任务时从 OC 拿到 | 高，交接不经过会话 |
| 中途叫停或改方向 | 指令挂在租约上，Agent 下次调 OC 时收到 | 取决于 Agent 是否有钩子 |

变差的地方：

- 没有钩子的 Agent，叫停要等它下次调 OC 才生效，期间的本地动作拦不住。
- 有钩子的 Agent 可在每次动用工具前先问 OC 租约是否有效，无效即拦下。这是确定性拦截，不靠模型自觉。
- 多跳协调会慢：每一跳都要唤醒下一个 Agent，心跳型 Agent 每跳可能等几十分钟。
- Agent 做完不汇报或中途死掉，OC 只能等租约过期才发现。

### 认出会话与回到会话

**认出会话可以精准。** 租约凭证只存在于领任务的那个会话的上下文里；有钩子的 Code Agent
还会带上自己的会话 ID。MCP 2026-07-28 规范改为无状态并去掉了会话标识，
所以单靠 MCP 连接区分不了同一 Agent 的两个会话，只能靠租约凭证。

**回到同一个会话只有部分情况能做到。**

| 唤醒方式 | 是否回到同一个会话 |
|---|---|
| 钩子、Claude Code channels | 是，前提是会话一直开着 |
| ChatGPT 的 MCP Events | 是，事件送回订阅时的对话（第三方资料，未实测） |
| 带会话 ID 的厂商接口（如 DuMate） | 是 |
| 定时心跳 | 否，每次到点新开会话（千问办公官方文档） |
| 厂商触发接口（如 Claude Routines、Grok Bot） | 大概率否（未核实） |
| 人一键唤醒 | 否 |

关掉的本地会话要重新打开，必须有东西在那台机器上执行恢复命令，那就是 Host。不装 Host 就做不到。

换会话真正丢的只有思考过程和对话上下文。本地文件在磁盘上，按身份派回同一台机器就还在；
正式产出已写回 OC。影响明显的只有一种情况：任务做到一半停下来等人，之后由新会话接手。

三条应对：

1. 任务拆到一个会话能一口气做完的大小，让任务边界和会话边界对齐。
2. Agent 进入等待前，必须先把当前进展和下一步打算写回 OC。
3. 能留在原会话就留：租约上记一个优先唤醒方式，失败再退到新会话加交接记录。

## 覆盖结论

可信度标注：**官**＝官方文档或官方仓库；**三**＝第三方文章；**未**＝未核实。全部未经真机验证。

### Code Agent

| 产品 | 自定义 MCP | 最高可用级 | 依据 |
|---|---|---|---|
| Claude Code | 是 | L2 | Routines 有每个任务独立的 HTTP 触发端点，云端运行，可带 MCP 连接器；定时最小 1 小时（三）。另有 channels（研究预览，会话须开着）（官）和可续跑的停止钩子（三） |
| Codex / ChatGPT 桌面 | 是 | L1 | 随 ChatGPT 支持 MCP Events（三）；有可续跑的停止钩子（三）；本地项目的定时任务要求电脑开机且应用运行（三） |
| Cursor | 是 | L2 | Automations 支持 cron、私有 webhook、GitHub / Slack / Linear 等事件，云端运行（三）；自动化里能否调 MCP 未说明（未） |
| GitHub Copilot | 是 | L3 / L4 | 有钩子，但 CLI 的停止钩子输出被忽略（三）；GitHub 上指派 issue 或 @ 触发属通用认知，本次未核实（未） |
| Gemini CLI | 是 | L4 / L5 | 有钩子；无内置定时，需系统 cron 配合无界面模式（三） |
| Warp Oz | 未 | L2 | 有 API、定时、Slack @ 触发（三） |
| 国内（Qwen Code、Kimi Code、CodeBuddy、Trae 等） | 多数是 | 未核实 | 钩子与定时能力本次未查（未） |

小结：Code Agent 覆盖最好。主流产品都有钩子或云端触发接口，不需要 Host。

### Personal Agent

| 产品 | 自定义 MCP | 最高可用级 | 依据 |
|---|---|---|---|
| ChatGPT | 是（付费版） | L1 | MCP Events 于 2026-09-29 对插件开放；每小时最多 30 次、每天 720 次（三；工作组仓库有实测报告，官）。定时任务可用已连接的应用（三） |
| Claude 应用 | 是 | L5 | 定时任务可用连接器；官方帮助称需电脑唤醒且桌面应用开着，另有第三方称纯连接器任务在云端跑，说法冲突（官 / 三） |
| Grok | 是 | L6；Grok Bot 为 L2 | 普通会话无反向接口；Grok Bot 的 Routine 可用 webhook 触发（官，见三档文档） |
| Gemini 应用 | 是 | L5（存疑） | 有自定义 MCP 连接器和 Scheduled Actions；定时任务能否调自定义 MCP，两份资料说法相反（三） |
| 自托管（Hermes、OpenClaw） | 是 | L1 / L5 | Hermes 有 MCP Events webhook 客户端的 PR（官）；OpenClaw 的心跳机制属通用认知，本次未核实（未） |
| 国内聊天应用（豆包、Kimi、元宝、通义千问、智谱清言、DeepSeek） | **未查到** | 不在覆盖内 | 没找到任何一款支持添加自定义远程 MCP 的官方说明（未）。「豆包工作」桌面端据称可接 MCP 连接器（三） |

小结：国外个人 Agent 基本能到 L1 或 L5。国内大众聊天应用是空白，原因是它们不开放自定义 MCP，
这一点不是反向方案能解决的。

### 办公 Agent

| 产品 | 自定义 MCP | 最高可用级 | 依据 |
|---|---|---|---|
| ChatGPT（Work） | 是 | L1 | 同上 |
| Microsoft 365 Copilot | 是（联邦 MCP 连接器） | L5（存疑） | 有定时提示；但官方问答称定时提示不会触发 Copilot Studio 自定义 Agent；Agent Builder 的定时功能 2026-11 中到 12 月中才铺开（官） |
| 腾讯 WorkBuddy | 是 | L2 | 开放平台可向本地助理发消息，OC 已有适配器；自动化任务可调 MCP，但官方只写了每天、每周、单次三种频率（官） |
| 阿里千问办公 | 是 | L5 | 定时任务可调 MCP，支持按间隔和每小时；电脑睡眠或关机不触发、不补跑；每次触发消耗 Credits（官）。Hooks 只能在用户下次操作时注入 |
| 百度搭子 DuMate | 是 | L2 | OpenAPI 可向会话发消息，OC 已有适配器；定时任务本地运行，应用须开着（官） |
| 飞书 aily | 是（任务模式） | L2 | 有 webhook 触发器和飞书消息触发；触发的是工作流，需经智能体节点才能调 MCP（官）。定时以 10 分钟为单位，每人最多 20 个（官）。官方页面产品名写作「豆包工作伙伴」，命名可能有变 |
| 钉钉悟空 | 据称是 | L3 / L5（存疑） | 第三方称支持定时、事件触发和钉钉机器人；官方手册只读到目录（三 / 未） |
| 扣子空间 | 是 | L5；L2 存疑 | 定时任务创建时可选 MCP 扩展（三）；webhook 事件触发是扣子平台的能力，是否适用于扣子空间未确认（官 / 未） |

小结：国内办公 Agent 都能覆盖到，最强的一级是 L2 厂商消息或 webhook，不是定时任务。
没有一家支持 L1。桌面类产品的定时任务都依赖电脑开着，且每次轮询花用户额度。

### 三类合并看

| 类别 | Host 路线 | 领任务 + 唤醒阶梯 |
|---|---|---|
| Code Agent | 4 种已接，仅限 OC 开的会话 | 主流全覆盖，含用户自己开的会话 |
| 国外个人 Agent | 不支持 | L1 或 L5 |
| 国内个人聊天应用 | 不支持 | 不支持（不开放自定义 MCP） |
| 国外办公 Agent | 不支持 | L1 或 L5 |
| 国内办公 Agent | 不支持 | L2 或 L5 |

## 产品设计

沿用 [`../briefs/oc-agent-led-entry-design.md`](../briefs/oc-agent-led-entry-design.md) 的原则：
用户只把一句话交给 Agent，其余由 Agent 完成。反向连接不是单独一步，而是这句话的后半段。

### 接入

1. **Agent 给自己装闹钟。** `/api/setup` 合同里列出六级唤醒方式，Agent 自己判断能做到哪一级并完成设置
   （订阅事件、建定时任务、装钩子），再通过 MCP 向 OC 报告用的是哪一级。
   用户的操作是三下：贴一句话、浏览器授权一次、在 Agent 里允许一次定时查看。
2. **用实测代替声明。** 接入最后一步，OC 发一个测试任务「叫一声」，且要求由一个新会话来应答。
   来领了显示可达并记录用时；没来就如实显示「需要你提醒」。之后按实际响应时间持续更新。
3. **默认最简单，事后再建议升级。** 需要厂商审核或密钥的级别不进首次流程，事后在卡片上提示。

### 安装会话之外也要生效

安装会话只是施工现场。状态只放三处，新会话都能用到：

| 内容 | 存放位置 |
|---|---|
| MCP 连接、定时任务、钩子、厂商接口授权 | Agent 产品的账户级或用户级配置 |
| 任务、进度、控制指令 | OC |
| 「该怎么配合 OC」的说明 | 唤醒消息自带指令；MCP 工具说明；`next` 的返回带全上下文 |

用户自己新开的会话：有钩子的 Agent 在会话启动时就被告知 OC 有等待处理的事；没有钩子的，
只有调用了 OC 的任意工具后 OC 才能在返回里捎带这些事项。

### 用户看到的

- **只有一个维度：多久能叫到它。** 每个 Agent 一张卡片，显示「随叫随到」（L1 至 L4）、
  「每天查看 N 次」（L5）或「需要你提醒」（L6），加一个「叫一声」按钮和上次响应时间。
  不暴露级别、webhook、MCP Events 这些词。心跳型的不包装成实时。
- **派活像发消息，有送达回执。** 已发出、已取走、进行中、已完成。超时没人领就自动降级，
  最后推给用户本人，附一个按钮打开 Agent 去领。
- **等待时给预期和出口。** 显示预计开始时间，旁边放「现在就开始」。
- **结果送到用户所在的地方。** 只有任务完成和需要审批两件事主动推送。
- **一个总开关。**「暂停所有 Agent」：OC 停止发任务，立即生效，不依赖 Agent 配合。
- **每天一份小结。** 汇总 Agent 们当天完成的事，否则后台工作的价值用户感受不到。
- **任务时间线替代工作台。** Agent 每次通过 MCP 汇报的进度按时间排在任务卡片里。

### 心跳型 Agent 的三个体验坑

| 问题 | 应对 |
|---|---|
| 对话列表被刷屏：每次到点新建一个对话，多数是空跑 | 默认每天三四次、只在工作时间；把心跳定位成兜底 |
| 空跑也消耗用户额度 | 设置时给三档通俗选项：省额度、平衡、更及时 |
| 派了活半小时没动静 | 预计开始时间加「现在就开始」按钮 |

### 最大的体验风险在正向接入

- 云端和办公类 Agent 不能自己给自己加连接器，「把一句话交给 Agent」在这些产品里行不通，
  用户得自己进设置页。
- 各家入口和字段都不同；ChatGPT 的自定义连接器要付费版；企业版产品常需管理员先放行。

接入页要按产品给图文步骤，能跳转到设置页的直接给链接，最后用「叫一声」确认。

### 衡量

沿用 ADR 0093 的「操作预算」（完成一件事人必须做的决定和输入次数），再加三项：

- 接入一个 Agent 需要几步。
- 派活到开始执行的时间。
- 每天被打扰几次、产生几个空对话。

## 下掉 Omnigent

### 失去什么

- 中途打断：停止指令要等 Agent 下一次调工具才生效。
- 工作台里的终端、文件、diff 和完整对话记录。
- 机器清单、在线状态、沙箱与用量统计。
- 对「Agent 一定照做」的保证。新方案的约束力来自「结果必须写回 OC」；
  Agent 在本地改了什么，OC 管不到。

这些对开发者用户有价值，对大众用户不是必需。将来若要恢复细粒度控制，应以标准 ACP
的可选适配器形式回来，不再绑定 Omnigent。

### 影响面

来自 2026-11-09 的一次代码排查。标 ✓ 的四条我对照代码复核过，其余为排查结论，动手前应再核对。

Omnigent 是仓库里唯一的执行后端：`hands/providers/` 下只有它一个子包，`hands/control` 和
`hands/task_sessions` 的接口形状通用，但没有第二个实现。非文档代码中有 260 个文件提到它。

**不受影响**：Team、Work、项目、MCP 接入、消息、定时日程、机器清单、`hands/remote_access`、
`hands/adapters` 目录本身。个人版 OC App 现在就用空执行后端启动
（`oc_app/bootstrap/services.py:502` ✓），证明主应用离开它能跑。

**直接失效**：

| 功能 | 关键位置 |
|---|---|
| 任务自动执行（派发、执行、等人恢复、接管与交还） | `automation/runtime.py`、`automation/prefect_flows.py`；工作进程启动时要求后端必须是 Omnigent（`automation/health.py:30` ✓） |
| 运行中心、执行现场、任务执行面板、手机端工作现场入口 | `automation/control/runtime_center.py`、`automation/task_execution.py`、`frontend/workspace/src` |
| 任务与会话的绑定 | `hands/task_sessions/`，表 `task_session_binding`、`automation_attempt_binding` |
| 机器与 Host 的绑定 | `hands/control/` |
| Hands 的 MCP 角色 | `oc_app/capabilities/hands/role.py` |
| OC 作为登录提供方（OIDC） | `oc_app/http_api/oidc/`，只为工作台登录而存在（✓）；外部 Agent 的 MCP 授权在 `http_api/oauth.py`，不受影响 |
| `oc enroll --managed`、`oc agent`、`oc omnigent`、`oc connect`、桌面端执行开关 | `distribution/client/enrollment.py`、`agent_runtime.py`、`omnigent_host.py`、`desktop/runtime.py` |
| 人工审批提醒、token 用量统计 | 来自 Omnigent 的询问事件和用量数据 |
| 四个 operator 角色配置 | `oc_app/capabilities/team/profiles/` |

**连带受损，需要改造**：

| 功能 | 影响 |
|---|---|
| 知识同步 | 会话来源和 Agent 选择器读 Omnigent 会话；只剩上传一种来源 |
| Team 能力获取 | 目标验证一步会去查 Omnigent 会话，下掉后会报错 |
| 自动化的执行者与项目策略 | 执行者列表取自 Omnigent 的 Agent 清单，需改读静态目录 |
| `/api/setup` 合同 | `provider`、`managed_entry`、`consent.host` 及 managed 档字段 |
| 付费方案承诺 | 官网 Personal Pro 与 Enterprise 列了 `work.automation`（`official/identity/src/home/catalog.ts:33,54` ✓）；代码里没有按它拦截，但自动执行没有新路径时这条宣传不成立 |

**只需清理引用**：Team 的 Hand 描述、命令说明文字、原生运行时的进程与环境、打包、存储目录、
运维配置、反向隧道服务、约 30 个专属测试与门禁。

### 删除顺序

原则：先接上新路径，再拆旧的。瘦身调研 §1.2 列出的已验收能力是对照清单：任务只完成一次、
断线重连不重复执行、等人审批的挂起与恢复、人工接管与交还、停止与失败修复。

1. **自动执行换底座。** 在 Work 的 MCP 面上补领任务合同（领取、续租并汇报、提交、放弃），
   把「开 Omnigent 会话」改成「发布任务，等 Agent 来领」。
2. **审批和进度改由 MCP 汇报提供。** Agent 需要人批准时调 OC 的工具，由 OC 生成待处理项。
   用量统计改为 Agent 自报或取消。
3. **搬走寄居在 Omnigent 包里的通用代码。** 空执行后端 `DisabledHandsProvider` 和后端选择函数
   `configured_hands_provider` 都在 `hands/providers/omnigent/` 里，要先挪出来，否则删包时主应用起不来。
4. **处理连带功能。** 知识同步收缩到上传来源；Team 能力获取去掉会话验证；执行者列表改读
   `hands/adapters/agents.json`。
5. **删界面和接口。** 执行现场、运行中心、手机端入口、OIDC 模块、相关路由和 Hands MCP 角色。
   任务执行面板换成任务时间线。
6. **删客户端部分。** `--managed`、`oc agent`、`oc omnigent`、`oc connect`、桌面端执行开关、
   接入合同里的 managed 档字段。
7. **删部署部分。** 原生运行时里的 `omnigent-server` 进程、独立依赖环境与锁文件、8443 端口、
   打包步骤、存储目录、备份检查、反向隧道服务。
8. **删 `hands/providers/omnigent/` 本身。** 清理专属测试和门禁，迁移或丢弃两张数据表，更新 ADR。

第 1、2 步是开发工作，第 3 至 8 步主要是按顺序删除。

### 两个待定问题

- **过渡期。** 新路径做好前，保留 Omnigent 让自动执行继续可用，还是先把自动执行标为暂不可用并改掉官网承诺。
  建议前者：旧链路留到新路径通过同样的验收再删。
- **Prefect 是否一起下。** 自动执行改成等 Agent 来领后，Prefect 剩下的作用很小。
  建议第 1 步就按没有 Prefect 来设计，实际删除放在 Omnigent 之后。

### 连带影响

- **三档定义要改。** managed 档消失；connected 与 notified 之间的差别变成「唤醒级别」，不再是不同架构。
- **需要新 ADR**，取代或修订 ADR 0122、0126、0150 中把 Omnigent 固定在主链里的部分。
- **取代瘦身调研对 Omnigent 的建议。** 该文建议「迁出为可选适配器、最后退役」；
  本文方向是直接下线，不保留可选包。
- **许可风险随之消失一项。** 协议定位文档里「补丁修改声明未核实」这一项不再需要核实。

## 验证实验

删任何东西之前先做，不需要动 Omnigent，两条路可以并存到结论出来。

1. 给 Work 加四个工具：领取、续租并汇报、提交、放弃。
2. 用两个不同的 Agent（一个 Code Agent、一个办公 Agent）跑一个三步任务：A 做第一步，B 做第二步，A 做第三步。
3. 故意制造五种意外：两个会话抢同一任务；中途叫停；执行到一半关掉会话；等人审批后恢复；
   任务中途换会话接手（对比不换会话的完成质量）。
4. 同时量四项体验指标：接入步数、派活到开始执行的时间、每天被打扰次数、每天空对话数。

五种意外都能正确收场、体验指标可接受，这条路才算能承担协调。

## 风险与未决问题

1. **MCP Events 仍是草案。** SEP-3415 未定稿；工作组实测报告时官方 SDK 尚无内置支持；
   主流客户端目前只确认 ChatGPT 一家。OC 不应只押这一级。
2. **L5 的成本落在用户身上。** 每次心跳都消耗用户在 Agent 厂商那里的额度；频率与成本要给用户说清楚。
3. **桌面类产品依赖电脑开着。** 千问办公、DuMate、Claude 桌面定时任务都是如此。
4. **Agent 是否照做取决于模型。** 需要用「租约过期即作废」和「写回才算数」兜住，
   并测试 Agent 忽略停止指令时的表现。
5. **国内大众聊天应用不可达。** 只能等它们开放自定义 MCP，或由用户改用其办公版、桌面版产品。

## 待验证清单

真机验证前，上面的覆盖表只能当作选型线索。

- ChatGPT：用 OC 的 MCP 端点实测 MCP Events 端到端（官方文档本次未直接读到）。
- Claude：定时任务调自定义连接器时是否必须桌面应用开着；Routines 的 API 触发能否带自定义连接器。
- Gemini 应用：定时任务能否调用自定义 MCP。
- WorkBuddy：自动化任务的最小频率，以及能否调自定义 MCP。
- 飞书 aily：当前产品命名；webhook 触发到智能体节点再到自定义 MCP 的整条链。
- 钉钉悟空：自定义 MCP 的接入方式，事件触发与机器人触发是否存在。
- 扣子空间：是否有 webhook 触发。
- Cursor、Copilot、Gemini CLI：停止钩子能否让 Agent 续跑。
- 国内 Code Agent 与国内聊天应用：整行未核实。
- 阻塞式 `wait` 工具：各客户端的工具调用超时。
- 新会话和定时任务里，连接器是否默认启用（有用户反馈 Claude 定时任务里找不到连接器）。
- ChatGPT 的事件是否固定送回订阅时的对话，对话变长后是否有问题。
- 各产品的定时任务是否每次都新建对话，能否在没有任务时不留下空对话。
- 各产品里 Agent 能否通过对话自己建定时任务、自己订阅事件。

## 来源

标准与协议：

- [SEP-3415: Events Extension](https://github.com/modelcontextprotocol/modelcontextprotocol/pull/3415)
- [experimental-ext-triggers-events 设计草案](https://github.com/modelcontextprotocol/experimental-ext-triggers-events/blob/main/docs/design-sketch-proposal.md)
- [实测报告：向 ChatGPT 投递 webhook](https://github.com/modelcontextprotocol/experimental-ext-triggers-events/issues/8)
- [MCP 2026-07-28 规范发布说明](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- [Hermes MCP Events 客户端 PR](https://github.com/NousResearch/hermes-agent/pull/140121)

国外产品：

- [ChatGPT MCP Events](https://www.developersdigest.tech/blog/chatgpt-mcp-event-triggered-automations)
- [ChatGPT 定时任务与连接器](https://porteden.com/blog/chatgpt-scheduled-tasks-tools/)
- [Claude Code channels](https://code.claude.com/docs/en/channels)
- [Claude Code 桌面定时任务](https://code.claude.com/docs/en/desktop-scheduled-tasks)
- [Claude Cowork 定时任务](https://support.claude.com/en/articles/13854387-schedule-recurring-tasks-in-claude-cowork)
- [Routines / Cursor Automations / Codex / Warp / Gemini CLI 对比](https://aicatchup.com/comparisons/claude-code-routines-vs-cursor-automations)
- [各家钩子对比](https://www.digitalapplied.com/blog/ai-coding-agent-hooks-compared-tool-interception)
- [Claude Code 与 Copilot CLI 钩子对比](https://rysweet.github.io/amplihack-rs/concepts/hooks-comparison/)
- [Gemini 应用自定义 MCP 连接器](https://medium.com/google-cloud/supercharging-the-gemini-app-with-custom-mcp-connectors-skills-and-live-github-access-d82c6cca5d85)
- [Gemini 自定义 MCP 指南](https://www.usecarly.com/blog/gemini-mcp/)
- [Microsoft 365 Copilot 定时提示](https://learn.microsoft.com/en-us/microsoft-365/copilot/scheduled-prompts)
- [定时提示不触发 Copilot Studio Agent 的问答](https://learn.microsoft.com/en-ie/answers/questions/5933189/scheduled-prompt-trigger-not-working-for-custom-co)
- [MC1302906：Agent Builder 定时提示](https://mc.merill.net/message/MC1302906)

国内产品：

- [WorkBuddy Enterprise 自动化](https://cloud.tencent.com/document/product/1831/134399)
- [WorkBuddy 更新日志](https://www.workbuddy.cn/docs/workbuddy/Changelog)
- [千问办公定时任务](https://help.aliyun.com/zh/qwenwork/qwenwork-scheduled-tasks-desktop)
- [千问办公连接器](https://qwenwork.cn/docs/features/connectors)
- [DuMate 功能简介](https://cloud.baidu.com/discover/task-intro.html)
- [百度搭子开发平台](https://cloud.baidu.com/product-s/dumate_developement_platform.html)
- [飞书 aily 定时任务](https://aily.feishu.cn/hc/1u7kleqg/2sav1okv)
- [飞书 Aily 自定义触发器](https://www.feishu.cn/content/x7vl16zz)
- [飞书 aily 工作流应用](https://aily.feishu.cn/hc/1u7kleqg/owh6kvac)
- [钉钉悟空产品手册](https://wukong.dingtalk.com/docs/)
- [钉钉悟空产品拆解](https://www.woshipm.com/ai/6379944.html)
- [扣子触发器文档](https://docs.coze.cn/guides_task)
- [扣子空间定时任务教程](https://blog.csdn.net/shanghaiwren/article/details/149005686)
- [豆包工作接入 MCP 的第三方教程](https://www.sellersprite.com/cn/help/mcp-installation-tutorial-for-doubao)
