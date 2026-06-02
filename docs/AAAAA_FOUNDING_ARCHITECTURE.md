# One-Creator — Glue-Shell 奠基架构文档

> **级别**：AAAAA — 顶层架构 / 奠基决策
> **日期**：2026-06-02
> **状态**：奠基稿（设计已定、未动工）
> **一句话**：one-creator 是一人公司的 AI 操作系统；它**不造任何轮子**，只做协议三角上的一层薄 glue，把 Hermes（大脑）、hermes-webui（看板）、Claude Code / Codex / OpenHands / CrewAI（手）、本地 Markdown+Git（记忆）整合成一个统一、可运行、可迁移、不被锁死的工作流。

---

## 0. TL;DR（先读这一页）

**根本决策**：放弃旧 chat-graph 的自研脊柱（TS/Node + LangGraph + 自研 HandAdapter/A2A），新起 one-creator，原则只有一条——

> **能复用开源就极大限度复用，自己只写让流程跑通的 glue，实在没轮子才造。**

**架构一句话**：站在 **协议三角（AG-UI / MCP / A2A）** 上，让 **Hermes 当唯一大脑**，**hermes-webui 当唯一看板**，**CC/Codex/OpenHands/CrewAI 当注册成 SKILL.md 的手**，**notebook（git Markdown）当 source of truth**。

**你唯一会写的代码**：几个 `SKILL.md` + 一个 git auto-commit hook + 一个 workmode/state registry + （要省钱时）一个开源推理 router 的配置。**没有自研模块。**

**三个关键判断**（来自讨论）：
1. Hermes 自带 OpenAI 兼容 API server + 原生 HITL 审批端点，所以它能直接当大脑服务，不是"借鉴源"。
2. 所有外部框架（CrewAI / Coze / Hermes 的某些能力）一律**当 tool 接入，绝不当脊柱**——守住反锁死。
3. 用 Claude Code(Opus)/Codex 订阅当推理后端能省钱，但是**彩头不是地基**，且有 ToS 风险与 2026-06-15 计费变更，必须架在 router 上 fallback 到计量 API。

---

## 1. 根本决策与三条承重原则

新系统的每一个设计都必须显式对齐这三条（沿用旧项目的承重原则）：

| 原则 | 含义 | 在 one-creator 的落地 |
|---|---|---|
| **文件为王** | source of truth 是磁盘上的文件，不是任何工具的库 | notebook = git 仓库的 Markdown + YAML frontmatter |
| **local-data-first** | 数据/记忆/资产在你自己盘上 | Hermes memory、workmode、state、手的记忆全落 notebook |
| **寄生大平台但反锁死** | 复用最强的开源/平台能力，但任一块可拔 | 每个外部能力藏在 SKILL.md / yaml / compose service 后，删一个文件即拔掉 |

**反模式（明确不做）**：
- ❌ 不把 Hermes / CrewAI 当脊柱（它们是 tool）
- ❌ 不把数据/编排放进任何闭源云（扣子等只能当手）
- ❌ 不做 first-class role 对象、不做 workmode 管理 UI（假痛，等真痛再补，见 §7）
- ❌ 不自研编排引擎 / 事件协议 / 看板（协议三角 + hermes-webui 已经有）

---

## 2. 整体架构：协议三角（协议为王）

2026 年的 agent 生态已收敛出 **Protocol Triangle**，三条全是开源标准，我们一行协议都不发明：

| 通讯方向 | 开源标准 | 谁实现（我们不写） |
|---|---|---|
| **UI ↔ 大脑**（含实时 HITL） | **AG-UI**（CopilotKit+LangGraph+CrewAI 共建；~16 事件类型；SSE；原生 HITL approvals + state sync） | hermes-webui（首选）/ CopilotKit（将来要平级多 agent UI 时） |
| **大脑 ↔ 工具** | **MCP** | Hermes 内置 MCP 支持 |
| **大脑 ↔ 子 agent** | **A2A** / REST | CrewAI、OpenHands、CC/Codex |

