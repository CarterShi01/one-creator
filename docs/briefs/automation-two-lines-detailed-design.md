# 自动化的两条线：详细设计

> 状态：详细设计，方向与五项决定已由创始人确认（2026-11-24）；未实现。
> 概要与对照见 [设计概要](automation-two-lines-design.md)；第 0 步（真实 Agent 验证）见
> [第 0 步交接](automation-two-lines-step0-handoff.md)。
> 基于 master `c02231a93` 的代码阅读。文件与行号是那一版的位置。
> 证据限定：没有任何一条在真实 Agent 上运行过。凡标"待第 0 步"的内容，以第 0 步报告为准，
> 报告与本稿不一致时改本稿。
> 决策记录（ADR）在第 0 步通过、开始实现时写，编号前先 fetch。

## 〇、已确认的决定与本稿新增的三处

已确认（概要第七节）：

1. Omnigent 整体退出，托管引擎换成 ACP；验证通过后直接删除，不并存。
2. 定时成为 OC 里可改的数据；OC 不为它设计时器，到点与否在被取时算出。
3. 托管会话的权限确认在消息里回答；OC 只展示那一个问题，不展示会话。
4. 本期不做"托管的电脑养一个中控"。
5. 租约侧 `resident` 改名 `hosted`，`autopilot/` 改名 `hosting/`，不留别名。
6. "统一的会话"= 用户只在中控自己的聊天窗口里说话；OC 不做聊天界面，只留处理记录。

本稿在细化时新增三处小决定，按"推荐即采用"写入，若不同意请指出：

| # | 新增 | 理由 |
|---|---|---|
| N1 | 定时到点**默认直接成为一个任务**，每条定时可改成"到点先问我" | 概要里写的是"没有中控时到点成为一条等你的消息，你点一下"。那样没有中控的用户每次都要点，定时等于没用。定时是用户自己明确设的，不需要再判断一次 |
| N2 | 任务模式的名字从「自动驾驶」改成「托管」，界面上只剩一个词 | 现在"自动驾驶任务由开启了托管的电脑领取"要学两个词才懂一件事 |
| N3 | 权限确认分三档，默认中间一档：`每次都问我` / `改项目里的文件不问，其余问我` / `都不问` | 每条命令都问会刷屏，全不问对新用户太险；ACP 的工具调用带种类，能做这个区分（待第 0 步） |

## 一、统一词汇

界面上只用左列。右列的词不再出现在主视图里（可留在详情或数据来源里）。

| 用 | 含义 | 不再用 |
|---|---|---|
| 中控 | 替你盯着的那个常驻 Agent | 席位、router、常驻（指托管时） |
| 值守 | 中控在按时回来 | 签到、check-in、在线 |
| 托管 | 这台电脑上的 OC 替你启动 Agent 干活 | 自动驾驶、Autopilot、resident、机器、hand |
| 托管的电脑 | 开启了托管的电脑 | 机器、主机、Host |
| 等你 / 等中控 / 在做 / 排队 / 已结束 | 一件事现在等谁；消息和任务用同一组 | 执行中、等待领取、租约状态 |
| 定时 | 到点要做的事 | 自动化定义、Automation、cron |
| 消息 | 需要有人知道或决定的一件事 | 通知、事件 |
| 说明书 | 你写给中控的话 | definition |

代码与 Agent 读的文字用英文：`router`（中控）、`hosted`（托管）、`schedule`（定时）、`message`。

## 二、托管

### 2.1 Agent 目录

一份数据，`hosting/agents/catalog.json`（随组件与服务端同版发布；服务端经 `/api/setup` 给页面）。
它取代四份写死名单（`autopilot/oc_autopilot/engine/omnigent.py:51-69`、`config.py:19-20`、
`frontend/client/host/lib/hosting.cjs:30-31`、`distribution/bundle/setup.py:27-38`）。

```json
{
  "schema": "oc.agent-catalog/1",
  "agents": [{
    "id": "claude",
    "name": "Claude Code",
    "icon": "claude.svg",
    "registry_id": "claude-agent",
    "hosting": {
      "detect": ["claude"],
      "launch": {"kind": "adapter", "package": "claude-agent-acp", "args": []},
      "install_hint": "…一条可复制的安装命令…",
      "login_hint": "claude /login"
    },
    "connect": {
      "lines": ["claude mcp add --transport http oc {endpoint}"],
      "then": "然后在 Claude Code 里输入 /mcp，选择 oc，在浏览器里同意一次。"
    },
    "resident": null
  }]
}
```

| 字段 | 规则 |
|---|---|
| `id` | OC 内的稳定名，也是任务里"指定 Agent"的值 |
| `registry_id` | ACP 官方注册表里的 id；CI 检查它仍在注册表快照里 |
| `hosting.detect` | 在 PATH 里找的可执行文件名；找到即"已安装" |
| `hosting.launch.kind` | `cli`：已装 CLI 自己的 ACP 命令（`command` + `args`）；`adapter`：随组件带的适配器 |
| `hosting.install_hint` / `login_hint` | 只用于显示和复制；OC 不执行安装 |
| `connect` | 接入 OC 的命令或那句话；`null` 时用通用的一句话 |
| `resident` | 能当中控时给出：`schedule_recipe`（"每 5 分钟回来"在它那边怎么说）、可选 `wake`（形态名）；`null` 表示不作为中控推荐 |

首批条目（launch 命令与 `resident` 配方均待第 0 步逐条核实后填入，本稿不凭记忆写）：

