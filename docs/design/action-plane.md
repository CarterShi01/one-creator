---
doc: design
title: "行动面 — 双向上下文编译器的输入端:主动 Action × Hermes Gateway 运行时 × Notebook 四接点"
status: draft
summary: "Cockpit 此前只有输出端(把无界系统状态压缩成人能看的 exception-first 摘要),缺输入端;行动面补上放大端——把人的一句模糊话编译成 agent 能吃的保真上下文。三层模型 L0 工具/L1 行动/L2 会话;推理编排交给 Hermes Gateway 的 /v1/runs + SSE + approval 并经 brain-mcp 中继(Gateway :8643 只在内网);A 原生操作保留直连,B Action Chat 与 Hermes WebUI 的 run 交互同构,写操作在 Chat 内经 runtime HITL 后调用 Brain typed mutation;Notebook 以读/写/觉/浏览四接点接入。"
canon: action-plane
adrs: ["0005", "0033", "0071", "0072", "0079", "0081", "0082", "0088", "0090"]
last_reconciled: "2026-08-13"
---

# 行动面(Action Plane)

> 🟡 **draft — 骨架已落地,细化仍在写。**
>
> 三层模型与契约已存在于代码:`ActionFlowDescriptor`(`cockpit/contract/action-flow.ts:52`)、
> `NAV_KEY: act`(`cockpit/contract/surface.ts:3`)、capture 写路
> (`cockpit/contract/notebook.ts` + `cockpit/panel/src/actions/capture.ts`),中继也已接上后台。
> 仍标 draft 是因为本章后半各节尚未逐条与代码对账。
>
> **中继目标 Hermes Gateway 在 `:8643`**(`brain-mcp/domains/agent/gateway_client.py`)。
> 本章 §5.3 逐字引用的 compose 注释里写的 `:8642` 是另一个 profile 的 gateway ——
> 两者同样不发布端口,§5.5 的拓扑取舍不依赖具体端口号。

## 0. 一句话

**Cockpit 是一台上下文编译器,此前只装了压缩端(系统 → 人);行动面是它的放大端(人 → agent)。
被动面把无界系统状态压成一眼可决的异常,主动面把一句模糊意图放大成意图最显著的结构化上下文;
两者方向相反,所以必须是两个面。**

---

## 1. 第一性:同一台编译器,两个方向

[`CLAUDE.md`](../../CLAUDE.md) 的使命段落说:OC = 一台**上下文编译器** —— 给定接收者(人 or agent)
+ 任务,编译出恰好保真、恰好不淹的上下文。

这句话有两个方向,过去只实现了一个:

| | 面 | 编译方向 | 接收者 | 失败模式 |
|---|---|---|---|---|
| **被动** | 消息甲板(`home`) | **压缩** 无界系统状态 → exception-first | **人**(带宽固定,要"少") | 淹没 |
| **主动** | **行动面**(`act`) | **放大** 一句模糊话 → 结构化、意图最显著 | **agent**(给太少会跑偏) | 跑偏 |

被动面回答「**现在什么事需要我**」,主动面回答「**我现在想干一件事,它怎么落进 OC**」。

### 1.1 为什么不能合并

不是审美问题,是**三条硬约束方向相反**:

| | 被动面 | 主动面 |
|---|---|---|
| 交互形态 | 一次性、无状态(看→决→关) | 多轮、有状态(澄清→草稿→确认) |
| 时间尺度 | 实时(有 severity) | 长周期(可跨周) |
| 空间需求 | 窄(列表 + 四字段) | 宽(需要 canvas 放草稿) |
| 谁发起 | 系统 | 人 |

把多轮草稿塞进窄列表、或把 exception 列表塞进全屏 canvas,都是拿一个面的约束去杀另一个面。

### 1.2 行动面补的是「意图维度」

Cockpit 现有 11 个视图全是**对象维度**(goal/project/team/infra/records/workitem),`messages` 是
**事件维度**。缺的是**意图维度** —— 今天你想干一件新事,必须自己知道该去 11 个视图里的哪一个、
并且已经会说 OC 的黑话。这是一道对创始人自己的摩擦税。

**行动面不是"bot 的页面",是 OC 的入口(intake)。** Bot 只是它的执行机制。

---

## 2. 命名

| 层面 | 取值 | 理由 |
|---|---|---|
| 展示名 | **行动 / Action** | 与「消息」对仗;和 Action 专栏同名,概念自洽 |
| `NAV_KEY` | `act` | ⚠️ 契约层**不能裸用 `action`** |
| 契约类型 | `ActionFlowDescriptor` | 同上 |

`action` 在 oc-cockpit 契约里已被占用三处,裸用会造成三义歧义:

| 已占用 | 位置 | 含义 |
|---|---|---|
| `UiActionCall` | `contract/ui-action.ts` | 浏览器效果(navigate / select-object / apply-filter / reveal-evidence) |
| `MessageAction` | `contract/cockpit.ts` | 消息上的放行按钮(approve / unblock / reject / open) |
| `kind: "action"` | `contract/semantic.ts` | 语义目录里的"系统动作"卡 |

---

## 3. 三层模型

```text
L2  会话 Session      长周期容器 · 可挂靠对象 · 有历史
     └─ L1  行动 Action     引导流程 = prompt + skill + 编排,必须有出口
          └─ L0  工具 Tool      原子能力,权限只在这一层
```

**每一层只是下一层的编排。** 三条推论:

1. **「记录杂思」不是一种写** —— 它是 `notebook.write`(L0)最薄的一层包装。`note_kind` 是**工具的
   参数**,不是行动的属性。「上浮结论」「idea 存档」调的是同一个 L0 工具,只是引导不同。
2. **一个 session 里可以跑多个 Action** —— 你聊着聊着决定新建项目。所以 Action 不是 session 的
   类型,是 session 里的一次调用。