> **关键简化**：因为我们让 **Hermes 当唯一大脑、所有手都收敛成 Hermes 的 skill/tool**，所以手的每次执行在 hermes-webui 里天然显示成 Hermes run 里的 tool-call 卡片 + 审批卡片。于是**对外只有一种 UI 协议（Hermes 的 HTTP/SSE）**，不需要 AG-UI 事件转译器。AG-UI/CopilotKit 留作 Phase 2（真要平级多 agent 看板时）。

---

## 3. 五个面 → 开源件 → 你写的 glue

| 面 | 开源件直接扛（不造） | 你唯一写的 glue |
|---|---|---|
| **Chat 主入口** | **Hermes API server**：`POST /v1/chat/completions`(SSE)、`/v1/responses`、`/v1/runs`+`/v1/runs/{id}/events`(SSE) | 把前端指过去（OpenAI 格式即插） |
| **Notebook** | 纯 Markdown + Git；编辑器用 **SilverBullet**（web+手机）或 **Foam**（VS Code）；见 §6 | Hermes workdir/memory 指向同一 git 仓库 + auto-commit hook |
| **Knowledge Hub** | **Hermes Skills**：5+ tool-call 后自动提炼 SKILL.md、Skills Hub 多源、provenance、生命周期 | ≈ 0；配 skill 源白名单 |
| **Tool Hub** | **MCP servers**（Hermes 内置）+ A2A | 把 CC/Codex/OpenHands/CrewAI 注册成 SKILL.md/tool |
| **Task Manager（HITL）** | **Hermes HITL**(`manual/smart/yolo` + `/v1/runs/{id}/approval` + `/stop`)；UI 用 **hermes-webui** | 把 approval 渲染到看板（hermes-webui 已带） |

> Hermes 一个件覆盖 5 个面里的 ~3.5 个（Chat + Memory/Notebook 底座 + Knowledge Hub + 半个 Tool Hub + 半个 Task Manager）。真正要 glue 的只剩：接手、接 CrewAI、统一看板（hermes-webui 已解决）。

---

## 4. 模块与数据流架构图（关节即协议）

**协议图例**：`①HTTP/SSE`(OpenAI 兼容) · `②MCP` · `③A2A` · `④REST+Webhook` · `⑤CLI/stdio` · `⑥本地文件+Git`

### 图 A：静态模块 + 协议关节