| 用途 | 条目 |
|---|---|
| 托管 | Claude Code、Codex（适配器）；OpenCode、Gemini CLI、Cursor、Copilot CLI、Qwen Code、Kimi、Goose、Kiro（各自 CLI 的 ACP 模式） |
| 中控 | OpenClaw、Hermes |

目录里没有的 Agent：托管不支持；接入与中控仍可用通用的一句话。
界面只按条目声明的字段渲染，不出现 `if (agent === "codex")` 这类分支。

### 2.2 AcpEngine

位置 `hosting/oc_hosting/engine/acp.py`，实现现有引擎接口（`engine/base.py`）。接口加一个动词、
`SessionState` 加一个字段，其余不变：

```python
class Engine(Protocol):
    def ensure_ready(self) -> None: ...
    def open(self, spec: SessionSpec) -> str: ...
    def send(self, ref: str, text: str) -> None: ...
    def answer(self, ref: str, request_id: str, choice: str) -> None: ...   # 新
    def stop(self, ref: str) -> None: ...
    def state(self, ref: str) -> SessionState: ...
    def find(self, labels: dict[str, str]) -> str | None: ...
    def describe(self) -> dict: ...

@dataclass(frozen=True)
class SessionState:
    status: str            # running | idle | waiting_input | failed | gone
    activity: str = ""
    detail: str = ""
    request: dict | None = None   # 新：{id, title, kind, options:[{id, label, kind}]}
```

**实现方式。** 用标准库写一个 ACP 客户端（stdio 上按行分隔的 JSON-RPC 2.0），不引入官方 Python SDK：
组件一直是纯标准库，受保护发布要把它编成原生库，多一棵依赖树会让三个系统的打包都变重。
"站在标准上"由两件事保证：消息形状用官方 `schema.json` 做一致性测试（快照进仓库）；
第 0 步用真实 Agent 验证。官方 SDK 只在测试里当对照。只实现 v1；连接时声明 v1。

**进程模型。** 一个会话一个 Agent 子进程，一条读线程把收到的消息归并成状态。
组件退出时子进程一起结束（与现在"关 stdin 即交回"一致）。

| 动词 | 做法 |
|---|---|
| `ensure_ready` | 按目录探测；对每个已安装的 Agent 启动一次、`initialize`、读 `agentCapabilities` 与 `authMethods`、关闭。结果缓存到组件状态，带探测时间 |
| `open` | 启动 → `initialize`（声明不提供文件系统与终端能力，Agent 用自己的工具）→ 若回 `auth_required` 则状态 `failed/needs-auth` → `session/new`（`cwd` = 工作目录；`mcpServers` = OC 的 `/mcp` 加托管凭据头）→ `session/prompt`（首条消息）。返回本地会话号 |
| `send` | `session/prompt`。上一轮未结束时先排队，结束后发 |
| `answer` | 应答挂起的 `session/request_permission`，`choice` 是选项 id |
| `stop` | `session/cancel`，2 秒后结束进程 |
| `state` | 见下表 |
| `find` | 读组件状态里的 `标签 → 会话号`；进程已不在时返回 `None`（驱动器走已有的重开路径；Agent 声明 `loadSession` 时重开用 `session/load` 接回原会话） |

状态归并：

| 收到 | 状态 |
|---|---|
| `session/prompt` 已发出、未返回 | `running`；每条 `session/update` 改写 `activity`（取最近一条的种类与标题，不存内容） |
| `session/prompt` 返回 `end_turn` 等正常结束 | `idle` |
| 挂起的 `session/request_permission` | `waiting_input`，`request` 填问题、工具种类与选项 |
| 进程退出、协议错误、`auth_required` | `failed`，`detail` 为闭集：`needs-auth` / `agent-exited` / `protocol-error` / `launch-failed` |
| 本地无记录 | `gone` |

**把 OC 传给 Agent。** `session/new` 的 `mcpServers` 里传 HTTP 形式的 OC 地址与托管凭据头。
Agent 不声明支持 HTTP 形式 MCP 时，改传一个 stdio 形式的转发器 `oc-hosting mcp-bridge`
（组件自带，把 stdio 转到 OC 的 `/mcp`）。哪些 Agent 需要转发器：待第 0 步。

**登录。** 引擎不做登录。`needs-auth` 由页面显示成"需要登录"，按钮打开系统终端运行
`login_hint`（或 `authMethods` 里 terminal 类型给出的命令）。OC 不保存、不经手厂商凭据。

**Windows。** npm 装的 CLI 是 `.cmd` 垫片，启动要经 `cmd /c` 或解析到真实入口；路径与编码统一 UTF-8。
具体写法待第 0 步。

**适配器。** Claude 与 Codex 的官方适配器随组件发布、固定版本。桌面端用应用自带的 Node 运行时启动
（`ELECTRON_RUN_AS_NODE`）；无桌面的服务器是否要求预装 Node，待第 0 步按适配器的实际形态定。

### 2.3 驱动器的改动

租约循环、轮次、预算、worktree 不动（`driver.py`）。改四处：

**(1) 权限确认。** 现在 `waiting_input` 只会等到停滞再重开（`driver.py:515-518`）。改成：

```
会话 waiting_input 且有 request：
  按本机的确认档位判断（N3）：
    都不问                       → engine.answer(允许)
    改项目里的文件不问           → 种类是读/搜索/项目目录内的修改 → 允许；其余 → 问人
    每次都问我                   → 问人
  问人：
    还没问过这一个 request → OC 的 ask-human（kind="permission"，带问题与选项）
    lease 显示已有回答     → report-progress 取回回答 → engine.answer(对应选项)
    等待期间不计入停滞；超过租约的等待上限 → 交回，原因"等你确认超时"
```