3. **权限审计只在 L0 做。** Action 长到 50 个,攻击面也不涨一分 —— 它们只能从那几把 L0 工具里挑。

### 3.1 三条铁律

#### ① 出口契约:没有落点的 Action 不许存在

每个 Action 必须在定义里声明它提交到哪个 L0 写工具。跑完什么也没落盘 = 那次就是失败。

这条防的是最常见的退化:Action 专栏变装饰,人还是在中间那个框里自由聊天,聊爽了关掉,系统里
什么都没发生。落成可机检的断言:**`commits` 非空,或 `advisory: true`,二者皆无 = 构建期报错。**

#### ② canvas 是「未落盘的提案」,不是编辑器

行动面中间那块文档区,是引导过程中逐渐成形的**草稿**,不是能自由开新文档的地方:

- 不能自由新建、不能命名、没有文件树、没有历史
- 终点是 **commit 到出口**,不是「保存」
- 一旦 commit,正文归属立刻转移到私域(notebook / 项目声明 / Backlog Card),cockpit 不再持有

**这条是行动面能不能立住的关键论证** —— 它让「cockpit 不持真相、不做编辑器」这条铁律不破:
canvas 持有的是**尚未成为真相的东西**。

#### ③ 不因为多了入口就多一套写权限

主动面和被动面最终收敛到**同一批写路**:`intent{target}` / board 四动作 / `notebook.write`。
Action 是新的**入口**,不是新的**权限**。

### 3.2 Action 的固定三段

```mermaid
graph LR
  A["① 意图澄清<br/>问最少的问题"] --> B["② 草稿生成<br/>结构化候选 → canvas"]
  B --> C["③ 落点确认<br/>人改+确认 → 既有写路"]
```

- **① 能从 snapshot 推的绝不问。** 在 `projects` 视图点「新建项目」,area / category / 关联 goal
  都该是预填下拉,不是让你打字。**问题数量就是这个面的摩擦,摩擦决定它会不会被用。**
- **② 草稿必须是结构化候选**,不是一段作文。新建项目产出的是 `Intent` 的各字段。
- **③ 复用后台 run 的状态机,不造第二个。** 等人的两种中间态由后台 run 表达,经中继原样透传:
  审批走 `approval.requested` / `approval.resolved`,澄清走 `clarify.requested` / `clarify.resolved`
  (闭集见 [`agent-relay.md`](agent-relay.md) §2.3)。座舱侧不持第二套 run 状态。

### 3.3 契约草案

**已落地**,真相源是 `cockpit/contract/action-flow.ts:52`(下面是它的形状,以文件为准):

```ts
export interface ActionFlowDescriptor {
  schema_version: 1;
  id: string;                  // "notebook.capture" | "project.create" | "idea.appraise"
  label: string;
  domain: SemanticDomain;      // 复用现有九域,不发明新分类
  affinity: NavKey[];          // 在哪些视图置顶
  when: string;                // 一句话:什么时候用它(也是给 LLM 的选择依据)
  runtime: ActionRuntime;      // "panel" | "hermes" —— ★ 显式声明,不靠模型猜(见 §5.5)
  prompt?: string;             // ★ ADR 0088 加:runtime:"hermes" 时必填(构建期断言)
  skill?: string;              // ★ ADR 0088 加:按哪套方法论干(复用 team/core/skills/)
  tools: readonly string[];    // 编排哪些 L0 工具(读+写都在这)
  commits: readonly string[];  // 其中哪些是出口 = tools 里 effect:"write" 的子集
  advisory?: true;             // commits 为空时必须显式声明(纯引导型)
  audiences: readonly SemanticAudience[];  // 取代草案里的 scope;partner 只拿 partner 子集
  direct_commit?: true;        // 零摩擦直提:跳过三段,输入即 commit(只给「记录杂思」这类)
}
```

> **`prompt` / `skill` 为什么必须显式**:L1 行动的定义是「prompt + skill + 编排」。
> 座舱侧不跑模型之后,没有任何东西能把 flow 隐式合成一段 prompt —— 那一环必须在 descriptor 里有落点。
> 它属于**构建期闭集**(§7.1:不可运行时增删改),所以加这两个字段不扩攻击面;
> 前提是永远不给闭集开运行时写入 —— 能运行时注册行动,等于开了一个任意 prompt 注入面。

### 3.4 防菜单地狱

Action 会持续增加,这是最大的长期风险。三道闸:

1. **视图亲和排序** —— `affinity` + 当前 view 决定置顶。复用 panel 编译 bot manifest 时已有的
   "按当前视图收窄工具集"机制。
2. **频次排序算在私域** —— receipts 里有真实频次。注意 cockpit 现有约束是「不持久化用户偏好」,
   频次不能放浏览器本地。
3. **闭集,构建期上架** —— 见 §6 安全。

---

## 4. 首批四个 Action

| Action | runtime | 出口 | 要点 |
|---|---|---|---|
| **记录杂思** | `panel` | `notebook.write{fleeting}` | 零摩擦,**不走三段,直接 commit** |
| **新建项目** | `panel` | `intent{target: project}` | 写路已存在,纯引导壳 |
| **idea 论证** | `hermes` | **分岔** | 验证多出口 + 允许否决 |
| **上浮结论** | `hermes` | `notebook.write{deposit}` | 接住被动面的残留检测 |

### 4.1 记录杂思(fleeting capture)

**零摩擦是硬要求**,否则 capture 必死:不要标题、不要 slug、不要确认弹窗、不要选分类。敲完回车走人。

唯一自动带的是当时的上下文 —— `BotContext` 里已经有 `view` + `selection`,是免费的:

```yaml
---
kind: fleeting
created: 2026-08-01T14:23:11Z
origin: cockpit
context: { view: workitem, selection: wi-0142 }   # 白捡的 provenance
---
刚才那个 block 的根因其实是……
```

三周后翻到这条,你还知道当时在看什么。