```
                              👤 你（一人公司）
                                    │
                    ┌───────────────┴────────────────┐
                    │        hermes-webui（看板）      │  vanilla JS · 无构建 · 手机可用
                    │  chat │ 审批卡片 │ skill库 │ 文件 │ cron
                    └───────────────┬────────────────┘
                                    │
        ════════════ ① HTTP / SSE（OpenAI 兼容）═══════════════
         下行(SSE): GET /v1/runs/{id}/events   ← approval-required / tool 进度 / token
         上行(POST): /v1/chat/completions · /v1/runs/{id}/approval · /stop
                                    │
   ┌────────────────────────────────┴───────────────────────────────────┐
   │                       HERMES AGENT  ★唯一大脑★                        │
   │   ┌──────────┐    ┌───────────────┐    ┌───────────────────────┐    │
   │   │ API 层   │ →  │   agent loop  │ →  │  HITL gate            │    │
   │   │ /v1/*    │    │ (推理+工具循环)│    │  manual / smart /yolo │    │
   │   └──────────┘    └───────┬───────┘    └───────────────────────┘    │
   │   ┌──────────┐    ┌───────┴───────┐    ┌───────────────────────┐    │
   │   │ memory   │    │  skills 库     │    │  scheduler / cron     │    │
   │   └────┬─────┘    └───────┬───────┘    └───────────────────────┘    │
   └────────┼──────────────────┼─────────────────────────────────────────┘
            │⑥文件+Git          │  ← 工具调用按"目标"分流到 4 条协议 →
            ▼                   │
   ┌─────────────────┐         ├──── ② MCP ───────────────┐
   │  notebook/ (git) │        │                           ▼
   │  ★source of truth│        │                  ┌─────────────────────┐
   │  MEMORY.md       │        │                  │  MCP servers        │
   │  USER.md         │        │                  │  github · fs ·      │
   │  projects/*.md   │        │                  │  browser · ...      │
   │  decisions/*.md  │        │                  └─────────────────────┘
   │  runlogs/*.md    │        │
   │  workmodes/*.yaml│        ├──── ⑤ CLI/stdio ─────────┐
   │  state/*.json    │        ├──── ③ A2A ───────────────┤
   └─────────────────┘         └──── ④ REST + Webhook ─────┤
   (每次 run 后 auto-commit)                               ▼
                       ┌──────────────────────────────────────────────────┐
                       │        CODING / CREW HANDS（都只是 Hermes 的工具） │
                       │  Claude Code  ⑤ `claude -p` / SDK (canUseTool HITL)│
                       │  Codex        ⑤ `codex exec --json`               │
                       │  OpenHands    ④ Agent Server REST/WS · --headless  │
                       │  CrewAI       ④ /kickoff·/status·resume·@human_fb  │
                       └──────────────────────┬───────────────────────────┘
                                              │ ① OpenAI 兼容
                                              ▼
                       ┌──────────────────────────────────────────────────┐
                       │   推理 ROUTER（CLIProxyAPI / CCProxy）见 §8        │
                       │   ├─ 交互/高质量 → Claude Max-Opus / ChatGPT-Pro 订阅│
                       │   └─ 后台/溢出   → 计量 API（腾讯LKEAP / OpenRouter）│
                       └──────────────────────────────────────────────────┘
```

**读图三要点**：
1. 一切从 webui 经 ①HTTP/SSE 进 Hermes；Hermes 是唯一入口、唯一大脑。
2. Hermes 调"工具"时按目标分流协议：文件/GitHub/浏览器→②MCP；写代码→交给一只手（CC/Codex ⑤CLI，OpenHands/CrewAI ④REST）。
3. **手不直连 webui**；输出回流 Hermes，再经 ①SSE 成为 tool-call 卡片。**永远只维护一种 UI 协议。**

### 图 B：一次 HITL 实时往返（协议贴在每一跳）

```
 你(webui)        Hermes API        agent loop / HITL gate        hand (e.g. CC)
   │ ①POST /v1/chat   │                      │                        │
   ├─────────────────►│  启动 run            │                        │
   │                  ├─────────────────────►│ 推理…决定调用 CC skill │
   │                  │                      ├──⑤ claude -p ─────────►│ 跑代码
   │ ①SSE: tool 进度   │◄─────────────────────┤◄── stdout 回流 ────────┤
   │◄─────────────────┤      ★撞危险闸门★     │  HITL gate 拦截        │
   │ ①SSE: approval-  │◄─────────────────────┤  run 暂停, 状态落盘     │
   │   required(卡片)  │   GET /v1/runs/{id}/events                    │
   │◄═════════════════╡                      │                        │
   │  [你点"批准"]     │                      │                        │
   │ ①POST /v1/runs/  ├─────────────────────►│ resume                 │
   │   {id}/approval  │                      ├──⑤ 续跑(--resume) ────►│ 写文件✓
   │ ①SSE: 完成        │◄─────────────────────┤◄───────────────────────┤
   │◄─────────────────┤   结果落 notebook ⑥git│                        │
```

**HITL 信号的真相**：
- **下行**（暂停信号给人）= `GET /v1/runs/{id}/events` 这条 **SSE** 上一个 `approval-required` 事件 → webui 弹卡片。
- **上行**（决策给机器）= `POST /v1/runs/{id}/approval`（或 `/stop`）。
- **嵌套 HITL**（CC 自己的 `canUseTool` 闸门）：MVP 让手在沙箱 yolo 跑、**Hermes gate 当唯一审批点**；Phase 2 再把手的闸门冒泡到 Hermes（旧 chat-graph 的 `canUseTool` 干净 unwind + `--resume <sessionId>` know-how 直接抄）。