"始终允许"只在这一个会话内有效，随会话结束而失效；不写入 Agent 的全局配置。

**(2) 状态变化即汇报。** 开工、等确认、重开第几次、交回，各写一句 `report-progress`，不只在轮次切换时写。

**(3) 本地定时删除。** `schedules.py`、`cli.py` 的 `schedule` 子命令、登记时的 `schedules` 参数全部删除（见第四节）。

**(4) 提示词。** `prompts.py` 改成英文（Agent 读的文字），去掉"OC 自动驾驶"；内容不变：
通过 `oc` 这个 MCP 连接操作租约、需要人决定用 `ask-human`、按间隔 `report-progress`、交证据后 `submit-task`。

登记参数顺带对齐：驱动器不再传已删除的 `detail`（`oc.py:230`，疑似缺陷，第 0 步先确认是否真的失败）。

### 2.4 应用与组件之间

控制面仍是"一条 JSON 请求进、一条 JSON 出"（`hosting.py`），加两样：

| 新增 | 内容 |
|---|---|
| `run` 的状态行 | 组件在标准输出按行写状态事件：`{"event":"state","state":"starting|ready|degraded|stopping","reason":…}`。应用只显示收到的状态；1.5 秒计时器（`hosting.cjs:237-239`）删除 |
| `agents` 的返回 | 每个目录条目一行：`installed / ready / needs-auth / version-too-low / launch-failed`，带探测时间。开启时自动调用一次，不必用户点"检查" |

`degraded` 的 `reason` 是闭集，页面逐个对应一句话和一个修法：
`no-agent-ready`、`no-project-folder`、`oc-unreachable`、`disk-low`、`daily-cap-reached`。

开机自启：设置项「开机后自动托管」，默认关；实现为系统的登录项启动应用到托盘（各系统的做法在实现时定）。

### 2.5 服务端的改动

| 位置 | 改动 |
|---|---|
| `oc_app/modules/work/policies/task_lease.py:32` 等 | `WAKE_LEVELS = ("hosted", "human")`；`wake="resident"` 全部改 `hosted`；不留别名 |
| `work/claim/register-agent` | 删除 `schedules` 参数 |
| `work/claim/ask-human` | 加可选 `kind`（`question` 默认 / `permission`）；`permission` 时消息详情带工具种类与选项 |
| `distribution/bundle/setup.py` | `_AGENTS`、`AUTOPILOT_AGENTS` 改为读目录；`autopilot_section` 改名 `hosting_section`，去掉产品名与"separate product"的说法 |
| 任务模式 | 存储值不变；显示名改「托管」（N2） |

OC 服务端没有任何 ACP 代码，也不新增任何指向 Agent 的通道。

### 2.6 打包：托管是客户端安装包的一部分

硬要求（沿用并收紧"托管并入应用"的决定）：**托管的全部能力随当前的 OC 桌面客户端一起安装**。
用户装好客户端就已经有它；点「开启托管」时不下载、不安装任何东西，也没有第二个安装包。

| 规则 | 现状 | 改成 |
|---|---|---|
| 组件进安装包 | 只在发布时设了 `OC_HOSTING_BUNDLE` 才放进去（`frontend/client/host/scripts/build-runtime.cjs:61-70`）；没有时照常出包，面板显示"不可用" | 三个桌面系统的正式构建**必须**带组件；缺了发布门禁直接失败（`release-gate.cjs` 第 100 行起"可选"的说法删除） |
| 适配器 | 无 | Claude 与 Codex 的 ACP 适配器固定版本，放在 `resources/hosting/adapters/`，随包签名与校验 |
| 运行时 | 组件自带一份 | Python 与 `resources/runtime` 共用；适配器用客户端自带的 Node 运行时。用户机器上不需要预装 Python 或 Node |
| Agent 目录 | 四处写死 | `resources/hosting/catalog.json`，与组件同版 |
| 联网 | — | 开启与运行托管只访问用户自己的 OC；不访问 ACP 注册表或任何下载地址 |
| 更新 | 随客户端 | 不变：组件、适配器、目录只随客户端版本更新，没有独立的更新通道 |
| "不可用" | 常见（Windows、Mac 全部） | 只剩一种情况：客户端不支持的系统或架构 |

不随包的只有 Agent 本身：Claude Code、Codex 等由用户自己安装和登录，OC 不安装、不更新它们。
目录里用 `cli` 方式启动的 Agent，用的就是用户已装的那个可执行文件，不需要适配器。

无桌面的服务器是同一个组件的独立包（含同样的适配器与目录），由现有的一次性命令安装；它不是主路径。

其余：

- 包改名 `hosting/`，命令 `oc-hosting`。内容：驱动器、AcpEngine、目录、两个适配器。不含 Omnigent。
- 体积：去掉 Omnigent 后预计明显小于现在的 47–56 MB，加上两个适配器后的实际数字待第 0 步量出（A6）。
- 平台：`windows-x86_64`、`macos-arm64`、`linux-x86_64`、`linux-arm64`
  （`deployment/official/autopilot_bundle.py:35` 的矩阵随之扩展并改名）。Intel Mac 跟随客户端现状。
- 与 `resources/runtime` 共用一个 Python 运行时；发布门禁与签名校验已认识 `resources/hosting`
  （`release-gate.cjs:100-171`）。
- 客户端更新脚本检查的持久表清单不受影响：本设计不删这些表的行。

### 2.7 删除清单（托管）

`autopilot/omnigent/` 全部；`engine/omnigent.py`；`schedules.py`；Codex 的固定模型与最小配置开关
（`omnigent.py:71-95`，改由适配器负责）；Copilot 的 SDK 启用路径；界面与文档里的"OC 自动驾驶"。