**安全走落点隔离,不走确认门**(杂思按定义就是自由文本,两段式确认会杀死它):

- 落 `notebook/inbox/`,**append-only 新文件,永不覆写**
- **文件名由服务端从时间戳生成,绝不接受用户输入** —— 这一条直接消灭 `contract/intent.ts` 注释里
  记录的那整类 `../../` 路径穿越(`slug` 一路流到 `os.path.join` 且不做 sanitize)
- `inbox/` **不在任何 agent 的自动读取面里**,只由 `approvals=manual` 的 `notebook-manager`
  profile 归档 → 注入回路在这里物理断开
- 复用 `MAX_CONTENT = 20000` + 限流

后续整理交给 `notebook-manager` —— claude-obsidian 自带 Zettelkasten mode,
**fleeting note → permanent note 本来就是它的标准流程**。分工:**cockpit 接住,notebook-manager 提炼。**

### 4.2 新建项目

写路**已经存在**(`intent{target: project, op: upsert}`),这个 Action 只是给它一个引导壳:
把「我想做个 X」变成填好 `slug / title / content / area / category / goals` 的结构化提案。

⚠️ `exposure` / `budget` / `status` 刻意不在 intent 契约里(ADR 0071 §4 / ADR 0073 裁决 D),
引导流程也不许"帮用户想起来"这些字段。

### 4.3 idea 论证(必须分岔)

```text
论证 ─┬─ 够格 ─→ intent{project} 或 WorkItem 草稿
      └─ 不够格 ─→ notebook.write{idea} 存档,留下"为什么当时判断不做"
```

**「论证不通过」是一等出口,不是失败。** 少了这一支,每个 idea 都会被推成项目,这个 Action 就变成
项目生产机 —— 而 area/goal 那套「注意力有配额」的设计(ADR 0076)正是防这个的。存档那一支正好喂 notebook。

「把想法变成实现」**不做成独立 Action** —— 它是论证够格后的下一跳
(→ WorkItem → Brain 规划 → Backlog Card DAG)。否则两个 Action 语义重叠,每次都要先想用哪个。

### 4.4 上浮结论(deposit)

这是全系统唯一不可替代的位置。

[`../briefs/memory-plane-intent-and-goals.md`](../briefs/memory-plane-intent-and-goals.md) 里那道
**上浮门**一直悬着:结论要从流水上浮进长期记忆,但**上浮必须有人工门**,而系统里一直没有那道门。

**Cockpit 就是那道门** —— 它是全系统唯一「人正在做判断」的地方。你放行一个 block、完成一个
WorkItem 时脑子里那句"以后别这么干",目前只能死在 card comment 里,那是流水,没人会读第二遍。

设计必须顺着 TODO 里那条「本轮不做自由文本写入」的裁定,而不是绕过它:

1. **两段式** —— 系统/bot 依据这次 receipt 先起草候选,人只做**改 + 确认**,不是空白框写 prompt
2. **append-only 新文件**,落 `notebook/inbox/`,永不覆写
3. frontmatter 强制带 provenance:`source: receipt://<id>` / `workitem: <key>`

---

## 5. 运行时:深层能力全部交给 Hermes Gateway

### 5.1 问题

不能在 cockpit 里自建一套对话系统 —— 那是再造轮子且要长期维护。但**边界不能按"能力深浅"切**
(什么算深?),按**「谁持有会话」**切:

> **凡是需要「记住」的,交给 Hermes;凡是「这一屏之内答完」的,留在 panel。**

因为真正重的从来不是那次 LLM 调用(panel 的 `completeChat` 一百来行且能跑),而是这五样:

| 会话系统的真实成本 | Panel 现状 | Hermes |
|---|---|---|
| session 持久化 / 历史 | ❌ 纯内存 `Map`,重启全丢 | ✅ 原生(SessionDB) |
| 上下文窗口 / 压缩 | ❌ 无(max_tokens 700,8 步封顶) | ✅ 原生 |
| 记忆(SOUL / MEMORY) | ❌ 无 | ✅ 原生 |
| 技能 / 工具生态 | 🟡 9 个工具 | ✅ 全套 |
| 长周期恢复 | ❌ TTL 30 分钟 | ✅ 原生 |

### 5.2 三条路径:为什么 CLI 那条走不通

| 路径 | 流式 | 交互审批 | 跨机跨语言 |
|---|---|---|---|
| `hermes chat -q`(现在 `profile_ask.py` 走的) | ❌ | ❌ **会挂死** | 🟡 只有子进程 |
| `import run_agent.AIAgent`(hermes-webui 默认) | ✅ 回调 | ✅ 共享内存 | ❌ 必须同进程 |
| **Gateway `/v1/runs` + SSE** | ✅ **SSE** | ✅ **事件 + relay** | ✅ **纯 HTTP** |

**hermes-webui 的 chat 不调 `hermes chat -q`,它 `import` AIAgent 同进程跑**
(上游 `README.md`:*"WebUI runs the Hermes agent in-process… It does not connect to an external…"*)。
流是构造 agent 时塞进去的 `stream_delta_callback` → `queue.Queue` → SSE。

审批能交互,是因为 agent 线程和 HTTP 线程共享 `tools/approval.py` 的模块级 `_pending` dict。上游
`ARCHITECTURE.md` §4.5 原话:

> Because server.py imports `tools.approval` at module load time and **everything runs in the same
> process**, this state **IS shared between HTTP threads and agent daemon threads**.
> **Important: this only works because Python imports are cached (`sys.modules`)… If the approval
> module were ever imported in a subprocess… this would break.**

**这段话字面解释了 `hermes chat -q` 为什么会挂死**:子进程 → `sys.modules` 不共享 → agent 阻塞等
一个永远不会来的答复。而 panel 是 **Node.js、跨机**,永远不可能走 in-process 那条路。