---

## 5. 通讯与 HITL 实时信号（三层总线）

```
┌─ 持久层（source of truth，可迁移/可 git）────────────────┐
│  notebook/ Markdown + JSONL  +  Hermes run 状态落盘       │
├─ 控制层（机器间）─────────────────────────────────────────┤
│  ①OpenAI SSE(/v1/runs/{id}/events)  ②MCP  ③A2A  ④REST     │
├─ 展示层（给人，实时）─────────────────────────────────────┤
│  hermes-webui 订阅 ①SSE → tool 卡片 + 审批卡片            │
└───────────────────────────────────────────────────────────┘
```

外部手接进来不碰这套总线：**它们只要把自己的事件回流给 Hermes**，Hermes 统一经 ①SSE 推 UI。CrewAI 的 HITL 走 `@human_feedback` → webhook → 同一看板（CopilotKit 已有 CrewAI HITL 集成可借）。

---

## 6. Notebook 设计

**Notebook 不是"装一个 app"，而是一个 git 仓库 + 带 YAML frontmatter 的 .md。这层本身就是工具，谁都不拥有它。**

**目录约定**（project 是顶层组织维度，role 折叠成 folder——沿用旧项目 Role Synthesis Stack 决策）：
```
notebook/
  MEMORY.md  USER.md                 ← Hermes 自管记忆（§-分隔，原子读写）
  <project>/                         ← project = 顶层
    Engineering/ Product/ Legal/ ...  ← role/topic = folder（不是 first-class）
      decisions/*.md  schemas/*.md
  _cross/                            ← 跨 project 复用的抽象（playbook/clauses/conventions）
  workmodes/<hand>/<mode>.yaml       ← 手的 workmode 声明（§7）
  state/<hand>/<ctx>.json            ← 手的 session 续接登记（§7）
  runlogs/*.md
```

**人用的编辑器**（数据是纯 .md，随时可换）：
- **首选 SilverBullet**（开源 MIT，自托管 web+手机 PWA，Live Query/模板 → 顺手长出跨项目仪表盘，和 hermes-webui 的 web+手机模型对齐）。
- **Foam**（开源 MIT，VS Code，wikilink+图谱，git-native）做重度写作的开发者侧。
- **Obsidian** 仅作"愿为体验破例"的选项（数据零锁死但 app 闭源）。

**明确避开**：Trilium/AppFlowy/AFFiNE/Outline/Notion —— DB 背书或云，破"文件为王"、agent 没法直接读写。

---

## 7. 下游手的 workmode 管理（Role Synthesis 哲学下推一层）

**问题**：CC/Codex/OpenHands/CrewAI 各有自己的记忆、自己的插件/skill、自己的"有状态运行配置（workmode）"，要管理它们但不被锁死、不丢主权。

**关键事实**：每只手早就自带"有状态能力集"的原生机制——CC 有 plugins+skills+hooks+CLAUDE.md+`--resume`；OpenHands 有 `.openhands/microagents/`（它自己的 repo 级 skill+memory）；CrewAI 一份 crew 定义本身就是一个 workmode。**所以不造通用引擎，只选中+参数化它们的原生机制。**

**定义**：`workmode = 执行者 + 能力/插件集 + 行为纪律 + provider + 记忆位置 + 会话状态`。

| workmode 维度 | 谁原生提供（不造） | 大脑怎么管 |
|---|---|---|
| 执行者 | HandAdapter / 一条 SKILL.md | Platform Strength 路由 |
| 能力/插件集 | CC plugins+skills+hooks / OpenHands microagents / CrewAI crew | 声明式选中（A2A data payload 14 维，参考旧 `toolhub/USAGE.md`） |
| 行为纪律 | `appendSystemPrompt` / approval mode | 写在 workmode 文件 |
| provider/model | switchProvider / 推理 router | 写在 workmode 文件 |
| 手自己的记忆 | CC CLAUDE.md / OpenHands `.openhands/` / CrewAI memory | **重定位到 notebook 路径**（联邦记忆、统一存储、git 版本化、主权在你） |
| 会话状态（有状态!） | CC session_id / Codex thread_id / OpenHands conv id / CrewAI task_id | **pin 到 `notebook/state/<hand>/<ctx>.json`** 续接 |