## 三、中控

### 3.1 接入：一句话加一次同意

**流程。**

1. 用户在「中控」页选一个 Agent，点「复制」。页面同时调用 `POST /v1/automation/seat/intent`
   （记下"下一个来同意的连接要当中控"，30 分钟有效，只对当前登录的人）。
2. 用户把这句话粘贴给 Agent。Agent 加上 MCP 地址并发起登录。
3. 浏览器打开同意页（`oc_app/http_api/oauth.py:335` 的 `_consent`）。页面多两样：
   - 「这是哪个 Agent」：下拉，按客户端名在目录里预选；可改；目录外选"其他"。
   - 「让它做什么」：`干活` / `当我的中控`。有未过期的意向时预选后者。已有中控时写明"会替换现在的中控 X"。
   选「当我的中控」时附一行说明：`它只能读消息、派活、转达你的回答和查看进度，打不开你的项目和资料。`
4. 同意后服务端一次完成：签发授权、把 Agent 种类记在这个 OAuth 客户端上、（选了中控时）设席位。
   Agent 第一次 `check-in` 后页面显示"正在值守"。

同意页是纯表单，不用内联脚本（现有 CSP）。席位仍只由登录的人在浏览器里决定；仍是一条 MCP 连接。

**取消的步骤。** 登记那句话（`after_connect`）与"先登记再设中控"的顺序陷阱消失：种类在同意时记下。
`register-agent` 留给托管的电脑，以及想更新自己种类的 Agent。

**那句话。** 由服务端按目录生成，页面只渲染（接入合同升到 `oc.agent-setup/4`）。通用版：

> 请把你自己接入我的 OC 并替我值守。① 把 {endpoint} 添加为名为 oc 的 MCP 服务（streamable-http），
> 然后发起它的登录，我会在浏览器里同意。② 连上后打开 automation/router，先签到（check-in），再按它的说明处理收件箱。
> ③ 给你自己建一个每 5 分钟运行一次的定时任务，内容是"用 OC 的 automation/router 签到并处理收件箱"。
> 不要向我要密码或 token；哪一步做不到，如实告诉我是哪一步。

目录里有 `resident.schedule_recipe` 的 Agent，第 ③ 步换成它自己的说法和命令（待第 0 步核实后填）。

**已经接入的 Agent 改当中控。** 中控页的候选列表保留「设为中控」按钮，之后给出只含 ②③ 的短句。

**接入合同里的相应改动。** `connect.not_needed` 里的"a scheduled task or hook"只对干活的 Agent 成立；
合同为中控单列一节，写明中控需要一个定时。`hands/adapters/entrypoints.py` 给普通 Agent 的
"不要给自己建定时"不变。

### 3.2 值守：如实显示

席位记录加两个字段：最近 6 次签到时间（用来算间隔的中位数）与由此得出的 `interval_seconds`。
`check-in` 的返回加 `expected_interval_seconds: 300` 与 `measured_interval_seconds`。

健康状态从五个变成六个（`router/domain/model.py:219-230`）：

| 状态 | 条件 | 页面上的话 |
|---|---|---|
| `none` | 没有中控 | 还没有中控 |
| `waiting` | 设了，从没来过 | 已设为中控，它还没来过 |
| `on` | 30 分钟内来过，间隔中位数 ≤ 10 分钟（或还不足 3 次） | 正在值守 · 每 5 分钟来一次 |
| `slow`（新） | 30 分钟内来过，间隔中位数 > 10 分钟 | 在值守，但来得慢：每 30 分钟一次 |
| `absent` | 超过 30 分钟没来 | 中控没有来 |
| `paused` | 用户暂停 | 值守已暂停 |

`slow` 与 `absent` 都带原因和一句可复制的修复话（见 5.3 的文案）。两个时间常量不变（30 分钟、10 分钟）。

给 Agent 读的角色说明（`capabilities/automation/router.py:128-131`）把
"If you can schedule yourself, call check-in every few minutes" 改成明确要求：
建一个每 5 分钟运行的定时来签到并清空收件箱；做不到就告诉用户，因为超过 10 分钟的事会先回到他本人。

### 3.3 在岗时延后推送

现在中控在岗时用户会被通知两次（OC 推一次，中控再说一次）。改成：

| 消息 | 中控 `on` | 中控 `slow` / `absent` / `paused` / 无 |
|---|---|---|
| 紧急 | 立即推送 | 立即推送 |
| 其余 | 不推送，等中控；中控决定"告诉我"时由它在聊天里说；超过 10 分钟未处理 → 推送 | 立即推送 |

"超过 10 分钟未处理 → 推送"由 OC 已有的派发清扫（`oc_app/hosts/service/dispatch_sweeper.py`）顺带检查，
不新增循环。铃铛与红点始终即时，不延后（它们只在用户打开 OC 时可见）。

### 3.4 中控的工具

`automation/router` 从 9 个工具变成 11 个，权限上限的三条路径不变。

| 工具 | 状态 | 说明 |
|---|---|---|
| `check-in` `inbox` `decide` `open-work` `status` `relay-answer` `control` `recall` `definition` | 不变 | `inbox` 的条目多一种：到点且设为"先问我"的定时 |
| `schedules` | 新，只读 | 列出这个人的定时：名称、何时、做什么、下次、上次结果 |
| `set-schedule` | 新 | 新建、修改、暂停、恢复、删除一条定时；必须带 `quote`（用户的原话）；每次留处理记录 |