### 5.3 Gateway API server 属于 hermes-agent,不属于 webui

代码在 `gateway/platforms/api_server.py`(hermes-agent 仓)。上游开发者文档:

> `gateway/platforms/api_server.py` exposes hermes over HTTP **for any client that already speaks the
> OpenAI format**. Useful when you want a **web frontend, a curl-driven CI runner, or a non-Python consumer**.

**panel 就是它说的第三种。webui 只是同级客户端之一。**

```text
hermes-agent(核心机)
├── hermes CLI ──── `chat -q`(客户端用法)
│              └── `gateway run/start`(服务端用法)★
├── gateway 进程
│   └── platform adapters       ← 外部事件/定时触发 resident run
│       ├── api_server  ★ API_SERVER_ENABLED=true → :8642
│       └── telegram / discord / feishu / ...
└── hermes-webui = 独立进程,api_server 的客户端之一
```

WorkItem/Card/DAG/lease/run-event 不在该进程树里；它们由 Brain MCP +
Execution + Storage/Backlog 拥有。Gateway 只负责启动指定 Role/run，不扫板派活。

**「用 CLI」和「用 Gateway」不是二选一 —— Gateway 就是 CLI 起的。** 而 `hermes kanban daemon` 已
DEPRECATED 并指向 `hermes gateway start`,意味着 gateway 一直在跑。核实 compose 后确认**它不但在跑,
API server 也已经开着**:

```yaml
# docker-compose.yml · hermes-agent(逐字)
command: gateway run
environment:
  # OpenAI-兼容 API server(:8642)—— 开它只为暴露 /health,让 webui 跨容器探活,
  # 根治 #1879 那条假 "Gateway not running"(webui 已带 #3281 远程探针)。
  # /health 无鉴权;/v1 用 API_SERVER_KEY 保护。HOST=0.0.0.0 才能被 webui 容器够到。
  # ★ 不在 ports 里发布 8642 → 只在内网 hermes-net 可达,不新增对外暴露。
  - API_SERVER_ENABLED=true
  - API_SERVER_HOST=0.0.0.0
  - API_SERVER_KEY=${API_SERVER_KEY:-}
```

三条推论,每条都影响设计:

1. **不用新开服务,也不用改配置** —— `/v1/*` 现在就能用(前提是 `API_SERVER_KEY` 非空,compose 默认空)
2. **但它当初开启的理由很窄**(只为 `/health` 探活)—— 把 `/v1/runs` 当生产依赖是**扩大它的用途**,
   须重新评估配额/并发/失败面,不能当"反正已经开了"
3. **★ gateway 的 api_server 端口一律不发布到宿主** —— panel(北京公网机)**没有到它的路**。
   这决定了 §5.5 的拓扑。(上面 compose 注释逐字写的是 `:8642`,那是 `info-interaction-officer`
   profile 占的那个;中继实际打的 `default` profile gateway 在 **`:8643`**,两者同样不发布 ——
   **结论不依赖具体端口号**)

端点:

```text
POST /v1/runs                       启动 run,返回 run_id(202)
GET  /v1/runs/{id}                  run 状态(轮询用,不必挂 SSE)
GET  /v1/runs/{id}/events           ★ SSE 生命周期事件流
POST /v1/runs/{id}/approval         ★ 解决待审批
POST /v1/runs/{id}/stop             中断
GET  /v1/capabilities               机读能力清单
POST /api/sessions/{sid}/chat/stream   SSE,服务端自己取历史
```

### 5.4 会话存哪:Hermes 自带,cockpit 只存映射

`_handle_session_chat_stream` 内部 `history = await self._conversation_history_for_session(session_id)`,
adapter 持 `self._session_db  # Lazy-init SessionDB for session continuity`,`/v1/capabilities` 报
`session_chat_streaming` / `session_fork` / `session_model_lock`。

| 端点 | 谁存历史 |
|---|---|
| `/v1/runs` | 调用方带 `conversation_history`(无状态) |
| **`/api/sessions/{sid}/chat/stream`** | **Hermes 自己** |

所以 cockpit 只存一层极小映射:

```ts
interface SessionRef {
  id: string;
  hermes_session_id: string;
  anchor?: { kind: "project" | "workitem" | "goal" | "area" | "idea"; slug: string };
}
```

**`anchor` 是能超过 ChatGPT 的地方** —— session 列表不是扁平时间线,而是**按对象聚合**:在
`projects` 视图打开某项目,直接看到"关于它的历次对话";idea 论证这类跨周对话天然挂在那个 idea 上。
ChatGPT 做不到,因为它没有对象体系。**别抄那条扁平列表,那是它的妥协不是优点。**

⚠️ ADR 0033 的教训(Hermes 无 semver/稳定性契约)在这里适用:`/v1/*` 有 `capabilities` 自描述、有
上游测试覆盖,**优先用**;`/api/sessions/*` 当增强并做能力探测降级。

### 5.5 拓扑:brain-mcp 当中继,panel 不直连 gateway

因为 Gateway(**`:8643`**,见本章顶部端口更正)只在 `hermes-net` 内可达(§5.3),
panel 到 gateway 必须经一跳。三个选项:

| 方案 | 评价 |
|---|---|
| **(a) brain-mcp 加一条薄 SSE relay** | ✅ **选它**(已落地)—— `oc-brain-mcp-cockpit-bot` 就在 `hermes-net` 上,且已是 panel 唯一的私域入口,**不新增任何对外暴露面** |
| (b) 把 Gateway 端口绑到 tailnet IP | 🟡 新增暴露面,与 compose 那行注释的意图相悖 |
| (c) 另开一条 tunnel | 🟡 多一条要维护的链路 |