**要加的三块薄 glue（其余全是手的原生能力）**：
1. **Workmode 声明 schema** —— `notebook/workmodes/<hand>/<mode>.yaml`，被 SKILL.md 引用。例：
   ```yaml
   # notebook/workmodes/claude-code/tdd-strict.yaml
   executor: claude-code
   plugins: [{ type: local, path: ~/notebook/_tools/superpowers }]   # obra/superpowers 170k★
   skills: [RED-GREEN-REFACTOR, two-stage-review]                    # 不要它的 Socratic 阶段
   appendSystemPrompt: "Upstream already framed the task; skip brainstorming."
   provider: claude-max-opus
   memoryDir: "{{project}}/Engineering/.cc-memory"                   # 手的记忆落进 notebook
   approvals: manual
   ```
2. **State registry** —— `notebook/state/<hand>/<ctx>.json` 钉住各家原生 session id 做 resume（旧 chat-graph spawn-runner pin-to-canvas 逻辑直接抄）。**这是"有状态"唯一真正要写的 glue。**
3. **Memory relocation 约定** —— 把每只手原生 memory 目录经它各自 config 指向 notebook 子路径。不强行让所有手共享一个 memory（违反它们原生设计），但全部进 git；Hermes 自己的 memory 当"索引/指针"，引用而不吞并。

**CrewAI 张力的处理**：一个 CrewAI crew = **某只手内部的一个 workmode**（有状态的 role 捆绑）。CrewAI 的 role/backstory/goal 活在"手"这一层，**大脑(Hermes)依然没有 first-class role**。一致守住 Role Synthesis Stack 决策。

**别现在做**：workmode 管理 UI（和当年反对 role-first-class 同样逻辑——假痛，等真同时 juggle 多 workmode 再在 hermes-webui 加面板）。

---

## 8. 推理成本：订阅套利 + Router 分流

**目标**：用 Claude Max(Opus 4.8) / ChatGPT-Pro(Codex) 订阅当推理后端省 token 钱。

**能做成，且不用自己写 shim**（复用开源）：
- `claude-max-api-proxy`（OpenClaw）/ `router-for-me/CLIProxyAPI` —— 把订阅暴露成 OpenAI 兼容 `/v1/chat/completions`，Hermes 直接指过去。
- 机制：`claude -p ... --output-format stream-json`（Max 订阅）/ `codex exec --json`（Pro 订阅）headless，**env 先消毒**（CC 删 `ANTHROPIC_API_KEY/BASE_URL`；Codex 删 `OPENAI_API_KEY/BASE_URL`——否则被全局腾讯 key 劫持 → 401，这是旧 chat-graph consult 路没跑通的根因）。

**效果**（Claude Code 明显优于 Codex）：
- Claude/Opus 4.8 = **前沿通用模型本体**（API 与 Claude Code 同一模型），`--append-system-prompt` + 关工具可压成纯生成器 → 通用推理质量顶级。
- Codex = gpt-5-**codex** coding 专调变体，通用任务掉档、旋钮不可控 → 只配 occasional consult。

**三个必须知道的实话**：
1. ⚠️ **2026-06-15 计费变更**：subscription `claude -p` 用量先扣独立月度 Agent SDK 额度，扣完按标准 API 价计费。**"订阅=免费无限 API"窗口在关。**
2. **ToS 灰**：订阅当程序化 API 后端违反使用条款（CC/Codex 同性质）→ 封号风险。
3. **限额收紧**：Max 周封顶 + 5 小时窗 + ~40 Opus 小时/月，且和网页版 Claude 共享、Anthropic 在静默收紧。