宿主强制（不靠提示词）：`set-schedule` 没有 `quote` 拒绝；间隔短于 15 分钟拒绝；一个人最多 50 条定时。
`relay-answer` 转达权限确认时同样必须带用户原话（已有规则）。

新增工具后要重新生成的清单按开发机惯例执行（图种子、角色地图、能力清单、契约计数等）。

### 3.5 唤醒（本期只留位置）

席位记录预留 `wake`（形态名 + 地址 + 密钥引用）。界面与发送在后续一期做；现有部署插件路径不动。
轮询永远是底线。

## 四、定时

### 4.1 数据

Automation 模块加第六个组件 `schedules`（与 `reports` 并列；`reports` 继续只存 Agent 上报的记录）。

| 表 | 字段 |
|---|---|
| `automation_schedule` | `id`、所有者、`name`、`what`（做什么，一段话）、`acceptance`（做完的样子，可空）、`project`、`agent`（可空 = 任意）、`machine`（可空）、`trigger`、`timezone`、`mode`（`run` 直接做 / `ask` 先问我）、`state`（`on` / `paused`）、`created_by`（人 / 中控 + 原话）、`last_slot`、`next_due_at` |
| `automation_schedule_run` | `schedule`、`slot`（到点的那一格，幂等键）、`outcome`（`task` / `asked` / `missed` / `skipped`）、`task_ref`、`message_ref`、`settled_at`、`settled_by`（谁来取时结算的） |

`trigger` 是闭集，不暴露 cron 语法：

| 种类 | 例 |
|---|---|
| `daily` | 每天 09:00 |
| `weekly` | 每周一、周四 18:30 |
| `interval` | 每 2 小时（不短于 15 分钟） |
| `once` | 2026-12-01 10:00，一次 |

新表加进迁移尾（`oc_app/bootstrap/retired_schemas.py` 的 `RETIRED_DROPS` 是唯一的迁移尾）。

### 4.2 结算：被取时算出

OC 不为定时设计时器。一个纯函数 `settle(now)` 找出所有 `next_due_at ≤ now` 的定时，对每条：

1. 取最近一个到点的格子作为 `slot`；更早漏掉的格子各记一条 `missed`，不补跑。
2. `mode = run`：建一个托管任务（幂等键 = 定时 + 格子），记 `task`。
   `mode = ask`：发一条消息（类型 `automation.schedule.due`），记 `asked`。
3. 推进 `next_due_at`。

`settle` 在三个已有的读入口里先调用一次，各自幂等：

| 谁来取 | 入口 |
|---|---|
| 托管的电脑 | `work/claim/next-task`（开着托管时每 10 秒一次，所以实际是准点的） |
| 中控 | `automation/router/check-in` |
| 用户本人 | `GET /v1/attention`（打开 OC 时） |

三者都不在时，到点的定时等到下一个人来才结算；页面如实写"上次没人来取，已错过 N 次"。
这就是"OC 不触发"在这里的含义：没有任何一方来，就什么都不发生。

### 4.3 各种组合下的行为

| 有托管的电脑 | 有中控 | 到点后 |
|---|---|---|
| 有 | 有 | `run`：任务直接排上并被领走，结果作为消息经中控告诉你。`ask`：中控先问你 |
| 有 | 无 | `run`：任务直接排上并被领走，结果进消息。`ask`：一条等你的消息，你点「做」 |
| 无 | 有 | `run`：任务在中控签到时建出并排队；页面提示"没有托管的电脑，任务在排队" |
| 无 | 无 | 你打开 OC 时结算；任务排队，等你让某个 Agent 去领 |

由定时建出的任务在任务页写明来源：`来自定时「…」· 每天 09:00`（复用 `GET /v1/automation/task-origin`）。
它们不占中控"每天最多新建 50 个任务"的额度，另有上限：每条定时每天最多 24 次。

### 4.4 接口

| 路由 | 作用 |
|---|---|
| `GET /v1/automation/schedules` | 列表：OC 里的定时 + Agent 那边上报的定时（标明来源） |
| `POST /v1/automation/schedule` | 新建或修改 |
| `POST /v1/automation/schedule/state` | 暂停、恢复 |
| `POST /v1/automation/schedule/remove` | 删除 |
| `POST /v1/automation/schedule/run-now` | 立即做一次（建一个任务，不动 `next_due_at`） |

按"数据 + 动作"的统一抽象，这几项同时登记为「自动化」模块的直接动作，出现在定时页的功能区。

### 4.5 与旧概念的关系

- `domain.yaml` 的不变式"Reports are records only; OC never creates, runs or triggers an Agent's automation"
  保持原样，它说的是 Agent 那边的自动化。新增一条："A schedule is the person's own data; it is settled
  only inside a request someone else made, never by a timer."
- 2026-11-10 的规则相应改写为：OC 不运行、不触发 Agent 那边的自动化；OC 里可以存用户自己的定时，
  但只在有人来取时结算。

## 五、用户体验：整个「自动化」的打磨

### 5.1 六条规则

1. **每页回答一个问题。** 中控：谁替我盯着。消息：什么在等我。执行：谁在干活。定时：什么时候做。
2. **每个状态只有一个主要动作。** 页面上最显眼的按钮永远是"现在该做的那一步"。
3. **状态只说组件或 Agent 真实报告的事。** 不用计时器推断；每个故障带一句"怎么修"。
4. **要对 Agent 说的话，点之前就看得见。** 复制按钮旁直接显示全文。
5. **一组词走到底。** 等你 / 等中控 / 在做 / 排队 / 已结束，在消息、执行、定时、铃铛里含义相同。
6. **没设置的部分不挡路。** 没有中控、没有托管，每一页仍然有用，并指出下一步。

