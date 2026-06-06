# 方法论与角色能力管理 — Hermes 正交概念 · skill 策展 · 业界标准

> 多轮调研的汇总:vendored Hermes 源码文档核实 + 社区最佳实践 + 业界标准方案。
> 配套:[`docs/workflow-playbook.md`](workflow-playbook.md)(日常工作流)· [`docs/role-team.md`](role-team.md)(角色机制)· [`docs/role-team-setup.md`](role-team-setup.md)(立队手册)。
>
> 用途:回答"我定义了几个角色 + 想用 ECC,关系是什么?能力在哪管?项目间要不要隔离?要不要自研一套?"
>
> 可信度标注:✅ 一手源码/官方文档核实 · 🟡 社区共识/强推断 · ⚠️ 自报数字或未实测。

---

## 0. 一句话主线

> **能力(skill + tool)挂在 profile 上,Hermes 用「per-profile skills/tools + profile-distribution」成熟地管它;
> 社区集合(ECC 等)是货架,你按角色挑 skill 装进对应 profile;角色全局共享、项目用 board 分开、不复制 profile;
> "挑哪个、钉哪版、给谁" 用业界标准格式声明(不自研包管理器)。**

不自研、glue-only:装/同步/打包/钉版本全是已解决的问题,你只做"选择 + 声明"。

---

## 1. Hermes 里真正正交的三个概念(数据模型,✅)

| 正交轴 | 是什么 | 装在哪 | 大白话 |
|---|---|---|---|
| **profile** | 身份 + 能力包:SOUL + skills + tools(MCP)+ memory + 凭证 + cron | 独立的 `~/.hermes/profiles/<name>/` 目录 | **"谁"在干**(架构师/后端/QA) |
| **workspace/project** | `terminal.cwd` —— 在哪个目录干活 | `config.yaml` 的 `terminal.cwd` 或 **Kanban board 的 `--default-workdir`** | **"在哪"干**(monge-ai / 别的项目) |
| **model** | 用哪个 LLM | `config.yaml` 的 `model.default`,可 per-task 覆盖 | **"用哪个脑子"** |

- **一个 profile = 一个独立 home 目录,内含自己的 `skills/` 和 MCP 配置**(profiles.md:11/123)。"这个 profile 有什么 skill、什么 tool" 是它的固有属性,答案就在它目录里。
- **干活的最小单位 = profile**:你聊天对话的"大脑"就是当前激活的 profile;它派活是把 Kanban 卡的 `assignee` 指给别的 profile,按各 profile 的 `--description` 路由。
- **profile ≠ 沙箱**(profiles.md:125「Profiles do not sandbox the agent」):它隔离的是**状态**(memory/session/凭证),**不隔离文件系统**。真隔离靠 sandbox / `terminal.cwd` 纪律。

---

## 2. profile 的能力在哪管?——Hermes 三件套(✅,成熟机制)

| 管什么 | 机制 |
|---|---|
| 这个 profile 有哪些 **skill** | `<profile> skills list/install/inspect/update`(每 profile 独立);`hermes update` 自动把 bundled skill 同步到**所有** profile,你改过的永不覆盖(profiles.md:204) |
| 这个 profile 有哪些 **tool** | 每 profile 自己的 MCP 配置(`hermes tools` / mcp.json)+ config.yaml 的 toolsets |
| 把**整个 profile**(SOUL+skills+tools+cron)打包/版本化/换机重装 | **profile-distribution**:打成 git repo,`hermes profile install github.com/you/architect`,git tag 版本化,更新时只换能力、不动 memory/凭证(profile-distributions.md) |

**关键(✅):profile 的 `--description` 可由 "installed skills + model" 自动生成,orchestrator 按它路由。**
→ 你给某 profile 装什么 skill,**直接决定大脑把什么活派给它**。skill→profile 映射不是装饰,是路由依据。

> **结论:能力管理是 profile-centric 的成熟机制,无需自研。** 见 §4、§7 的"声明层"定位。

---

## 3. 方法论放哪?CLAUDE.md vs skill 的二分法(🟡 社区共识)