**正确架构 = Router 按调用分流（不赌订阅永远免费）**：
```
Hermes 大脑 ──► Router(CLIProxyAPI)
                 ├─ 交互/高质量推理/consult ──► Max-Opus / Pro-Codex 订阅（省钱档）
                 └─ 后台/批量/自动化/溢出/6-15后 ──► 计量 API（腾讯LKEAP / OpenRouter）
```
订阅套利是**彩头不是地基**；真地基仍是数据主权 + 反锁死。

---

## 9. 要不要自建：vs 扣子 Coze 3.0

扣子 3.0（2026-06-01 上线）做的事和 one-creator 高度重叠：项目空间、一人+多 Agent 协作、一键接入 Claude Code/Codex CLI/OpenClaw、行业技能包、跨端同步、授权处理本地文件。

**但拿三条承重原则量它，三条全输**：文件为王❌（存字节云）、local-data-first❌（数据在字节）、反锁死❌（闭源云锁整条脊柱）。

**结论**：
- 扣子 3.0 是**一只很好的手**（行业技能包/快速搭 agent 可调用），**不是脊柱**——和 Hermes/CrewAI 同理，只是它是闭源云、更危险。
- **要不要自建本质是价值题**：你是否真在乎数据主权+反锁死。在乎 → 建（薄 glue）；不在乎 → 直接用扣子 3.0，它今天就能用。
- **两全混合**：扣子当一只手，脊柱留本地。不必二选一。

---

## 10. MVP 路线（建零模块，把缺口连成一条能演示的链）

按依赖排，每步都是配置或几十行 glue：

1. `docker compose up` 起 **Hermes**，memory dir 指向 `notebook/` git 仓库，model 经 **推理 router** 走 Max-Opus 订阅（fallback 腾讯/OpenRouter）。
2. **hermes-webui** 指向 Hermes → 立刻有 chat+流式+工具进度+审批+文件+cron，**0 前端代码**。
3. 写 `tools/skills/claude-code/SKILL.md` + 一个 workmode → chat 里"改这个 bug"就下派 CC。
4. 开 Hermes `approvals.mode: manual` → CC 动文件时审批卡片弹出，`/v1/runs/{id}/approval` 回灌。**HITL 闭环。**
5. `notebook/` git auto-commit hook → 记忆/决策/runlog 版本化可迁移。
6. （省钱验证）修通订阅 router 的 env 消毒 → 确认一个 Max 账号驱动大脑。

跑通 = chat 进 → Hermes 推理 → 派 CC → 撞闸门 → 弹审批 → 人批 → 续跑 → 落 notebook(git)。**你写的代码：几个 SKILL.md + 一个 git hook + workmode/state schema。**

后续增量：OpenHands skill → CrewAI crew（真要多角色时）→ SilverBullet 接 notebook → CopilotKit 统一看板（真要平级多 agent 时）。

---

## 11. Repo 结构（compose 优先，glue-only）

```
one-creator/
  docker-compose.yml          # ★核心★ Hermes + hermes-webui + 推理router + MCP servers (+CrewAI/OpenHands 延后)
  .env                        # 各服务 endpoint / 订阅与计量 API 配置
  brain/
    hermes.config.yaml        # approvals.mode · model(指 router) · memory dir · skill 源
  notebook/                   # ★source of truth★ git 仓库（见 §6 目录约定）
  tools/
    skills/claude-code/SKILL.md      # ⑤ claude -p / workmode 引用
    skills/codex/SKILL.md            # ⑤ codex exec --json（consult workmode）
    skills/openhands/SKILL.md        # ④ openhands --headless --json（延后）
    mcp/*.yaml                       # github / filesystem / browser MCP servers
  crews/                      # （延后）CrewAI 项目，对外是一个 /kickoff REST 服务
  router/                     # 推理 router 配置（CLIProxyAPI / CCProxy）
  glue/                       # 唯一自写代码
    git-autocommit-hook       # notebook auto-commit
    state-registry            # session pin/resume
    (ag-ui-adapter)           # 仅当将来要统一平级多 agent UI 才写
```
目录哲学：**`glue/` 之外每个文件夹都是"配置一个开源件"，不是"实现一个模块"。**