### 5.2 起步条

四个页签下方一条窄条，只在三项没全部就绪时出现，全部就绪后自动消失（可手动收起）。
顺序按依赖：先有人干活，再有人盯着，再定时间。

```
┌───────────────────────────────────────────────────────────────────────────────┐
│ ● 这台电脑已在托管        ○ 设一个中控（可选）        ○ 建第一条定时（可选）     │
└───────────────────────────────────────────────────────────────────────────────┘
```

每项一个状态点加一句话，点了跳到对应页的对应位置。未开启托管时第一项是
`○ 让一台电脑能干活 →`，并且是整条里唯一的强调色。

### 5.3 中控页

**没有中控时：**

```
中控
让你自己的一个常驻 Agent 替你盯着 OC：它读每件进来的事，挑要紧的告诉你，把活派出去。
没有中控也不影响使用，所有事会直接到你这里。

选一个 Agent        [ OpenClaw ▾ ]

把这句话发给它                                                         [ 复制 ]
┌───────────────────────────────────────────────────────────────────────────┐
│ 请把你自己接入我的 OC 并替我值守。① 把 https://…/mcp 添加为名为 oc 的 MCP    │
│ 服务…… ③ 给你自己建一个每 5 分钟运行一次的定时任务……                        │
└───────────────────────────────────────────────────────────────────────────┘
它会打开浏览器请你同意一次，在那一页选「当我的中控」。

已经接入的 Agent：  Hermes · 2 小时前来过                        [ 设为中控 ]
```

**已有中控时（首屏只有状态，说明书折叠在下）：**

```
● OpenClaw 正在值守                每 5 分钟来一次 · 2 分钟前来过
  等你 3      等中控 1      在做 2                    [ 暂停值守 ]  [ 更多 ▾ ]

▸ 说明书（你写给它的话） · 第 4 版 · 昨天 21:10
▸ 它最近做了什么
```

「更多」里是：换一个中控、取消中控。「它最近做了什么」是处理记录的最近 20 条，每条一句话加你的原话。

**各状态的文案（状态行 + 修法）：**

| 状态 | 状态行 | 修法（紧跟其下） |
|---|---|---|
| 等它第一次来 | `已把 OpenClaw 设为中控，它还没来过。` | 显示那句话与复制按钮 |
| 来得慢 | `OpenClaw 在值守，但每 30 分钟才来一次。不到 10 分钟就要处理的事会先到你这里。` | `对它说：「把签到 OC 的定时改成每 5 分钟一次。」` [复制] |
| 没有来 | `OpenClaw 已经 2 小时没来了。这期间的事都直接到了你这里。` | `常见原因：它那边的定时没在运行，或它所在的电脑关了。对它说：「用 OC 的 automation/router 签到，并确认每 5 分钟回来一次的定时还在。」` [复制] |
| 已暂停 | `值守已暂停，所有事直接到你这里。` | [恢复值守] |

去掉的东西：「三步设好中控」的分步标题（现在只有一步）；页面上"设为中控后这个连接只能……"的长说明（移到同意页，
在做决定的那一刻出现）。

### 5.4 消息页

骨架不变（左列表、右详情）。改五处：

1. **筛选的词与全站一致**：`等你`（默认）/ `等中控` / `在做` / `已结束` / `全部`。
2. **能当场回答的，在列表里就能答。** 三类消息在列表行内直接给按钮，不必点开：

```
● 等你  Codex 想运行  npm install                 项目：官网改版 · 任务「换首页图」
        [ 允许一次 ]  [ 这个任务里始终允许 ]  [ 拒绝 ]                    2 分钟前

● 等你  到点了：每周五整理本周进展（先问我）
        [ 现在做 ]  [ 这次跳过 ]                                         刚刚

● 等你  Claude Code 问：首页标题用 A 还是 B？
        [ A ]  [ B ]  [ 写回答… ]                                        8 分钟前
```

3. **详情里把来龙去脉连起来**：`来自定时「…」→ 任务「…」→ 这个问题`，每段可点。
4. **空状态说真话**：`现在没有等你的事。` 下面一行小字：`中控正在值守，另有 1 件在它那里。`
   或 `没有中控：所有事都会直接出现在这里。`
5. **权限确认的详情**只显示：哪个 Agent、哪个任务、想做什么（工具种类加一行原文）、三个按钮。
   不显示会话内容，也不提供"查看会话"。

页头的铃铛「N 件事等你」与本页「等你」的计数是同一个数（已是同一来源 `GET /v1/attention`）。

### 5.5 执行页

**未开启托管（桌面客户端）：**

```
这台电脑                                                                  未开启
让这台电脑上的 OC 替你启动 Agent 干活：它自己领取「托管」的任务，一轮轮推进到验收通过。
用的是这里已经装好并登录的 Agent，不需要安装别的东西。

                                              [ 在这台电脑上开启托管 ]
```

**点了之后，同一块里走完两步（不跳页、不弹层）：**

```
① 这台电脑上的 Agent
   ● Claude Code     就绪
   ● Codex           需要登录                                    [ 打开终端登录 ]
   ○ OpenCode        未安装                                      [ 复制安装命令 ]
   至少要有一个就绪。                                              [ 重新检查 ]

② 让它在哪些项目里干活
   官网改版    →   D:\work\site                                        [ 更换 ]
   ＋ 添加一个项目和它在这台电脑上的文件夹

                                                             [ 完成，开始托管 ]
```

一个都没就绪、或一个文件夹都没选时，「完成」不可点，旁边写原因。