> **CLAUDE.md/AGENTS.md = 永远在线的上下文;skill = 按需加载的上下文。**(progressive disclosure,省 token)
> - 一条规则**几乎每个任务都遵守** → 进 repo 的 **CLAUDE.md/AGENTS.md**(always-on)。
> - 一个**只是偶尔要跑**的特定流程(PR 审查清单、生成 changelog、TDD) → 做成 **skill**,挂到角色 profile。

**"放哪" 决策表(官方 + 社区综合):**

| 这是什么 | 放哪 | 加载方式 |
|---|---|---|
| 项目铁律 / 每任务都遵守的约定 | repo 的 **CLAUDE.md / AGENTS.md** | always-on |
| 偶发的特定流程(TDD/审查/changelog) | **skill**,挂到对应**角色 profile** | 按需(progressive disclosure) |
| 角色身份 / 人格 | profile 的 **SOUL.md** | always-on(该 profile) |
| 外部系统连接 + 凭证 | profile 的 **MCP(tools)**,按角色发工具箱 | 调用时 |
| 整个角色打包复用 / 换机 | **profile-distribution**(git tag) | install/update |
| "采纳哪些 skill、钉哪版、给哪个角色" 的声明 | **oc-pattern**(声明清单,版本控制) | setup 时应用 |

---

## 4. 要不要自研一套"挑着用 + 钉版本 + 分给谁"?——不要(✅,业界已标准化)

| 子问题 | 业界成熟方案 | 自研? |
|---|---|---|
| 清单/分发格式 | **Claude Code 插件市场标准**:`.claude-plugin/marketplace.json` + 每插件 `plugin.json` | ❌ 用标准 |
| 钉版本 | 插件源支持 `ref`(tag/分支)和 **`sha`(精确 commit)**;官方明说 **sha = 生产推荐的可复现锁定** | ❌ git sha 就是锁 |
| 包管理器(装/列/更新) | **`ccpi`**(`ccpi search/install/list/update`)、`npx ecc-install`,以及 **Hermes 自带 `hermes skills`** | ❌ 现成 CLI |
| "分给谁"(skill→角色) | **一个插件 = 一个 bundle**(agents+skills+commands);"一个角色 + 它的方法论" = 一个插件 | ⚠️ 用标准格式表达"选择决策",不造系统 |

> ⚠️ 注意两点:① marketplace 的 JSON schema **Anthropic 尚未正式发布**(官方 marketplace.json 里链的 schema URL 实际 404),是**事实标准**而非已批准标准;② **格式 = SKILL.md + YAML frontmatter,是 `agentskills.io` 开放标准,跨 Codex/Gemini/Cursor/Copilot 通用**——选它不锁死。

**给 one-creator 的取舍:** oc-pattern 的声明**应采用标准 `marketplace.json` 格式**(而非早期草稿的自定义 TSV),符合项目"标准名优先于自造抽象"的原则。

---

## 5. 角色与项目:全局复用,**不按项目隔离**(✅ + 🟡 双向印证)

- **角色(architect/backend/qa)全局共享、跨项目复用**——这是跨项目复利来源。社区:"create a skill once and apply across multiple projects";SKILL.md 跨工具通用。
- **项目之间靠 "workspace + 独立 Kanban board" 分开,不靠复制 profile**:
  ```
  同一个 architect profile
     ├─ monge-ai board   (--default-workdir /workspace/monge-ai)
     └─ 别的项目 board    (--default-workdir /workspace/other)
  ```
  **board 带项目位置,profile 带身份/能力。**
- **"每项目复制一套 role profile" = 反模式**(浪费 + 杀跨项目复利;见本仓 `CLAUDE.md`)。
- **唯一该拆独立 profile 的情况:某项目真要换身份/换凭证/换模型**(`--clone` 后改 `.env`,profiles.md:53)。monge-ai 不需要。

**角色纪律(✅ Hermes kanban-orchestrator skill 强制):**
> worker 不 fan-out、不路由别的活;orchestrator 不做实现。每个状态只有一个角色能推进(todo→ready→running→done),避免写竞争。

**工具按角色发(🟡 社区共识):** 每个 agent 配自己的 MCP——backend 给代码/测试 MCP,sales 给 CRM MCP,凭证随角色隔离。

---

## 6. 实例:monge-ai 的 role 和 ECC 是什么关系?

