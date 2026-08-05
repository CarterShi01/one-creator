---
id: "0092"
title: "ocgo runner —— 手侧 pull runner:第一方 CLI 驱动 · 声明式升级门 · 装是无条件的、开是两道合取"
status: superseded
date: 2026-08-05
deciders: [founder, architect]
tags: [architecture, execution, runner, automation, autonomy, onboarding, compliance, glue-only]
decision: "把『L3 全自动执行』落成 **`oc run`** —— 既有 `oc` 客户端的一个子命令,跑在**用户自己的机器**上的 pull runner。①【不新增件】复用既有分发链(`GET /oc` 装客户端 · `GET /bundle/<hand>` 拉装备 · `hand_issue` 签 token),**不新增二进制、不新增分发路径、不进 CC slash 命令面**(四命令封顶法不破);runner 随 bundle **无条件安装**,装 ≠ 开。②【协议已有】runner 循环 = `work_next → work_context → 执行 → work_signal`,与人敲 `/work` **是同一个协议**;Hermes Kanban 仍是 Task 的唯一 authority,runner 只是它的另一个客户端,**不引入第二套运行状态**。③【驱动层=第一方 CLI】`driver` 是一等抽象,本轮**只实现 `cli`**:直接 spawn `claude -p --output-format stream-json --verbose` 与 `codex exec --json`,两者的 JSONL 事件流即『agent 内部交互』的上浮源。**ACP(Agent Client Protocol)保留为 driver 插槽但本轮不启用** —— Anthropic 2026-03/04 把订阅 OAuth 的可用范围明确限定在『Claude Code 与 Claude.ai 之内』,而 ACP adapter 的凭证路径厂商未文档化;第一方 CLI 没有这个歧义。④【ephemeral】**一卡一进程,干完即退,永不常驻模型会话** —— 轮询 `work_next` 是 MCP 调用不烧 token,烧的是执行;做成离散会话后,用量画像与人手动 `/work` 同形。⑤【升级门是声明的】WorkItem 的 `autonomy` 档位**编译**成 `--allowedTools` / `--permission-mode`;越界 → 运行中止 → `work_signal(blocked)` → 收件箱。**不做临场判断**(『升级条件必须是声明的』)。⑥【默认关 = 两道合取】机器侧 `~/.oc/runner.yaml` 的 `enabled`(默认 **false**,归机器主人)× 活侧 `autonomy`(默认 **mode-b**,归活的 owner);两道分属不同主体,任一方单独开不动。⑦【归属免费拿到】runner 用的就是这台手的 admission token,token 自 `hand_issue` 签发起即带 principal → 『一 runner 一 principal 凭证』是结构性的,无需额外校验。⑧【不做沙箱】创始人 2026-08-05 明确接受无沙箱执行写代码的卡;代之以三条零成本边界:per-card git worktree · cwd 锚定 `.oc/project` · destructive 命令进 deny 规则。⑨【计费通道可配】订阅 / API key / 云厂商三条路做成配置项而非硬编码 —— 厂商条款 2026 年内已变更两次。⑩【runlog】CLI 事件流本机落盘为 runlog,按需回传(`oc run logs --push`),不默认全量回传(数据驻留,ADR 0091 §6.3)。"
why: "创始人 2026-08-05 的定调:『我把 ocgo runner 这件 L3 搞定了,其他的问题都是在这个场景内包含的,它是终极目标』,并要求『协议 + 开源,glue-only,最低成本,配合现在的用户接入流程一键接入,可配置化、默认先关掉』。四个前提在本次调研中被逐一核实:① **runner 协议已经存在** —— `/work` 的动作序列(`work_next` 领卡+run_id / 执行 / `work_signal` 回报 / `work_alive` 心跳)本身就是标准 runner 循环,人就是现在的 runner,所以全自动化**不需要新协议**;② **接入链已经存在** —— 座舱『添加一台机器』→ `hand_issue(label, engine)` → `curl -fsSL <座舱>/oc | OC_TOKEN=… sh` 已在生产,runner 只是这条链上多带的一个组件,不需要新的一步;③ **事件流是现成的** —— `claude -p --output-format stream-json` 每行一个 JSON 事件(含 `system/init`、`system/api_retry`、hook 事件,以及带 `parent_tool_use_id` 的 subagent 消息,可重建嵌套树),`codex exec --json` 给 `thread.started`/`turn.*`/`item.*`/`error`,**『内部交互及时反馈上层』与 CLAUDE.md 里那个标着待建的 runlog 档,两件事同一个数据源**;④ **计费与合规线已核实**(2026-08-05,以官方文档为准):`claude setup-token` 官方定位为『long-lived OAuth token for CI and scripts』且**明确要求订阅而非 API key**;Anthropic 2026-05-14 宣布 Agent SDK 与 `claude -p` 于 6-15 退出订阅池,**已于 2026-06-15 当天撤回**,两者继续走订阅。真正的封禁线是 2026-03/04 那次:订阅 OAuth **只能在 Claude Code 与 Claude.ai 内使用**,第三方 agent 拿订阅凭证调模型被整体切断(OpenClaw,约 13.5 万实例)。这条线直接决定了 ③ 的驱动层选型:**跑厂商自己的进程 = 线内;让第三方包碰订阅凭证 = 线上**。故本 ADR 把上一轮讨论中倾向的 ACP 降为插槽 —— 它作为『可换执行层』的抽象仍然正确(不锁死),但不该在凭证路径未被厂商文档化之前成为默认。为什么升级门做成声明式而非交互式:`claude -p` 的权限模型本来就是**前置声明**(`--allowedTools` / `--permission-mode`,越界即中止),这与 ocgo 讨论稿 §6 自己立的判据『升级条件必须是声明的,不是临场判断的』(对标 GitHub Actions `environment:` 与 Temporal 的 HITL activity)逐字吻合 —— 交互式权限请求反而会把 runner 推回『什么都问』或『什么都不问』那两个坏结局。为什么装是无条件的:创始人明确否掉了接入对话框上的勾选框(『把这一步省了,全部都装都带』)—— 判据是接入流程的步数不能因为一个默认关闭的组件而增加;未启用的 runner 就是几个躺着的文件,成本为零,而『装了但没开』与『没装』对用户是同一种体验。风险接受:无沙箱执行写代码的卡,爆炸半径 = runner 进程的 cwd 与其被授予的工具权限,创始人 2026-08-05 明确接受;缓解是 per-card worktree、cwd 锚定与 deny 规则,以及 `autonomy` 默认 mode-b 使其必须被逐活显式打开。"
design_refs: ["execution-model", "onboarding"]
project: "one-creator"
supersedes: null
superseded_by: "0094"
depends_on: ["0010", "0018", "0048", "0055", "0072", "0081", "0087", "0089", "0091"]
related_to: ["0008", "0009", "0038", "0061"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0094](0094-runner-acp-first-kanban-glue.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0092. ocgo runner —— 手侧 pull runner

> **已被 ADR 0094 取代。** 本 ADR 的 pull runner 拓扑、随 bundle 无条件安装、默认关闭、
> Kanban 单一 Task authority、per-card run、runlog、预算/健康上浮等判断保留;第一方 CLI
> 作为默认 driver、ACP 本轮不启用、CLI JSONL 作为 HITL 标准事件源这些裁定不再有效。

> **一句话(Y-statement)**:在「runner 协议、接入链、事件流三样都已经存在,缺的只是一个循环」
> 的 context 下,面对「怎么把 L3 全自动执行做成最低成本的 glue,而不引入第二套任务系统、
> 不踩订阅凭证的封禁线、不增加接入步数」的问题,我们决定:**把 runner 做成既有 `oc` 客户端的
> 一个子命令,用第一方 CLI 当驱动层,把自治档位编译成声明式权限门**;从而用一层 ~400 行的
> glue 换来 L2c → L3;接受「无沙箱执行写代码的卡」的爆炸半径,拒绝「交互式临场权限判断」
> 这条会让 runner 退化成『什么都问』或『什么都不问』的路。

---

## 1. 四层里只有一层要写

```
Hermes Kanban            队列与真相            已有(ADR 0081:唯一 Task authority)
brain-mcp work_*         runner 协议           已有(work_next/context/signal/alive/report)
────────────────────────────────────────────────────────────────
oc run                   ← 本 ADR 的全部内容    新增 ~400 行 glue
────────────────────────────────────────────────────────────────
claude / codex           第一方 CLI,已登录     已有
```

**判据:能挂在已有件上就别新增件。** 讨论稿曾设想 `ocgo` 是对标 `buildkite-agent` 的独立
常驻二进制;但 `oc` 客户端已经存在(经 `GET /oc` 分发、自装 `~/.local/bin`、烙 `OC_BRAIN`、
`oc join/sync` 已在拉 `GET /bundle/<hand>`)。再造一个二进制 = 第二个分发单元 + 第二条装机
路径 + 第二个要撤销的东西。故 **runner = `oc run` 子命令**。

它仍然不进 CC 的 slash 命令面,**四命令封顶法不破**(`team/core/commands/README.md`)。

---

## 2. 协议:人是现在的 runner

| 人在 CC 里做的 | runner 语义 | 工具 |
|---|---|---|
| `/work` 拿卡 + `run_id` | poll & claim | `work_next` |
| 读上下文 | fetch context | `work_context` |
| 起 subagent 干活 | execute | (驱动层) |
| `work_signal(done/blocked)` | report | `work_signal` |
| 轮询是否被取消 | heartbeat / cancel | `work_alive` |

> **`/work` = 人当 runner,手动跑一圈。`oc run` = 机器当 runner,自动跑循环。
> 同一个协议,两种驱动。**

因此 **runner 不需要任何新后端**,也**不持第二套运行状态** —— Hermes Kanban 仍是唯一
authority(ADR 0081),runner 只是它的另一个客户端。

---

## 3. 驱动层:第一方 CLI(本轮唯一实现)

### 3.1 合规线在哪(2026-08-05 核实)

| 日期 | 事件 |
|---|---|
| 2026-03 / 04-04 | Anthropic 以法律声明 + 服务端封禁,把订阅 OAuth 限定为**只能在 Claude Code 与 Claude.ai 内使用**;第三方 agent 拿订阅凭证调模型被切断(OpenClaw,约 13.5 万实例) |
| 2026-05-14 | 宣布 Agent SDK 与 `claude -p` 将于 6-15 退出订阅池、改走单独月度额度 |
| **2026-06-15** | **当天撤回**。Agent SDK 与 `claude -p` **继续走订阅** |

**结论:`claude -p` 走订阅是第一方支持路径,不是灰区;`claude setup-token` 官方定位就是
「long-lived OAuth token for CI and scripts」且明确要求订阅而非 API key。**

### 3.2 所以驱动层选第一方 CLI,ACP 降为插槽

| 形态 | 判断 |
|---|---|
| 模拟按键操作交互式 TUI | ❌ 自动化给人用的客户端;ADR 0018 已否,继续否 |
| **spawn `claude -p` / `codex exec`** | ✅ 跑的是厂商自己的进程,凭证不经第三方 |
| ACP adapter | ⚠️ 它包的是 Claude Code SDK,厂商**未文档化**其凭证路径;而 §3.1 的线恰好画在「是不是在 Claude Code 之内」 |
| 拿订阅 OAuth 自己调 API | ❌ 正是 04-04 封的那类 |

`driver` 仍做成**一等抽象**(不锁死,执行层随时可换),但本轮**只实现 `cli`**。
ACP 的抽象价值(统一多家 CLI、把权限请求做成协议消息)不被否定,只是**不应在凭证路径
未明确前成为默认**。等厂商文档写清楚,加一个 driver 即可,不动上层。

### 3.3 事件流(= runlog 的数据源,不用另建)

| | 开关 | 事件 |
|---|---|---|
| Claude Code | `-p --output-format stream-json --verbose` | 每行一个 JSON;`system/init`(模型/工具/MCP/插件)、`system/api_retry`(错误分类+退避)、hook 事件;subagent 消息带 `parent_tool_use_id`,可重建嵌套树 |
| Codex | `exec --json` | `thread.started` / `turn.*` / `item.*`(agent 消息、reasoning、命令执行、文件改动、MCP 调用、web 搜索、plan 更新) / `error` |

**「agent 内部交互及时反馈上层」与 CLAUDE.md 里那个标着 🚧 待建 的 runlog 档,是同一个数据源。**
runner 的活只是:全量落盘 + 筛过的转 `work_report`。

---

## 4. ephemeral:一卡一进程

**永不常驻模型会话。**

轮询 `work_next` 是 MCP 调用,**不烧 token**;烧 token 的是执行。做成「有卡才起会话、
干完就退」之后,用量画像是**离散的、按卡的** —— 与人手动敲 `/work` 同形,因为它本来就是
同一件事,只是触发源从手换成了队列。

这同时是对「24/7 自动化负载」的结构性回答:Anthropic 引入周活跃算力上限,正是因为
5 小时滚动窗分不出「一次长会话」与「持续后台自动化」。ephemeral 让 runner 不落在后者那一类。

取消是干净的:`work_alive` 返回 false → `SIGTERM` 子进程 → Claude Code 中止当前 turn、
终止 Bash 进程树、跑 `SessionEnd` hook、以 143 退出。**不是硬杀。**

---

## 5. 升级门:声明式,不是临场判断

ocgo 讨论稿 §6 自己立的判据:

> **升级条件必须是声明的,不是临场判断的。**
> 否则 runner 只有两种坏结局:**什么都问**(等于没自动化)或**什么都不问**(危险)。

`claude -p` 的权限模型本来就是前置声明(`--allowedTools` / `--permission-mode`,
越界即中止),与这条判据逐字吻合。故:

```
WorkItem.autonomy  ──编译──▶  --permission-mode / --allowedTools / --disallowedTools
                                        │
                              运行中撞到未授权动作
                                        ▼
                              CLI 中止(非零退出)
                                        ▼
                     work_signal(blocked, reason="需要 <动作> 的授权")
                                        ▼
                                     收件箱
```

**这顺带收敛了收件箱的完备性问题。** 当 runner 是执行路径,"要人介入"的判据塌成一句话:
**这件活的 autonomy 档位没有授权 runner 干的事**。闭集不再需要穷举定义,它是派生的。

`autonomy` 取值语义仍**复用 ADR 0048 的 Mode A/B,不造新词**;本 ADR 只增加「档位 → 权限
参数」这一层编译规则。

---

## 6. 默认关 = 两道合取,装是无条件的

| 层 | 落点 | 谁有权改 | 默认 |
|---|---|---|---|
| **装** | 随 `oc sync` 进每台手 | repo 声明 | **无条件装** |
| **这台机器开不开** | `~/.oc/runner.yaml` 的 `enabled` | 这台机器的主人 | **false** |
| **这件活给不给自动干** | WorkItem 的 `autonomy` | 这件活的 owner | **mode-b(人驱动)** |

**两道分属不同主体,任一方单独都开不动。**

为什么装是无条件的(创始人 2026-08-05 裁定,否掉了接入对话框上的勾选框):
接入流程的**步数**不能因为一个默认关闭的组件而增加;未启用的 runner 就是几个躺着的文件,
成本为零,而「装了但没开」与「没装」对用户是同一种体验。

为什么不是一个全局开关:全局开关打开之后就全开了。合取让你能先只对一件活、只在一台机器上
放开,风险面精确可控。

---

## 7. 归属:免费拿到

runner 用的就是**这台手的 admission token**,而 token 从 `hand_issue` 签发那一刻起就带
principal(用户维度 W4)。因此:

> **一 runner 一 principal 凭证 —— 跨用户复用登录态在结构上不可能,不需要额外校验。**

这与 ADR 0091 §2「运行期恒有唯一 owner」是同一条规则的自然延伸:runner 是运行期资源。

另外三条硬约束(前两条来自 ADR 0018,第三条是本 ADR 新增):

1. **`oc run` 启动时硬断言 `ANTHROPIC_API_KEY` 不存在**,存在即拒起并打印原因
   —— 该变量存在时 `claude` 会优先按 API 计费。记在文档里挡不住一台机器的环境变量,**必须是断言**。
2. **只走厂商的程序化入口,永不模拟 TUI。**
3. **额度闸**:runner 读本地用量,本周超过声明阈值即自停并上浮到收件箱
   —— 这是升级门的另一个维度,不是新机制。

---

## 8. 明确不做

- **不做沙箱**(见 §9 代价)。
- **不新增 slash 命令**(四命令封顶法)。
- **不新增 Task 真相源** —— Hermes Kanban 仍是唯一 authority。
- **不自己写 CLI 驱动协议** —— 用厂商的 `-p` / `exec` 与它们自己的事件格式。
- **不常驻模型会话。**
- **不做「高危动作二次确认」式的第二套分级**(ADR 0091 §7 已否)。

---

## 9. 代价(已接受)

### 9.1 无沙箱

创始人 2026-08-05 明确要求「自动干写代码的卡,也不要沙箱」。因此当 `autonomy` 被调到允许
自治执行写代码的卡时,**爆炸半径 = runner 进程的 cwd 与它被授予的工具权限**。

架构层面提示已在 CLAUDE.md:「profile 是状态隔离,不是文件系统沙箱……真隔离靠 sandbox /
terminal.cwd 纪律或独立实例。」本 ADR 记录这是**明知的取舍**,不是遗漏。

三条零成本边界(不是沙箱,但把半径收窄且不花任何东西):

1. **per-card git worktree** —— 每张卡在自己的 worktree 里干,不互相踩、不脏主分支;
   这是业界 runner 的标准做法,且 `git worktree` 本来就在。
2. **cwd 锚定 `.oc/project`** —— runner 拒绝在没有锚的目录里起会话
   (锚是既有的唯一 opt-in 真相,见 onboarding §3)。
3. **destructive 命令进 deny 规则** —— `--disallowedTools` 收掉 `rm -rf` 之类;
   注意这是**降低误伤概率**,不是安全边界。

将来若要补真沙箱,Omnigent(Databricks 开源 meta-harness,把 agent 包成沙箱会话 + 策略层)
是一个成熟落点,且它已支持 Claude Code / Codex / Hermes —— **但那是另一个决策,不在本 ADR**。

### 9.2 厂商条款会变

2026 年内已经变更两次(见 §3.1),其中一次是**宣布后当天撤回**。

因此计费通道做成**配置项**:订阅(默认)/ API key / 云厂商三条路都留接口。
政策再翻一次,改的是配置不是架构 —— 这正是 CLAUDE.md「不锁死」那条的应用。

**本 ADR 不构成合规结论。** 实施前应以厂商当日文档重新核实一次,并把核实日期写进产出物。

---

## 10. 四级阶梯(实施节奏)

| 级 | `oc run` 干什么 | 需要什么新东西 | 风险 |
|---|---|---|---|
| **W0** | 只轮询 + 通知,不起会话 | 循环 + 配置 | 零 |
| **W1** | 起 CLI 会话、注入 context,**只读权限**,停在第一次越权 | driver + 事件翻译 | 零 |
| **W2** | 自动干 `hand: hermes` 的卡 | autonomy → 权限编译 | 低(不写代码) |
| **W3** | 自动干写代码的卡 | worktree + deny 规则 | 见 §9.1 |

**W1 是被低估的一级**:它零风险,却砍掉日常最大的摩擦 ——「我知道有活,但要切窗口、
找项目、敲命令、等上下文加载」。它还顺带解决停摆问题:常驻 daemon 天然知道
「有几张卡在等你、等了多久」。

---

## 11. 相关文档

- 实施计划:[`docs/briefs/ocgo-runner-spec-and-plan.md`](../briefs/ocgo-runner-spec-and-plan.md)
- 前身讨论稿:[`docs/briefs/full-automation-runner-ocgo-discussion.md`](../briefs/full-automation-runner-ocgo-discussion.md)
- 自治档位的来处:[`docs/briefs/usage-depth-and-command-surface-spec-and-plan.md`](../briefs/usage-depth-and-command-surface-spec-and-plan.md)
- 设计章节:[`execution-model.md`](../design/execution-model.md) · [`onboarding.md`](../design/onboarding.md)
- 依赖决策:0010(run-id 与 cancel 通道)· 0018(移动/远程驱动的计费判据)· 0048(严格度随自治度)·
  0055(分发端点)· 0072(准入 token)· 0081(Hermes 单 authority)· 0087(一活一板)·
  0089(规划权)· 0091(认证是唯一权限边界)