**托管中的常态（一行真话 + 一个动作）：**

```
这台电脑                                                             ● 托管中
2 个 Agent 就绪 · 正在做 1 个任务 · 今天已做 3 个                   [ 停止托管 ]
关掉窗口后 OC 会留在后台继续托管。                     ▸ Agent 与项目   ▸ 设置
```

**需要处理时（闭集，每条一个修法）：**

| 原因 | 状态行 | 动作 |
|---|---|---|
| 没有就绪的 Agent | `托管开着，但没有可用的 Agent：Codex 需要登录。` | [打开终端登录] |
| 没有项目文件夹 | `托管开着，但还没有选项目文件夹，所以不会领任务。` | [添加项目文件夹] |
| 连不上 OC | `连不上你的 OC，正在重试。手上的任务会继续做。` | 无 |
| 磁盘不足 | `这台电脑的磁盘不到 5 GB，暂停领新任务。` | 无 |
| 今天到上限 | `今天已做满 8 个任务，明天继续。` | [调整上限] |
| 这个系统不支持 | `这个版本的 OC 在这台电脑的系统上还不能托管。` | [添加没有桌面的电脑] |

**设置（折叠）：** 同时做几个任务（1–4）；遇到要确认的操作：`每次都问我` / `改项目里的文件不问，其余问我`（默认）/
`都不问`（选它时一行警示：只建议在专用的虚拟机里用）；开机后自动托管。

**其他电脑：** 托管的电脑列表（在线 / 离线、就绪的 Agent、在做什么）与「＋ 添加没有桌面的电脑」。不变，只改用词。

**任务：三态。**

```
等你 1
  换首页图 · Codex · 这台电脑        想运行 npm install               [ 去回答 → ]

在做 2
  整理本周进展 · Claude Code · 这台电脑   正在跑测试 · 1 分钟前
  修登录页 · Codex · 办公室服务器         第 2 轮 · 上一轮没提交 · 12 分钟前

排队 3                                                     [ 暂停全部派发 ]
  …
```

点开一个任务才看到：第几次领取、到期时间、汇报间隔、控制（暂停、转向、停止）。页脚的三个时长说明删除。
自相矛盾的工具栏文案（`OC 不启动任何 Agent`）改为：`任务由托管的电脑领取，或由你让某个 Agent 去领。`

**浏览器里（没有客户端）：** 「这台电脑」一块换成一句话：
`托管需要 OC 桌面应用。在装着 Agent 的电脑上打开它，到这一页开启。` 其余照常。

### 5.6 定时页

**列表：**

```
定时                                                               [ ＋ 新建定时 ]

OC 里的定时
  每天 09:00    整理昨天的会话       官网改版    下次 明天 09:00    上次 ✓ 今天 09:00
  每周五 18:00  写本周进展（先问我）  全部项目    下次 周五 18:00    上次 你跳过了
  每 2 小时     检查线上告警         运维        已暂停

Agent 那边的定时                                     跑在 Agent 自己那边，OC 只显示
  OpenClaw · 每 5 分钟 · 签到 OC
```

**新建（一张表单，四行）：**

```
什么时候     [ 每天 ▾ ]  [ 09:00 ]
做什么       [ 一句话或一段话，会原样交给 Agent                         ]
在哪个项目   [ 官网改版 ▾ ]
到点后       (•) 直接做    ( ) 先问我
                                                       [ 取消 ]  [ 保存 ]
```

「做完的样子」「指定 Agent」「指定电脑」在「更多选项」里，默认不展开。

**空状态：** 一句话加三个可点的例子（点了填好表单）：
`每天早上整理昨天的会话`、`每周五写本周进展`、`每小时检查一次线上告警`。
下面一行：`也可以直接对中控说"每天早上九点……"，它会替你建。`（有中控时才显示）

**一条定时的详情：** 下次、最近 10 次（每次一行：做了哪个任务 → 结果，或"错过：当时没有人来取"）、
[立即做一次] [暂停] [删除]。

**如实的提示（页顶，按情况出现一条）：**

| 情况 | 提示 |
|---|---|
| 有定时，没有托管的电脑，也没有中控 | `现在没有电脑在托管，也没有中控：定时要等你打开 OC 才会排上任务。` [去开启托管 →] |
| 有定时，没有托管的电脑 | `没有托管的电脑：到点的任务会排队，等你让某个 Agent 去领。` |
| 最近有错过 | `过去 24 小时错过了 3 次：当时没有人来取。` |

### 5.7 同意页（浏览器）

```
OpenClaw 请求连接你的 OC

这是哪个 Agent     [ OpenClaw ▾ ]

让它做什么
  ( ) 干活        可以读写你有权限的项目，在你让它去时领任务。
  (•) 当我的中控  只能读消息、派活、转达你的回答和查看进度；打不开你的项目和资料。
                  会替换现在的中控 Hermes。

                                                    [ 拒绝 ]  [ 同意 ]
```

### 5.8 其他页面上的连带改动

| 位置 | 改动 |
|---|---|
| 工作 › 新建任务 | 模式选项改为：`交给托管的电脑` / `我自己安排`。没有托管的电脑时前者下方一行：`还没有电脑在托管。` [去开启 →] |
| 任务页 | 显示来源：`来自定时「…」` 或 `中控按你的话建的：「…」`（后者是已登记未建的 R9） |
| Agent 页 | 接入只剩"一句话或一条命令 + 一次同意"；登记那一步删除。卡片用目录里的名称与图标；种类未知时显示"其他 Agent" |
| 手机首页「等你」 | 同 5.4 的行内按钮，权限确认与到点的定时可以直接点 |
| 铃铛 | 不变 |