---

## 12. 开源复用清单 vs 自写 glue

| 该复用（不造） | 角色 |
|---|---|
| **Hermes Agent**（OpenAI API + HITL approval + skills + memory + cron） | 大脑 |
| **hermes-webui** | 看板/前端（chat+审批+skill+文件+cron） |
| **MCP servers**（github/fs/browser/...） | 工具 |
| **Claude Code / Codex / OpenHands** | coding 手 |
| **CrewAI** | 多角色 crew 手（延后） |
| **obra/superpowers** 等 CC 插件 | 手的 workmode 能力包 |
| **SilverBullet / Foam** | notebook 编辑器 |
| **CLIProxyAPI / claude-max-api-proxy / CCProxy** | 推理 router（订阅↔计量分流） |
| **AG-UI / CopilotKit**（Phase 2） | 平级多 agent 统一 UI |

| 该自写（只有 glue） | 量级 |
|---|---|
| 几个 `SKILL.md`（把手注册成工具） | 小 |
| `notebook/` git auto-commit hook | 小 |
| workmode 声明 schema + state registry | 小 |
| 订阅 provider 的 env 消毒 | 极小 |
| （Phase 2）AG-UI 事件转译器 | 中（仅多后端统一 UI 时） |

---

## 13. local-first / 反锁死 checklist

- ✅ source of truth = `notebook/` 的 Markdown+Git；任一工具死了文件还在。
- ✅ 每个外部能力藏在 SKILL.md / mcp.yaml / compose service 后 → 删一个文件/一段 compose 即拔掉。
- ✅ 模型经 router，订阅与计量双通道，不绑单一 provider，不赌订阅免费。
- ✅ 协议是开放标准（AG-UI/MCP/A2A）→ 前端、工具、子 agent 都可替换。
- ✅ Hermes/hermes-webui/OpenHands/CrewAI/SilverBullet 全开源可自托管。
- ✅ 闭源云（扣子等）只当手，不放数据/编排。

---

## 14. 风险与未决

| 项 | 风险/未决 | 处置 |
|---|---|---|
| 订阅当 API | ToS 灰 + 2026-06-15 计费变更 + 限额收紧 | router fallback 计量 API；订阅只跑交互/高质量 |
| 嵌套 HITL | 手自己的 `canUseTool` 闸门冒泡到 Hermes | MVP 让手沙箱 yolo + Hermes gate 单点；Phase 2 抄旧 chat-graph know-how |
| 多后端统一 UI | Hermes/CrewAI/OpenHands 还没都原生说 AG-UI | 单脑收敛 → 暂不需要；真需要再写转译器 |
| Hermes 单点 | 所有东西经一个 agent loop（非真并行平级 agent） | 一人公司 MVP 可接受；平级需求出现再上 AG-UI/A2A |
| workmode 漂移 | 手的记忆/插件版本与 notebook 不一致 | hash 保护 + git 版本化（旧 chat-graph 借鉴点 J） |

---

## 附：与旧 chat-graph 的关系

旧 chat-graph 的**架构**放弃，但**经验资产可抄**（抄自己 = 最高效复用）：
- CC `canUseTool` 干净 unwind + `--resume <sessionId>` 续跑（→ §4 嵌套 HITL、§7 state registry）
- consult-registry 的 `claude -p` / `codex exec` 订阅接法（→ §8，注意 env 消毒）
- Role Synthesis Stack 决策：project 顶层、role 折叠 folder（→ §6、§7）
- toolhub/USAGE.md 的 A2A data payload 14 维 workmode 控制面（→ §7）
- Hermes 借鉴点（§-分隔记忆、provenance、生命周期、skill hub 双向转换）—— 现在直接由 Hermes 原生提供

---

*文档维护：每完成一个 §的落地或外部开源件有重大变更，更新对应章节状态。*
