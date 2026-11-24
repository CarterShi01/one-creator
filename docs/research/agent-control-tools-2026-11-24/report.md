# OC 没有守 ACP，中控连接该收成一句话

> ⚠️ 历史调研档：2026-11-24 的事实快照，不是现行架构权威。全部来自读代码与读公开文档，没有在真实 Agent 上运行过。
> 由此得出的设计见 [`../../briefs/automation-two-lines-design.md`](../../briefs/automation-two-lines-design.md)；六份原始笔记在 [`notes/`](notes/)（英文，逐条带来源）。

OC 的中控连接和托管都没有走 ACP：按笔记对 master `c02231a93` 的代码核实，Agent 接入（含中控）走的是 **MCP + OAuth**，托管走的是 **Omnigent 0.14.0 的私有 Session API**，`autopilot/`、`oc_app/`、`frontend/` 里搜不到任何 ACP。这不是缺陷：ACP 是"客户端启动并驾驶一个本机 Agent"的协议，规范里只有 stdio 一种传输，也没有"常驻 Agent 自己连进来"的模型，所以中控连接本来就该走 MCP；ACP 真正可能有用的位置是托管引擎。T3 Code、Paseo 和同类工具做的是"自己启动 Agent 进程"的会话驾驶舱，和 OC 的中控是两种形态，能直接借的主要在托管这一半。对中控连接，最值得借的是三件事：把现在约 10 个动作、3 句要粘贴的话收成"一句话加一次同意"；在那句话里写明"自己定时回来"并按 Agent 给现成配方；让中控页如实显示它多久来一次、为什么没来。对托管，最大的缺口是 Windows 和 Mac 上面板直接显示"不可用"，而外面的工具已经在三个系统上用"头部 Agent 走官方通道、其余走 ACP"的办法跑通。需要先说清的一点：**笔记里的所有结论都来自读代码和读文档，没有任何一条在真实 Agent 上跑过**，OC 自己的中控流程也从未用真实常驻 Agent 走通。

## 先纠正前提：连接走 MCP，托管走 Omnigent 私有接口

用户原以为 OC 从 Omnigent 继承了 ACP。代码显示的是另一回事，分两半说。

**中控连接这一半是 MCP。** 常驻 Agent 先作为普通 Agent 接入：一个 MCP 地址加一次浏览器同意（`frontend/workspace/src/surfaces/agent/agent-page.tsx:~76`，ADR 0168 第 25–27 行）。设为中控后，它拿到 `automation/router` 下的九个工具（`check-in`、`inbox`、`decide`、`open-work` 等），自己来调用；OC 从不带内容去叫它（`oc_app/capabilities/automation/router.py:14-151`）。席位是服务端记录，不是第二份凭据（ADR 0161 第 34 行）。

**托管这一半是 Omnigent 的私有 HTTP 接口。** 托管组件就是原来的 OC 自动驾驶：一个轮询租约的驱动器，在本机启动打过两个小补丁的 Omnigent 0.14.0（上游标注 alpha），通过 `POST /v1/sessions`、`/v1/sessions/{id}/events` 这些 Omnigent 自有接口开会话，用的是 `claude-native`、`cursor-native` 这类"native"接入方式（`autopilot/oc_autopilot/engine/omnigent.py:51-69,252-297`，`autopilot/omnigent/upstream.json`）。仓库内早先的定位研究也写明"ACP 当前未实际启用"，Omnigent"对外是自己的私有 Session API，ACP 客户端不能直接连它"（`docs/research/agent-connection-protocol-positioning-2026-11-09.md:28-29,100`）。唯一没法确认的是 Omnigent 内部：它的源码不在仓库里，构建时才拉取，所以每个 `*-native` 接入在 Omnigent 里面具体怎么驱动厂商 CLI，笔记没有读到。

这个纠正对产品判断有三层含义。