### 5.9 删掉的界面元素

「检查这台电脑上的 Agent」按钮（改为自动）；「三步设好中控」；「复制登记指引」；执行页页脚的租约 / 汇报间隔 / 无人领取提醒；
执行页工具栏里与事实相反的那句；所有「自动驾驶」「OC 自动驾驶」字样。

## 六、接口与数据变更清单

| 类别 | 变更 |
|---|---|
| 新表 | `automation_schedule`、`automation_schedule_run` |
| 改表 | `automation_seat` 加签到时间序列与 `wake`（预留）；OAuth 客户端记录加 `agent_kind` |
| 新 HTTP | `POST /v1/automation/seat/intent`；4.4 的五个定时路由 |
| 改 HTTP | `GET /v1/automation/overview` 加间隔与 `slow`；`/api/setup` 升 `oc.agent-setup/4`（目录、中控一节、托管一节改名） |
| 新 MCP 工具 | `automation/router/schedules`、`automation/router/set-schedule` |
| 改 MCP 工具 | `work/claim/register-agent`（`wake` 取值改名、删 `schedules`）；`work/claim/ask-human`（加 `kind`）；`automation/router/check-in`（返回间隔） |
| 新消息类型 | `automation.schedule.due`；内置分类加「定时到点」，默认"先问我" |
| 改同意页 | Agent 种类 + 让它做什么 |
| 组件 | 包改名；AcpEngine；目录；状态行；删 Omnigent 与本地定时 |
| 客户端 | `hosting.cjs` 读状态行、去计时器、去写死名单；开机自启；打开终端登录 |
| 前端 | 第五节的四页 + 同意页 + 连带改动 |

Hermes（测试用的中控）与 OC 要一起升级；现有数据都是测试数据，不做迁移。

## 七、验证

| 层 | 检查 |
|---|---|
| ACP 客户端 | 对官方 `schema.json` 的一致性测试；一个假 Agent（标准库脚本）覆盖：正常一轮、权限请求、`auth_required`、进程中途退出、`session/load` |
| 驱动器 | 现有 `test_driver.py` 改用假引擎的新字段；新增三档确认策略、等待确认不计停滞、超时交回 |
| 定时 | `settle` 的幂等、漏格记 `missed`、三个入口各自触发且不重复、15 分钟下限、每日上限 |
| 中控 | 意向 → 同意 → 席位；六个健康状态的边界；`set-schedule` 无原话被拒；延后推送的三种情况 |
| 架构 | `check_automation` 的组件 import 方向加入 `schedules`；Agent 读的文字为英文的守卫 |
| 界面 | 四页在"都没设 / 只有托管 / 只有中控 / 都有"四种组合下的截图；客户端托管面板的五种降级状态 |
| 真实环境 | 测试机：第 0 步清单 + 实现后的一轮端到端（实现交接里另列） |

## 八、实施分包

第 0 步通过后才开始。每包可独立合并；顺序即依赖。

| 包 | 内容 | 前置 |
|---|---|---|
| P1 | 改名（`hosted`、`hosting/`、「托管」）与文案清理，不改行为 | 无 |
| P2 | Agent 目录 + `/api/setup` v4 + 页面改读目录 | P1 |
| P3 | AcpEngine + 假 Agent 测试 + 组件状态行 + 客户端去计时器 | P2、第 0 步的 Agent 事实 |
| P4 | 执行页改版（开启流程、三态、降级状态）+ 三个系统的打包：组件、适配器、目录进客户端安装包，发布门禁改为必带（2.6） | P3 |
| P5 | 权限确认进消息（`ask-human kind`、驱动器策略、消息行内按钮） | P3 |
| P6 | 删除 Omnigent 与其打包 | P4 在三个系统上实测通过 |
| P7 | 中控接入（意向、同意页、一句话）+ 健康六态 + 延后推送 | P2 |
| P8 | 定时（表、结算、路由、两个工具、定时页、消息类型） | P1；删本地定时随此包 |
| P9 | 起步条、连带改动、手机首页 | P4、P7、P8 |

P3–P6 是托管线，P7 是中控线，P8 是定时；三条线在 P2 之后可以并行。

## 九、风险与未决

| 风险 | 影响 | 处置 |
|---|---|---|
| Claude 订阅在适配器路线下的计费或条款不允许 | Claude Code 不能走 ACP 适配器 | 第 0 步先查。退路：引擎接口为单个 Agent 换通道（无头模式或终端包装），不影响其他 Agent 与界面 |
| 某些 Agent 不接受 HTTP 形式的 MCP 或不带请求头 | 这些 Agent 领不到任务 | 组件自带 stdio 转发器 |
| 适配器需要 Node | 无桌面服务器要预装 Node | 第 0 步定：随包带运行时，或在添加服务器的步骤里写明 |
| ACP v2 稳定后 v1 被弃用 | 需要升级客户端 | 客户端只有一个文件；届时加 v2，按连接协商 |
| 常驻 Agent 做不到每 5 分钟回来（平台限制或费用） | 中控长期处于"来得慢" | 页面如实显示；该 Agent 不进推荐名单；唤醒一期再补 |
| 定时在没人来取时不结算 | 用户以为会跑而没跑 | 页顶如实提示；开着托管时实际是准点的 |
| 同意页上误选"当我的中控" | 连接被收窄，Agent 打不开项目 | 中控页「取消中控」后连接恢复为普通连接；同意页写明后果 |
| 整套流程从未在真实 Agent 上跑过 | 本稿任何一处都可能被实测改写 | 第 0 步是硬前置 |