**ECC = 供货商;你的 role profile = 消费者。** 不"用 ECC"整体,而是从 ECC 挑 skill 装进需要它的 role:

```
ECC(251 个 skill 的货架)
   └─ 挑 security-review  ──install──▶  qa profile 的 skills/
   └─ 挑 backend-patterns ──install──▶  backend profile 的 skills/
   └─ 其余 240+ 个         ──不装──▶  留货架上,要了再取(防 context 爆)
```

> ⚠️ **两条消费链的坑(待实测)**:ECC 是 **Claude Code 插件**格式。
> - ECC 的 **skill(SKILL.md,开放标准)** → 大概率能被 `hermes skills install` 吃进 profile,**但尚未实测确认**。
> - ECC 的 **subagent(CC 子代理格式)** → 给 **Claude Code 这只"手"** 用,不属于 Hermes profile。
> **规则:给"脑"的角色装 skill,给"手"的 Claude Code 配 CC 插件——别混。** 规模化前,先拿 qa profile + 一个 ECC skill 走通一次,确认通路。

---

## 7. oc-pattern 的定位(声明层,不重造)

Hermes 已有成熟的能力管理(§2)+ 业界已有标准格式(§4)。所以 **oc-pattern 只是一薄层声明**:
- **记录"我采纳哪些 skill、从哪个源、钉哪个 sha、给哪个角色 profile"**,版本控制在 one-creator 里,可复现、可换机重建。
- **格式用标准 `marketplace.json`**(待 §6 实测确认 Hermes 消费通路后定稿),不用自定义 TSV。
- **一个应用脚本** 照声明跑 `hermes skills install`(幂等)。
- 真正的安装/同步/打包/钉版,交给 Hermes 三件套 + git sha,oc-pattern 不碰。

> 对应关系:声明 ≈ vendor 钉上游 · 应用脚本 ≈ up.sh · 自研 pattern ≈ glue。与本仓 vendor-pin-glue 哲学同构。

---

## 8. 社区集合货架(发现源,选择性采纳)

| 源 | 是什么 | 角色 |
|---|---|---|
| [`obra/superpowers`](https://github.com/obra/superpowers) | 方法论(plan/TDD/review/worktree),94k★,已进 Anthropic marketplace | ⭐ 核心(Hermes 已 bundled 改编版,优先用 bundled) |
| [`anthropics/skills`](https://github.com/anthropics/skills) | 官方能力 skill(pdf/docx/pptx) | 按需 install |
| [`affaan-m/ECC`](https://github.com/affaan-m/ECC) | 63 agent / 251 skill(自报),语言专项 reviewer + security-review | 选择性采纳给 backend/qa |
| [`wshobson/agents`](https://github.com/wshobson/agents) | 80 plugin,元数据模型 token 高效(注册 ~300 token/plugin,装 5–10 个才 2–4k) | 按角色装 |
| [`hesreallyhim/awesome-claude-code`](https://github.com/hesreallyhim/awesome-claude-code) | 人工策展索引(36.8k★) | **发现源**,不直接装 |

**铁律:策展不全装。**(✅ wshobson token 数据 + ECC 251 skill 全装必爆 context)每条 skill 必填"给哪个角色",pin 死,优先用 bundled。

---

## 附:来源分层(强→弱)

- **最强(一手源码/官方文档)**:Hermes profiles.md / profile-distributions.md / features/skills.md / kanban.md(vendored + GitHub);Claude Code 官方 plugin-marketplaces / plugins-reference 文档。
- **强(社区共识,多源一致)**:CLAUDE.md vs skill 二分法、subagent vs agent-team、按角色发 MCP(Dean Blank / antstack / foojay / claudefa.st)。
- **中(自报数字)**:ECC 63/251、jeremylongshore 2810、VoltAgent 1000+——各仓 README 自报,未逐个 clone 核实;但"全装爆 context"有 wshobson 官方 token 数据撑底。
- ⚠️ **未实测**:`hermes skills install` 能否直接消费 ECC 的 CC 插件格式(§6 待验);marketplace schema 未正式发布(§4)。
- ⚠️ Hermes 源码事实绑定当前 vendored 版本(v0.15.x);具体子命令名以该版本为准。