```mermaid
graph LR
  B["浏览器"] -->|SSE| P["panel :8787<br/>鉴权 + partner scope"]
  P -->|tailnet · SSE| M["brain-mcp-cockpit-bot :8933<br/>principal→profile 映射<br/>工具收窄 + SSE 中继"]
  M -->|hermes-net| G["gateway :8643<br/>/v1/runs"]
  P -->|直连 · 确定性写| M
  W["hermes-webui"] -.同级客户端.-> G
  G --> A["AIAgent · SessionDB · approval"]
```

**brain-mcp 这一跳不是多余的跳数,是安全上的必要层** —— 它正好是做 **principal → profile 映射 +
工具收窄**的地方。少了它,`founder` / `partner` 的身份信息就在边界上丢了,Hermes 只会看到"某个
profile 在调用"(见 §5.9 ①)。

- **panel 不是 orchestrator,是 relay**。`/api/bot/runs/:id/events` 这个 SSE 端点**已经存在但前端
  没用**(`ChatRail.tsx` 在轮询),公网 gateway 也已支持 SSE 透传(`body.getReader()`)—— 前端从轮询
  改成 `EventSource` 即可
- **不改 hermes 上游一行代码,不打 patch** —— 新增的只有 brain-mcp 侧那条薄 relay

### 5.6 审批必须留在 cockpit

深层能力转给 Hermes 后,审批点会跟着转过去,而 Hermes 原生 CLI 审批是交互式 `[y/N]`,在非交互
子进程里会挂死。边界必须画成:

> **审批留在 cockpit,执行交给 Hermes。**

cockpit 调用的 profile 配成**非交互 + 工具白名单**,把"要不要批"前移到 panel 的
`authorization: "preview"` 机制(`awaiting_decision` + `DecisionQueue.tsx`,已实现)。

这也符合定位 —— **审批本来就是决策,决策本来就是 cockpit 的职能**,Hermes 只负责干活。

上游已防跨 run 越权审批(测试 `test_approval_resolve_all_is_scoped_to_target_run`:
*"Same client session_id must not let one run approve another run's queue"*),对 partner scope 打开后很重要。

### 5.7 路由判断要留余地

「本地答还是转后台」是分类问题,做不好体验就崩(该转没转 → 答得浅;不该转硬转 → 干等 40 秒):

1. **显式优先** —— `ActionFlowDescriptor.runtime` 直接声明,不靠模型猜
2. **不确定就问人** —— 浮窗自由提问由本地模型分类,但给可见提示「这个得问后台,约 30 秒,继续?」
3. **不可达就说不可达** —— **绝不用本地模型硬编一个答案**。这是 snapshot 那套 `nil/empty/zero`
   三态的精神

### 5.8 可直接引用的踩坑清单(上游生产验证)

| 坑 | 出处 |
|---|---|
| socket 读超时是**终结性**的:CPython `makefile` 一旦 latch `_timeout_occurred`,后续读全抛裸 `OSError` → 一次超时就必须拆流 | `_iter_sse_lines_cancellable` |
| SSE **绝不能发 `Connection: close`** → 触发 EventSource 重连风暴 | webui issue #3103 |
| 反代会把整个 SSE body buffer 住,前端看着像冻住 → `X-Accel-Buffering: no` + 可选 chunked framing | `api/sse_chunked.py` |
| 30s 无事件发 `: heartbeat` 注释保活 | webui `ARCHITECTURE.md` §4.3 |
| 每帧发 `id:`,断线靠 `Last-Event-ID` 续传 | `kanban_bridge.py` |

### 5.9 「panel 降 relay」只针对推理所有权，不取消 A/B 双入口

> **2026-08-13 修正：**下面的核心结论是「A 的确定性控制面必须保留」，不是「B 永远不能写」。
> 用户主动在 Action Chat 里要求执行写操作时，Hermes 可以在同一 run 内经 WebUI 同构的
> clarify（含 N 个选项 + 其他/自由文本）与逐次 tool approval，调用 Brain typed mutation。
> 不做 B→A。完整边界见 [`cockpit-operations-hermes-backend.md`](cockpit-operations-hermes-backend.md)。

**panel 有三类职责,只有第三类被 Gateway 替换:**

| 类别 | 现有路径 | 之后 |
|---|---|---|
| ① **读模型投影** | `/api/cockpit` ← brain-mcp `/cockpit/snapshot`(60s 缓存) | **不变** |
| ② **A 写路 / 控制面** | `/api/intent` · `/api/board/action` · `/api/work-items` · `/api/projects` | **保留,且必须可独立工作** |
| ③ **推理编排** | `/api/bot/runs*` + LLM 循环 + manifest 编译 | ← **只有这一类被替换** |

**9 个 bot 工具里真正换路的只有 1 个:**

| 工具 | executor | 去向 | 理由 |
|---|---|---|---|
| `ui.navigate` / `ui.select-object` / `ui.apply-filter` / `ui.reveal-evidence` | web | **留 panel** | 根本不出浏览器 |
| `context.read` · `recall.notebook`(待注册) | brain-mcp | **两边都留** | panel 快答用;Hermes 推理时自己也能调 |
| typed business mutation | brain-mcp | **A 可直连；B 按开放闭集 + 每次 HITL 调用** | 同一 authority，两种交互入口 |
| **`profile.ask`** | brain-mcp | **← 被 Gateway 取代** | 它现在走 `hermes chat -q`,正是 §5.2 那条无流、审批会挂死的路 |

> **MCP 工具不需要「迁移」,它需要「多一个消费者」。** brain-mcp 的 `/mcp` 会同时被两个 client 用:
> panel 直连(确定性路径)+ Hermes agent 经 agentgateway(推理路径)。这本来就是 MCP 的设计意图,
> 而 ADR 0060 已经把 per-profile 网关路由铺好了。

**为什么「全迁移」会更差** —— 四条,第 ② 条最反直觉:

① **principal/partner scope 不能失效。** A 继续由 Panel 注入认证 principal；B 的 run 也必须把认证
principal 沿 relay 传到 Brain，不能用 profile 名代替数据 owner。做不到身份贯穿的 mutation 不开放给 B。