第一，**ACP 解决不了中控连接**。ACP 是 Zed 与 JetBrains 共管的 JSON-RPC 协议，v1 是稳定版，v2 在 2026-11-20 才进入 Preview；规范里定义的传输只有 stdio，远程传输还是进行中的提案，v2 Preview 明确不含远程传输（[Transports](https://agentclientprotocol.com/protocol/transports)，[ACP v2 Preview](https://agentclientprotocol.com/announcements/acp-v2-preview.md)）。它的后台工作提案把"比会话活得更久的工作，比如定时任务或云端 Agent"明确排除在外（[v2 Background Work RFD](https://agentclientprotocol.com/rfds/v2/background-work.md)）。笔记据此推断：ACP 里永远是客户端发起，没有"Agent 向一个中枢登记、被外部事件叫醒"的概念；对"常驻 Agent 连进来"这件事，今天唯一到处可用的路就是 Agent 通过 MCP 来拉。这条是推断，笔记自己标注了没有从一手资料专门研究"MCP 反向拉取"这个模式。

第二，**OC 现在的选择和主流一致**。常驻 Agent 这边，凡是文档读得到的，都支持 streamable HTTP 的远程 MCP 加浏览器 OAuth：OpenClaw、Hermes、Claude Code、Devin 为官方文档核实，Codex CLI 的 OAuth 登录来自二手来源（[OpenClaw MCP](https://docs.openclaw.ai/cli/mcp/transports)，[Hermes MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp)，[Claude Code MCP](https://code.claude.com/docs/en/mcp)，[Devin MCP](https://docs.devin.ai/work-with-devin/mcp)）。T3 Code 自己也开了同样的一扇侧门：外部 Agent 通过 `/mcp` 加 OAuth 连进来，用户在同意时选一个权限档位（[T3 Outside agents](https://github.com/pingdotgg/t3code/blob/main/docs/user/outside-agents.md)）。

第三，**ACP 在托管里才有位置**。官方名单约 50 个 Agent、注册表 46 条，几乎所有主流编码 CLI 都有 ACP 模式；Claude 和 Codex 是两个例外，靠 Zed 与 ACP 组织维护的适配器接入，不是厂商自己出的（[ACP Agents](https://agentclientprotocol.com/get-started/agents)，[ACP Registry](https://agentclientprotocol.com/get-started/registry.md)）。T3 Code 和 Paseo 的做法相同：Claude 走 Anthropic 的 Agent SDK，Codex 走 Codex app-server，长尾全部交给一个通用 ACP 适配器（[T3 README](https://github.com/pingdotgg/t3code/blob/main/README.md)，[Paseo Providers](https://paseo.sh/docs/providers)）。这正好对应 OC 托管今天最大的缺口，后文展开。

## 外面的工具是"驾驶舱"，OC 的中控是"前台"

读 T3 Code、Paseo 和另外二十来个工具，会发现它们是同一个配方：在代码所在的机器上跑一个常驻服务，由它启动用户已经装好、已经登录的 Agent CLI，一任务一个 git worktree，界面是会话列表加"需要你"的状态、差异审阅、扫码配对的手机端，越来越多再加一个会拆活派活的主 Agent（[T3 Architecture](https://github.com/pingdotgg/t3code/blob/main/docs/internals/01_architecture.md)，[Paseo Why](https://paseo.sh/docs/why)，[Orca README](https://github.com/stablyai/orca)）。它们的顺滑来自三点：不设账号墙、自动发现本机 Agent、复用已有登录，所以已经在用 Claude Code 的人大约三四步就能发出第一条消息（[T3 Welcome page](https://github.com/pingdotgg/t3code/blob/main/docs/user/welcome-page.md)，[Paseo Getting started](https://paseo.sh/docs)）。

OC 的中控是另一种东西：Agent 不是 OC 启动的，它在别处常驻，自己连进来。这些工具里没有一个把"接入一个不归我启动的常驻 Agent"当主流程，所以**中控连接可借的东西主要来自两处**：T3 的"外部 Agent"侧门，以及 OpenClaw、Hermes 这些常驻 Agent 自己的文档。托管这一半则和这些工具直接可比。

这个品类还有一个背景值得知道：它极其拥挤且短命。收录清单里超过 150 个项目；2025 年星标最高的 Vibe Kanban 因找不到商业模式关停了公司，Omnara 放弃了"包一层 CLI"的路线，闭源的 Conductor 宣布并入 Meta（[Vibe Kanban shutdown](https://vibekanban.com/blog/shutdown)，[Omnara README](https://github.com/omnara-ai/omnara)，[Conductor changelog](https://www.conductor.build/changelog)）。笔记还注意到，清单里没有一个工具是为非开发者设计的。把 OC 做成又一个驾驶舱既不占优，也和已定边界冲突。

## 中控连接：十个动作收成"一句话加一次同意"

OC 今天的实际路径是这样的：打开"接入新 Agent"、复制接入那句话、粘贴给 Agent、浏览器同意、复制登记那句话、再粘贴、打开"自动化 › 中控"、点"设为中控"、复制值守那句话、再粘贴。**约 10 个动作，3 次离开应用，3 句不同的话**，页面才可能显示"正在值守"（`distribution/bundle/setup.py:~84-101`，`oc_app/modules/automation/router/application/service.py:~188`）。这中间还埋着三个用户看不见的坑。

其一，顺序有讲究但界面没说：登记工具在中控权限上限之外，必须先登记再设为中控，之后这条连接就调不了它了（`oc_app/bootstrap/authentication.py:49,53-77`）。其二，值守那句话完全没提"定时回来"；没有调度能力的 Agent 签到一次，页面显示 30 分钟"正在值守"，然后翻成"中控没有来"，不解释原因（`oc_app/modules/automation/router/domain/model.py:28-32,219-230`）。其三，默认安装下 OC 没有任何办法把它叫回来，因为唤醒通道是部署时才能配的插件，默认是空的（`oc_app/modules/automation/delivery/adapters/agent_plugins.py:16-37`）。

把常驻 Agent 的调度节奏和 OC 的两个计时器放在一起，问题更具体。OC 要求 30 分钟内签到才算在岗，普通消息只等中控 10 分钟。Hermes 的调度器每 60 秒走一次，够用；OpenClaw 新装默认的"主动检查"是 30 分钟一次，正好压在掉线线上，而且每件事都会先超时回到用户；Claude Code 的云端定时任务拒绝高于每小时一次的频率，当不了中控（[Hermes cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron)，[OpenClaw heartbeat](https://docs.openclaw.ai/gateway/heartbeat)，[Claude Code scheduled tasks](https://code.claude.com/docs/en/routines)）。这三个数字是文档核实的，"所以默认配置的 OpenClaw 会系统性错过"是据此的推断。

下表按"体验收益对投入"排序。证据一栏里，"已核实"指笔记从代码或官方文档读到，"推断"指笔记或本报告据此推出，"证据薄"指只有二手来源或样本很小。全部未经真实 Agent 测试。

| 序 | 做法 | OC 用户会感到的变化 | 借自 | 投入 | 证据 | 与已定边界 |
|---|---|---|---|---|---|---|
| 1 | **先用 OpenClaw 和 Hermes 把现有流程真跑一遍** | 不改体验，但决定后面每一条值不值得做 | 两家文档都有完整的"加 MCP、登录、定时、可选唤醒"路径 | 低 | 文档已核实；流程本身未跑 | 不冲突 |
| 2 | **三句话并成一句；登记和"当中控"挪到同意页完成** | 约 10 个动作降到约 4 个：复制、粘贴、同意时勾"让它当中控"、完成；顺序陷阱消失；少学"登记"这个概念 | T3 外部 Agent 在同意时选权限档位；OpenClaw 支持从对话里发起 OAuth | 中 | OC 现状已核实；"Agent 能按一句话自己配好"是推断 | 不冲突，仍是一条 MCP 连接加 OAuth，席位仍由登录的人设定 |
| 3 | **值守那句话写明"每几分钟自己回来一次"，并按 Agent 给现成配方** | 不再出现"30 分钟后莫名掉线"；用户不必懂调度 | Hermes `/cron add`；OpenClaw `openclaw automations create` | 低 | 命令已核实；效果未测 | 不冲突：ADR 0164 把中控席位列为保留的例外。但把"自己定时"写进给用户看的那句话，是措辞上的新一步，建议创始人过目 |
| 4 | **中控页说真话：显示它实际多久来一次、为什么没来、怎么修** | "中控没有来"变成"它每 30 分钟才来一次，慢于 10 分钟的事会先到你这里，把间隔改成 5 分钟"；少两个隐形计时器 | T3 的规则：状态只在协议明确告知时才变，绝不靠计时器；能力不足就如实降级 | 低 | OC 现状已核实；T3 规则已核实 | 不冲突 |
| 5 | **具名的常驻 Agent 选择器，每个配一段可复制的话** | 用户先看到"我用的那个在名单里"，而不是一句通用说明；支持面从"代码里一个都没点名"变成明确的一组 | T3 和 Paseo 都把"找到的 Agent、就绪的排前"做成第一屏 | 低到中 | 各家命令已核实；国内各家"Claw"多为 OpenClaw 发行版，这点只有新闻来源，证据薄 | 不冲突，OC 仍不发现、不安装 Agent，只给话术 |
| 6 | **OAuth 兼容面查一遍：CIMD 与 DCR 都接、SSE 兜底、"把回调地址贴回来"的完成方式** | 更多 Agent 第一次就连上，尤其是跑在服务器上的 | Hermes 先试 CIMD 再退 DCR；OpenClaw 裸地址默认按 SSE 连，需显式写 `streamable-http`；两家都为远程主机备了回贴办法 | 中 | Agent 侧已核实；**OC 的 OAuth 服务端现在支持哪些，笔记没查** | 不冲突 |
| 7 | **中控在岗时延后推送** | 同一件事不再被通知两次，"它只在需要你时找你"这句承诺才成立 | Orca、Orchestrator.inc 都把主 Agent 和"只在需要你时回报"绑在一起 | 中 | OC 侧是已登记的未建项 R1；外部做法已核实 | 不冲突，紧急消息仍不等中控 |
| 8 | **唤醒方式进界面：用户贴一个地址加一个密钥** | 中控从"分钟级轮询"变成"有事即到"；默认安装也能用上唤醒 | OpenClaw `POST /hooks/wake`（Bearer 令牌）、Hermes webhook（HMAC 签名）、Claude Code 每任务 `/fire` | 中到高 | 三种接口已核实；能否从 OC 所在位置打到用户机器未测 | 不冲突，唤醒不带内容，属 ADR 0161 保留的通道；厂商密钥怎么存是未建项 R2，需单独设计 |

对第 2 条补充一点。席位会把这条连接收窄到只剩消息、派活和转达，项目和资料都打不开了（`router-surface.tsx:155`）。一个常驻 Agent 如果用户还想让它干项目里的活，就需要第二条连接，界面今天没解释。把"当中控"还是"当干活的"放在同意页二选一，正好把这件事在唯一合适的时刻讲清楚。

对第 8 条补充两点限制。OpenClaw 和 Hermes 的入站 webhook 默认关闭，且官方都建议只放在本机回环、内网或可信反向代理后面（[OpenClaw webhooks](https://docs.openclaw.ai/automation/cron-jobs/webhooks)，[Hermes webhooks](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/webhooks)）；Claude Code 的 `/fire` 只对 claude.ai 用户开放，每任务每小时 30 次。所以唤醒只能是加速项，轮询签到必须始终是底线。这也是笔记对"跨 Agent 最低公分母"的结论，属于笔记作者的综合判断，没有公开来源直接这么说。

关于"支持尽可能多的常驻 Agent"，笔记能给出的实际名单是分层的。文档完整核实了全路径的是 **OpenClaw 和 Hermes**；Claude Code 本地会话和 Codex 只有在用户让它一直开着时才算常驻；Devin 能接自定义 MCP，但能否主动回来未确认；Goose 没查到自带聊天网关；WorkBuddy 有"连接器"入口，能否加自定义远程 MCP 未确认；OC 设计文档点名的 Muse 和 Grok Bot，能否接自定义 MCP、能否被叫醒，至今没有查到确认（`docs/briefs/automation-hub-handoff.md:115`）。OC 仓库里唯一的唤醒插件只覆盖 WorkBuddy、Grok Bot、DuMate 三家（`integrations/agent_adapters/routes.py:16`），和文档证据最扎实的两家并不重合。

## 托管：先让状态说真话，再解决 Windows 与 Mac

托管在具备条件的桌面端其实已经是全区最短的路径：一个按钮、每个项目选一次文件夹，不复制任何密钥（`frontend/workspace/src/surfaces/automation/machines.tsx:64-100`）。问题在于这条路只存在于 Linux 桌面构建上。托管组件只为 Linux x86_64 和 arm64 构建，Windows 和 Mac 客户端的面板显示"不可用"，退路是一条在另一台 Linux 机器上粘贴的 `curl | sh` 命令（`deployment/official/autopilot_bundle.py:35`）。交接文档把"Windows 上引擎能否原生运行"列为最大的未知（`docs/briefs/local-hosting-in-client-handoff.md:49-64`）。

| 序 | 做法 | OC 用户会感到的变化 | 借自 | 投入 | 证据 | 与已定边界 |
|---|---|---|---|---|---|---|
| 1 | **状态说真话，修掉自相矛盾的文案，核实一个疑似缺陷** | 不再出现"显示托管中但其实什么都跑不了" | T3："绝不用计时器"报告启动阶段；健康检查不许顺带开会话 | 低 | OC 现状已核实；缺陷未运行验证 | 不冲突 |
| 2 | **点开启时自动列出本机 Agent 的就绪情况，缺的给出可复制的安装或登录命令** | 少一次"为什么没人领任务"的排查；不必自己想到去点"检查" | T3 欢迎页：就绪的排前，按钮直接打开带好命令的终端；Paseo："未安装"加安装指引 | 低到中 | 已核实 | 只给命令不冲突。T3 那种"替你运行安装器更新"等于 OC 安装 Agent，不建议照搬 |
| 3 | **把"选项目文件夹"并进开启动作** | 开启即可用，而不是开启后静默地什么都不领 | T3、Paseo：打开即可开始，项目是第一屏的一部分 | 低 | OC 现状已核实 | 不冲突。T3 那种"从 Agent 历史里自动找项目目录"会碰到"路径不经过页面"的规定，见第五节 |
| 4 | **执行页收成"等你、在做、排队"三态，租约词汇下沉到详情** | 少学五个词：租约、第几次领取、租约到期、汇报间隔、无人领取提醒 | Orca"Needs you"；Orchestrator.inc 由真实状态算出的泳道；T3 的收件箱式侧栏 | 低 | 外部做法已核实；"用户最喜欢收件箱"来自 Hacker News 小样本，证据薄 | 不冲突，仍然只展示任务和租约 |
| 5 | **会话卡在权限确认时，立刻变成一条"等你"的消息** | 不必等 20 分钟停滞、重启、最后交还，才知道它卡在一个确认上 | 手机上一键批准已是这类工具的标配（HAPI、Orchestrator.inc、Paseo、T3） | 中 | 驱动器已能识别"在等输入"，已核实；能否把回答送回会话，笔记没查到，推断 | "只通知"不冲突。"在 OC 里回答"触及"OC 只展示任务与租约、不展示会话"的边界，见第五节 |
| 6 | **开机自启，或装成后台服务** | 重启后不必记得先打开 OC | T3 `t3 service install` 三个系统都覆盖；OpenClaw、Hermes 同样装成系统服务 | 中 | 已核实；OC 侧是 ADR 0166 记录的未实现项 | 不冲突 |
| 7 | **Agent 名单收成一份数据，每个 Agent 声明自己支持什么** | 新增一个 Agent 不再要改四个文件；界面只显示它真能做的 | T3："客户端读声明的能力，不读厂商名"；Paseo：加一个 ACP Agent 只要几行 JSON | 中 | 已核实 | 不冲突 |
| 8 | **Windows 与 Mac 上的第二个引擎** | 主力平台从"不可用"变成一个按钮，这是整个自动化页最大的单项收益 | T3 和 Paseo 都在三个系统上发布，头部 Agent 走官方通道，其余走 ACP | 高 | 外部事实已核实；对 OC 是否可行纯属推断 | 不冲突，全部发生在用户机器上的托管组件里。但选哪条路需要创始人决定，见第五节 |
| 9 | **在客户端里填 `user@host` 添加服务器，由客户端代为安装和登记** | 无桌面服务器不再需要终端、粘贴带码命令、回答问题 | T3 桌面端代管 SSH：填主机，它在那边启动或复用服务并做端口转发 | 中到高 | 已核实 | 不冲突，符合 ADR 0166"用户不再看到安装命令和终端问答"的方向 |

第 1 条的具体所指：客户端把"进程 1.5 秒后还在"当作已开启；引擎起不来时驱动器每 60 秒重试，页面却一直显示"托管中"（`frontend/client/host/lib/hosting.cjs:237-239`，`autopilot/oc_autopilot/driver.py:145-157`）。同一页的工具栏写着"OC 不启动任何 Agent"，托管说明却写着 OC 会"启动这里已经安装并登录的 Agent"（`running-surface.tsx:85` 对 `machines.tsx:64`）。疑似缺陷是：驱动器登记机器时仍传 `detail` 参数，而该工具已不接受它；如果 MCP 层拒绝未知参数，机器登记会失败，这台电脑就不会出现在"托管中的电脑"里（`autopilot/oc_autopilot/oc.py:230` 对 `oc_app/capabilities/work/claim.py:17-26`）。这一条只是文档与代码对不上，没有运行过。

第 8 条值得展开，因为它正是 ACP 该出现的地方。OC 的引擎接口很小，只有就绪、开会话、发消息、停止、查状态几个动作，目前唯一的实现是 Omnigent（`autopilot/oc_autopilot/engine/base.py:43-50`）。交接文档自己写了退路：Omnigent 在 Windows 上跑不起来，就照这个接口另写一个轻驱动。外面的工具给出了三种成形的写法。

第一种是 **ACP over stdio**：一个适配器覆盖约 50 个 Agent，权限请求是带类型的消息，可以直接变成"等你"的事项；官方注册表提供每个 Agent 的启动配方（[ACP Registry RFD](https://agentclientprotocol.com/rfds/acp-agent-registry.md)）。第二种是**头部 Agent 走厂商自己的通道**：Claude 用 Agent SDK 或无头的 stream-json 模式，Codex 用 app-server，功能最全但每家要单独维护。第三种是**把原版 CLI 放进终端里跑**，状态从钩子或终端信号读，这是多数工具的做法，因为它完整保留用户的登录和订阅（[Paradev README](https://github.com/ParadevAI/Paradev)，[cmux README](https://github.com/manaflow-ai/cmux)）。

选型前有四个注意点。第一，**Claude 订阅计费的说法互相冲突**：2026 年 2 月 Anthropic 把订阅令牌限制在 Claude Code 和 Claude.ai 内，Zed 在 5 月说"终端线程是在 Zed 里继续用现有 Claude 订阅的唯一办法"；而 T3 说自 v0.1.7 起消耗速度和 Claude Code 一样，Paseo 说计入正常套餐额度（[The Register](https://www.theregister.com/2026/02/20/anthropic_clarifies_ban_third_party_claude_access)，[Zed terminal threads](https://zed.dev/blog/terminal-threads)，[T3 FAQ](https://github.com/pingdotgg/t3code/blob/main/docs/user/faq.md)，[Paseo Claude Code](https://paseo.sh/docs/supported-providers/claude-code)）。笔记没有核对 11 月的现行政策。第二，Codex app-server 文档里有一句认证"从未被允许用于商业或托管服务"，笔记标注了适用范围需要重读原文（[Codex App Server](https://learn.chatgpt.com/docs/app-server.md)）。第三，ACP 还在快速变动，要同时支持 v1 和 v2；无人值守时权限请求没人答就会一直卡住，需要托管组件自己兜底。第四，很多注册表里的 Agent 靠 `npx` 或 `uvx` 启动，机器上得有 Node 或 uv。

至于"看不到它在干什么"：OC 只显示任务和租约，默认 300 秒一句进度，这是有意的边界。不越界也能改善的是让驱动器在状态变化时立刻写一句，比如已开工、在等确认、已重启第几次，而不是只等 Agent 自己汇报。OpenAI 的 Symphony 走的是和 OC 相近的路：不给会话界面，要求 Agent 交"工作证明"（CI 状态、评审反馈、演示视频）再由人验收（[Symphony README](https://github.com/openai/symphony)）。OC 已有的"先交证据再提交"是同一个方向，值得坚持。

## 看着诱人但不该借的七件事

**做成会话驾驶舱**，也就是实时对话流、内嵌终端、逐轮差异审阅、worktree 管理。这是 T3、Paseo、Orca 的本体，也是它们被夸得最多的地方。但它和"OC 展示任务与租约，从不展示 Agent 的会话"直接冲突，而且这是一条最拥挤、淘汰最快、厂商自己也在下场做的赛道。

**OC 自己跑定时、触发器和工作流**。T3 的 Workflows、Paseo Hub、Orca 的"PR 打开时触发"都很吸引人（[T3 Workflows](https://github.com/pingdotgg/t3code/blob/main/docs/user/workflows.md)，[Paseo Hub](https://paseo.sh/docs/hub)）。与"OC 不跑循环、不跑日程"冲突。可借的只有 Paseo Hub 的分工思路：上层只决定"什么时候"，执行永远在用户自己的机器上。

**内置一个 Agent 或替用户调模型**。AionUi 自带 Agent 所以不装 CLI 也能用，Paseo 的语音模式背后藏着一个用户自己的 Agent 会话。与"OC 不调用模型"冲突。

**让 Agent 全权指挥 Agent**。Paseo 的 MCP 工具让一个 Agent 能创建别的 Agent、替它回答权限请求。Paseo 自己都把这组工具默认关闭，并声明工具过滤"不是安全边界"（[Paseo MCP](https://paseo.sh/docs/mcp)）。OC 的中控"只说话和派活、从不干活，外部内容只是数据"是更稳的设计，不该松。

**组织架构图和一堆角色**。Paperclip 的 CEO 与预算、Gas Town 的市长、见证人、执事、精炼厂，都是在增加概念。Gas Town 光安装就要五个前置依赖和八条左右的命令（[Gas Town README](https://github.com/gastownhall/gastown)）。这与"把概念收到最少"的目标相反。多 Agent 的研究也不支持盲目加层：Cursor 的结论是"最好的系统往往比你想的简单"，规划者派活、干活的互不协调（[Cursor blog](https://cursor.com/blog/scaling-agents)）。OC 现在"一个中控加若干干活的"已经是这个形状。

**自建中继、手机 App 和扫码配对**。这是 T3 Connect 和 Paseo relay 的招牌，但它意味着长期运营一项中继服务。T3 自己说中继"暂时免费"，账单受不了就会改；远程访问也正是这类开源工具收费的地方。这超出了自动化页的范围。

**账号自动切换**。T3 明确拒绝做，理由是会让用户面临被厂商封号的风险。

顺带一条：手工拖拽的规划看板已经随 Vibe Kanban 退潮，还留着看板的工具，列都是从真实状态算出来的。

## 只有创始人能定的六个问题

**一、要不要让托管的电脑顺便"养"一个中控。** 外面的主 Agent 几乎都只是用户自己那个 Agent 的又一个会话，外加几把控制工具。对 OC 来说，这能让只有 Claude Code 或 Codex 的用户也有中控，是"支持更多 Agent"里最大的一步；今天这类用户既没有应用内的无人值守办法，也没有天然的中控人选。**但它与 ADR 0164 冲突**（普通 Agent 不自我唤醒，只有托管才自己领活），也要和席位的权限上限对齐（中控不能领任务、不能改项目）。需要创始人决定。

**二、Windows 与 Mac 的引擎走哪条路。** 继续等 Omnigent 原生可用，还是照现有接口写第二个引擎；写的话选 ACP、厂商原生通道还是终端包装。这同时决定 OC 对 Claude 订阅计费风险的态度，而这一点的证据目前互相矛盾。它不与已定边界冲突，但是投入最大的一项。

**三、要不要在 OAuth 之外开第二扇门。** 笔记建议给 OAuth 较弱的 Agent（PicoClaw、ZeroClaw 一类）一个静态令牌，再给 Hermes 这类"脚本先探一下、没事就不唤醒模型"的 Agent 一个零成本的"有没有我的事"查询地址。**两者都与"Agent 只经 OAuth、接入就是一条 MCP 连接"冲突**（ADR 0168）；接入合同还把"定时任务或钩子"列在"不需要"里。收益是多几个长尾 Agent 和更省钱的高频轮询。

**四、托管会话向用户开到多深。** 在 OC 里直接回答权限确认、给一个只读的会话视图，都是外面工具的标配，也都**触及"OC 只展示任务与租约，不展示会话"的边界**。只把"它卡在确认上"变成一条消息不越界；再往里走需要决定。

**五、托管电脑上的本地定时要不要给界面。** 这个机制在代码里已经存在，只能用命令行（`autopilot/oc_autopilot/cli.py:468`）。给它界面，就是在产品里承认"这台电脑会按时自己建任务"，**与"OC 只记录、不执行也不触发"的口径需要对齐**。同类问题还有"从 Agent 历史里自动找项目文件夹"：T3 这么做体验很好，但 ADR 0166 规定路径不经过页面。

**六、先点名并实测哪几个常驻 Agent。** 设计文档点名的是 Muse、Grok Bot、Hermes，现成的唤醒插件是 WorkBuddy、Grok Bot、DuMate，文档证据最扎实的却是 OpenClaw 和 Hermes。三份名单对不上，需要定一个"首批正式支持"的顺序。连带的还有交接文档里悬着的 R10：有了中控之后，页面上"交给 Agent"那句话到底对谁说。

## Conclusion

这次调研改变的认识有两条。其一，"OC 守 ACP"是个误会，但方向没走错：常驻 Agent 连进来这件事，业界并没有比"MCP 加 OAuth 加 Agent 自己定时来取"更通用的做法，OC 缺的不是协议，而是把这条路铺平的最后几步——一句话、一次同意、一份按 Agent 的定时配方、一个说真话的状态。其二，外面那些工具的顺滑，大半来自它们"自己启动 Agent"这个前提；OC 选了"Agent 是用户自己的，OC 不启动它"，就得接受中控这一半永远多一次"去 Agent 那边说句话"，能做的是把三次压成一次。

托管那一半正相反，OC 和它们站在同一个前提上，差距是实打实的：平台覆盖、就绪信号、开机自启、权限确认。ACP 如果要进 OC，应该从这里进，作为 Omnigent 之外的第二个引擎，而不是作为连接协议。眼下最便宜也最要紧的一步，是拿 OpenClaw 和 Hermes 把现有中控流程真跑一遍：设计文档给自己定的"第零阶段"前提从未关闭，本报告的每一条排序都可能被那一次实测改写。