② **A 不能被强迫吃 B 的延迟。**

```text
现在:     点「完成这张卡」 → tailnet → brain-mcp → 应用 → 返回          (一跳)
若用户选择 B: 对话要求「完成这张卡」 → gateway → 起 run → LLM 决定调哪个工具
          → agentgateway → brain-mcp → 回 agent → LLM 总结 → SSE 回传   (一整轮推理)
```

③ **确定性按钮不该被迫过概率模型。** board 四动作、intent upsert 的 A 入口仍直接调 authority。
但用户若主动用自然语言选择 B，就是明确选择让 Hermes 理解并执行；写前的具体参数仍必须逐次 HITL。

④ **两种入口不能变成两份 authority。** A 经 Panel typed adapter，B 经 Hermes 调 Brain typed tool；
二者最终进入同一领域 manager/facade、validator、mutation audit 和 authority。B 禁止用 shell/文件直改
底层。审批仍显示在 Cockpit，只是 B 的审批卡属于当前 Chat run，不需要回原生表单。

**切分判据不是「深浅」,是「这次操作需不需要判断」:**

| 类别 | 例 | 谁执行 |
|---|---|---|
| 用户从 A 发起的确定性写 | intent upsert · board 四动作 · workitem.create | **panel → brain-mcp 直连** |
| 确定性读 | snapshot · card detail · 单次 recall | **panel → brain-mcp 直连** |
| 用户从 B 发起的问/执行/写 | idea 论证 · 建 Cron · “把这事落进 OC” | **panel → brain-mcp relay → Gateway；写前 Chat HITL** |
| UI 效果 | ui.navigate / select / filter | **web 本地** |

⚠️ snapshot 的 60s 缓存不要动 —— 每问一句就现拉一次是纯浪费。

**混合模式的体验也更好**:A 是快而明确的原生控制，B 是有理解能力的对话控制；选择权在人，系统不把
所有交互都强制成深答，也不把 B 的写强制赶回 A。

### 5.10 行动面 chat 能力必须对齐 hermes-webui

**要求(创始人 2026-08-01):行动面的聊天能力与 hermes-webui 的 chat 页面对齐,唯一差别是后台链路。**

后台链路的差别会**强制**少数能力偏离 —— webui 的部分能力依赖 in-process 直调对象(§5.2),跨进程
必须有 Gateway 侧等价端点才成立。逐条对账:

| webui 能力 | webui 怎么做的 | Gateway 侧对应 | 结论 |
|---|---|---|---|
| token 流式 | `stream_delta_callback` → queue → SSE `token` | `/v1/runs/{id}/events` 文本增量 | ✅ 直接对齐 |
| 思考流 | SSE `reasoning` | `reasoning.available` | ✅ |
| 工具卡(起/止/错) | SSE `tool` / `tool_complete` | `tool.started` / `tool.completed` / `hermes.tool.progress` | ✅ |
| 审批卡 | 共享 `_pending` + `/api/approval/respond` | `approval.requested` + approval respond endpoint | ✅ **choices 原样投影** |
| 中断 / 停止 | `/api/chat/cancel?stream_id=` | `POST /v1/runs/{id}/stop` | ✅ |
| 会话历史 / 续接 | SessionDB | `/api/sessions/{sid}/chat/stream` | ✅ |
| 会话 fork(`/branch`) | 复制历史开新 session | capability `session_fork` | ✅ |
| 断线重连续传 | `Last-Event-ID` + run journal | SSE `id:` 帧 | ✅ |
| token 用量 | `/usage` + `done.usage` | run status `usage` | ✅ |
| **澄清卡(clarify)** | SSE `clarify` + 结构化选项 | `clarify.requested/resolved` + respond endpoint | ✅ **N 个选项 + 其他/自由文本** |
| **steer(不打断插话)** | `agent.steer()` 直调进程内对象 | `/messages` 的 `mode=steer\|queue` | ✅ |
| 上下文压缩提示 | SSE `compressing` / `compressed` | Gateway/adapter 待补等价事件 | 🟡 parity 缺口，不是永久删减 |
| 标题自动生成 | webui 应用层 `title_from()` | session/title subsystem | 🟡 parity 缺口 |
| 附件 / 多模态 | `_build_native_multimodal_message` | `/v1/runs` input/attachments | 🟡 待接 UI 与 relay |
| 模型 / workspace chips | WebUI 选择控件 | `/v1/runs` 参数 + options API | 🟡 待对齐同一选项集合 |
| 语音(STT/TTS) | 浏览器 API | 浏览器能力，不依赖 runner | 🟡 待移植 |
| markdown 渲染 · 后台完成通知 · 审批卡折叠/dismiss 持久 | 纯前端 | — | ✅ 抄 |
| **跨 session 切回仍显示 pending 提示** | `_approvalPendingBySession` Map(#3668) | — | ✅ **必抄**,漏了就丢审批 |
| **YOLO / Skip-all** | WebUI session 配置 | Gateway/adapter 待补正式控制契约 | 🟡 parity 缺口，不由 Panel 私自模拟 |

**同构纪律只有一条：**WebUI Chat 有什么，Action Tab 的目标集合就有什么。Gateway 已提供的事件/控制
保真显示和回传；Gateway 尚未提供的，补 runtime adapter 契约，不能靠 Panel 私造语义，也不能把缺端点
解释成 Cockpit 永久删功能。`always` 与 clarify 候选项的三层裁剪已于 2026-08-13 修复，并由 reducer、
browser E2E、Brain relay 和 Hermes adapter 测试共同守住。

---

## 6. 浮窗与行动面的分工

保留常驻聊天/浮窗**不是妥协**:导航天然是全局的(你在 infra 页想跳某个 workitem,不可能先切去
行动面),而多轮草稿塞进窄边栏没地方放 canvas。

| | 浮窗(常驻 / PWA) | 行动 tab |
|---|---|---|
| 交互 | 一次性、无状态 | 多轮、有状态 |
| 能力 | **导航 + 问答**(`read` / `navigate`) | 引导流程(编排 read + write) |
| 运行时 | panel 本地 | Hermes |
| session | **无**(ephemeral) | 有 |
| **写权限** | **零** | 有 |
| 空间 | 窄 | 宽(要 canvas) |

**浮窗零写权限**是一条干净的安全边界:所有写(含记录杂思)都在行动面。

**衔接点只有一个:升舱。** 浮窗里说"我想新建个项目" → bot 判断这是 L1 动作 → 不在窄栏硬做,而是
`ui.navigate` 送进行动面并预填。机制现成(`contract/ui-action.ts`)。

**桌面浮窗小人分三级,别一步到桌面壳**:① 现状 ChatRail → ② **PWA 独立窗口 + 系统通知 + 全局
快捷键**(已经是"可置顶浮窗",不引入新信任边界)→ ③ Electron/Tauri(新分发面 + 新攻击面,仅当 ② 被
证明不够)。

---

## 7. 安全

### 7.1 Action 定义必须是构建期闭集

[`../TODO.md`](../TODO.md) 里那条「Hermes cron job payload 锁成模板闭集(自由 prompt = 不可控面)」
—— **Action 面是完全同构的问题**:每个 Action 背后是一段 prompt + skill。

- **Action 定义是静态资源、构建期上架**,和 `panel/resources/semantic/core.v1.json` 同级。运行时
  不可增删改 —— 能运行时注册 Action = 任意 prompt 注入面
- **manifest 按 Action 收窄**,不给全量工具。「记录杂思」不需要任何读工具
- **partner 只看到 `scope: "partner"` 的子集**

### 7.2 Partner scope:读写不对称

| | partner |
|---|---|
| **写(capture)** | ✅ 全开,落 `notebook/inbox/partner/<user>/`,frontmatter 强制署名 |
| **读(`recall_notebook`)** | 🟡 限 scope,沿用 `OC_PARTNER_USERS` 项目授权;`growth/` `daily/` 一律不进检索面 |

不对称是故意的:notebook 里有个人感悟和跨项目结论。和 intent 契约里 `exposure`「单向门、已出境
收不回」同理 —— **写出去可以回收,读出去回不来**。

### 7.3 三条边界

1. **公网只留活跃 session 窗口** —— 历史按需从私域拉,cockpit 不做会话仓库
2. **partner session 完全隔离** —— 不共池、不可见对方列表
3. **自由文本不自动进 agent prompt** —— `notebook/inbox/` 与 runlog 同一条隔离原则:只有经过
   **上浮门**的结论才有资格进注入面。松了这条,今天随口吐槽的一句话,下周会变成某只手的行动依据

### 7.4 前置

ADR 0082 那条复核(notebook 正文无中介进 prompt + Space Lua 可执行 = 私域不可控面)是 §8 ① 读的
**前置**;partner scope 一开,它从"founder 自己的风险"升级成"多人可控面",优先级应跟着上提。

---

## 8. Notebook 三接点

### 8.1 核心价值:跨时间的自我一致性

Cockpit 的五个域全是**当下与应然**:workitem/run = 现在在跑什么,goal/area = 应该在乎什么,
record = 刚才发生了什么。

**唯独没有「我过去想明白了什么」。** 结果是每次异常都在无记忆地重新判断,同一个坑踩两次也没人拦。

notebook 补的就是这一轴。对人是"别重复踩坑",对 agent 是"意图保真的先验"
([`CLAUDE.md`](../../CLAUDE.md):大脑记忆=内存放指针,notebook=磁盘放正文)。

它不是第六个**真相域**,是横切在其它五域上的一层先验。

> ⚠️ **2026-08-04(ADR 0090)修订:** 本节原写「这直接决定了它**没有自己的页面**」——
> 那条已被推翻。原论据是「Obsidian 已是最佳编辑器」,但那句论证的是**编辑**、不是**浏览**;
> 而 ①②③ 三个接点**全是给 agent 的**(检索带引用 / 结构化 capture / 异常上报),
> **没有一条覆盖「人打开看原文」**。人需要回看的时刻恰恰是**已经在座舱里干活时** ——
> 切到 Obsidian 是一次上下文切换,等于本节承认了价值却不给通路。
> **「不做编辑器」保留,「没有页面」推翻**,故下表从三接点扩为四接点。

### 8.2 四个接点

| 接点 | 形态 | 现状 |
|---|---|---|
| **① 读** | bot 的一个检索工具,答案带引用 | `recall_notebook()` **已实现** |
| **② 写** | 行动面的 capture / deposit(§4.1 / §4.4) | **已实现**(`ActionDomain` + `notebook_capture`) |
| **③ 觉** | 园丁/周报异常进 `messages` | **零契约改动** |
| **④ 浏览** | 座舱**只读**页 `NotebookDomain`(ADR 0090) | 索引来自快照 `notebook`;正文走按需端点 `/api/notebook/read` |

**④ 的三条不变量:** 只读(编辑仍在 Obsidian)· 正文永不进快照(ADR 0062)·
`<pre>` 原文不做富文本(需求就是"看原文")。
**partner 不可读** —— `/api/notebook/read` 是 founder-only,在服务端拒,不靠 UI 藏。

#### ① 读

`brain-mcp/app/recall_api.py` 的 `recall_notebook(query|path)` 已在跑,`cockpit` persona
也已在 `RECALL_INTENTS` 白名单。缺的只是公网侧注册一条 `ToolDescriptor`:

```ts
{ name: "recall.notebook", effect: "read", authorization: "utterance", executor: "brain" }
```

⌘K 问「我之前对 X 的结论是什么」→ bot 拉笔记 → 答一段话,`sources_used` 挂 `notebook://knowledge/x.md`。

**cockpit 渲染的是答案,不是 vault。** 这正是编译器该干的事,也顺手回避了"cockpit 没有 markdown
渲染器" —— 它本来就不该渲染。

`RefLink.tsx` 加 `notebook://<relpath>` scheme,判成**不可导航** → 走「复制引用」按钮:
cockpit 明确告诉你"正文在 Obsidian 里,这是钥匙",而不是假装能打开它。

#### ③ 觉:检测「残留」,不是定时催

定时提醒在 exception-first 的甲板上是非法的 —— `MessageItem.summary` 那一栏叫「为什么现在要看」,
"因为到周五了"不是理由。正确触发是**残留检测**:

| 信号 | 检测方式 | severity | 价值 |
|---|---|---|---|
| inbox 积压 | `inbox/` 未归档 ≥ N 条 | `info` | 纯 backlog,最弱 |
| 判断无痕 | receipt 有人类 comment/放行,后续无 deposit | `info` | "这次想明白的东西丢了" |
| **重复踩坑** | 同一 failure signature 在 receipts 出现 ≥2 次 | `high` | **杀手锏** |

`MessageItem` 契约**一个字都不用改** —— `notebook-manager` 本来就是独立 project,
`origin.kind: "project"` 天然成立,`MessageGroup` 里 `digest` 也现成:

```ts
{ severity: "high", group: "digest",
  summary: "同一类失败本月第 3 次,笔记里查无结论",
  evidence_ref: { label: "3 条 receipt", href: "…" },
  action_ref:   { label: "写下结论", href: "…" },   // 直接开草稿
  origin: { kind: "project", slug: "notebook-manager", label: "笔记" } }
```

三条铁律:

1. **必须携带候选草稿** —— 提醒成本必须低于它省下的成本。让人从空白开始的提醒 = 必被忽略的提醒
2. **必须可 dismiss,且 dismiss 是一个答案** —— "这次不值得记"是合法结论,记下来,不再复发
3. **只用 `group: "digest"`,不占 `decision`** —— 别和真正卡流程的放行抢注意力

### 8.3 明确不做

- ❌ **cockpit 里做笔记编辑器 / 加 markdown 渲染器** —— Obsidian 已是最佳编辑器
- ❌ **把 `learning.notebook` 全量索引铺成列表页** —— [`concept-hierarchy.md`](concept-hierarchy.md)
  说这个字段编译时被整个丢掉,那**不是 bug 是正确的**。补它的方式是三接点,不是渲染它
- ❌ **公网反代 SilverBullet**(与「公网 Cockpit 不反代私域 WebUI」同构铁律)

---

## 9. 运行时核对结果（2026-08-13）

本章最初的待确认项已在核心机按部署代码重新核对。事实以当前 pin 和 live topology 为准：

| # | 问题 | 怎么验 | 决定什么 |
|---|---|---|---|
| **1** | API Server key | live 容器只验证非空，不输出值 | 非 loopback API server 可启动并鉴权 |
| **2** | Gateway events transport | 直接读 `api_server.py` + adapter tests | 一次性 SSE queue，无 cursor；Brain 必须做单消费者 journal |
| **3** | profile 选择 | `/v1/runs` 路由实现 | body 的 `profile` 不生效；新增独立 `hermes-cockpit`，进程级 `HERMES_HOME` 固定到 `profiles/oc-cockpit` |
| **4** | clarify / steer / queue | 上游原生 `clarify_gateway` / `AIAgent.steer()` | 由 focused build patch 只补 HTTP adapter，不重造原语 |
| **5** | approval | 真实路由和 queue 实现 | `/v1/runs/{id}/approval`，run/session FIFO；Brain 生成 UI ownership id |
| **6** | ✅ **已答**:`runlog-export` **未实现** | [`../TODO.md`](../TODO.md)「记忆横切面」条 | compose 那段注释描述的是**意图不是现状**;`runlogs/` 这一档目前**没有落点**,§5.4 不能假定它在。见 [`brain-home.md`](brain-home.md) §2 |

实现与验收账本见 [`agent-relay.md`](agent-relay.md) 和
[`../cockpit/docs/AGENT-CHAT-PARITY.md`](../../cockpit/docs/AGENT-CHAT-PARITY.md)。

---

## 10. 落地顺序

```mermaid
graph LR
  A["§9 三条确认"] --> B["① 读 · 注册 recall.notebook<br/>founder-only"]
  A --> C["行动面骨架<br/>NAV_KEY act + 契约"]
  C --> D["② 写 · 记录杂思<br/>panel runtime,零依赖"]
  D --> E["新建项目<br/>写路已存在"]
  B --> F["③ 觉 · 残留检测<br/>零契约改动"]
  E --> G["Hermes runtime 接入<br/>SSE relay + 审批"]
  G --> H["idea 论证 · 上浮结论"]
  X["ADR 0082 复核"] -.前置.-> B
```

**记录杂思排最前** —— 工程量最小、当天可用、且是 ③ 觉的数据源。提醒必须晚于 capture:
提醒你去做一件还没有按钮的事,是纯骚扰。

---

## 相关

- [`opc-cockpit.md`](opc-cockpit.md) — 座舱在人分辨率上的投影(被动面 canon)
- [`semantic-handbook.md`](semantic-handbook.md) — Bot manifest 编译与 tool loop
- [`concept-hierarchy.md`](concept-hierarchy.md) — 五海拔 + 消息/记忆两横切
- [`../briefs/memory-plane-intent-and-goals.md`](../briefs/memory-plane-intent-and-goals.md) — 上浮门的原始意图
- [`../notebook-manager.md`](../notebook-manager.md) — notebook-manager profile 与 claude-obsidian
- [`../hermes-orchestration-mechanics.md`](../hermes-orchestration-mechanics.md) — profile 隔离与 session 语义
