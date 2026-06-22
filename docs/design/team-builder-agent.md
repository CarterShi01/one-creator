---
doc: design
title: "team-builder × team-ops 重构计划:从 prose-bash agent 到 tool-calling agent"
adrs: ["0025", "0033", "0034", "0036"]
status: proposal
last_reconciled: "2026-06-23"
---

# team-builder × team-ops 重构计划

> 状态:**提案(待 founder 评审 → 落 ADR → 实施)。** 缘起:实际体验下来 team-builder + team-ops 仍"不可用";本文从 agent 系统设计角度给出根因诊断 + 目标架构 + 分阶段优化 + 目录重组。

## 0. 一句话

team-builder(管理团队的唯一 chat 入口,Hermes profile)+ team-ops(9 站流水线,每节点一组工具)= **一个用对话管理"唯一 team 真相源"的 agent**。当前它是"被 prose 指挥的终端 agent",目标是把它做成标准的 **tool-calling agent**:底层工具层 → 经描述路由暴露给这个特殊 agent → builder 当 chat 入口调它们完成 9 站。

## 1. 根因诊断:为什么"不可用"

| # | 症状 | 根因 |
|---|---|---|
| 1 | 每次做得不一样、跳步、忘门 | **工具不是工具,是"文档里的 bash 字符串"**:agent 靠 `terminal` + 96 行 `team-ops-lifecycle` skill 被 prose 告知去 `bash …/oc-discover.sh skill <kw>`。每次从文档重构脚本路径/模式/参数,无参数校验、无结构化结果、靠解析 stdout。 |
| 2 | 多步链断裂 | **无工具调用闭环 / 无状态机**:discover→vet→write→install 只活在模型工作记忆里,跨长对话自我编排 → 漂移。 |
| 3 | 走到一半死路 | **一半工具是占位**(scanner/promptfoo/skill-creator 装时 HITL)→ 端到端跑不完。 |
| 4 | 没有真调研力 | profile 只 bind 了 `team-ops-lifecycle`+`skill-creator`;**research/arxiv/github/blogwatcher 等基础 skill 没配上**,发现只靠 curl 索引。 |
| 5 | 两个入口打架 | team-builder(webui chat)vs `/team`(CC 手命令)重叠,没让 `/team` 退位。 |
| 6 | (架构原因) | team-builder 是 Hermes profile,按 ADR 0009 **不消费 brain-mcp** → 唯一工具接口只剩 terminal。**但 profile 可以配自己的 mcp_servers**(lark-mcp 即如此)→ 这是突破口。 |

**总结**:不是细节问题,是架构问题——**工具层没做成"工具",编排没做成"流程"**。

## 2. 目标架构

```
┌─ team-builder(Hermes profile)= 唯一 chat 入口 ───────────────────┐
│  瘦身份(SOUL:OC 背景 + 角色边界)+ 决策剧本(slim lifecycle skill) │
│  不再背 bash;按需调下面的「真工具」完成 9 站                          │
├────────────────────────────────────────────────────────────────┤
│ A. team-ops 工具层 = `team-ops-mcp`(stdio MCP,wrap 现有脚本)      │
│    team_discover / team_evaluate / team_vet / team_write /        │
│    team_apply / team_checkup —— typed 入参 + 结构化 JSON 出         │
│    描述路由 = MCP 工具描述,Hermes 自动让 agent 选对工具             │
├────────────────────────────────────────────────────────────────┤
│ B. 补充能力 = research / arxiv / github / blogwatcher 基础 skill   │
│    经 roster `bind` 配到这个 profile(现有 team 设计直接支持)        │
├────────────────────────────────────────────────────────────────┤
│ C. 底座 = team/scripts/ 编译器(roster_v2→manifest→projector→      │
│    gen-profiles→install-team);apply 工具包 oc-team-apply 调它      │
└────────────────────────────────────────────────────────────────┘
```

**两个层次要分清**:
- **工具层(A)= agent 要调的"动作"** → 做成 typed MCP 工具(结构化、可校验、有结果)。
- **底座(C)= 工具背后的"团队编译器"** → 留在 `team/scripts/`,是 Makefile 性质的基建,工具调它、agent 不直接碰。

**为什么用 MCP 而非继续 skill+bash**:MCP 给的是一等公民 function-calling(name+typed args+JSON 结果),这是可靠 tool-use 的前提;skill 适合承载"方法论/知识",不适合承载"动作"。所以:**动作 → MCP 工具;方法论 → 瘦 skill**。

## 3. 优化计划(分阶段,按可用性 ROI 排序)

### Phase 1 — 翻盘(让它"能用")

**R1 ⭐ `team-ops-mcp`:把 team-ops 脚本包成 typed MCP 工具,配到 team-builder profile。**
- 形态:**stdio MCP server**(同 lark-mcp 范式),由 Hermes profile 拉起;非新容器、非重写——给已有 `oc-discover/oss-health/vet/checkup/oc-team-apply` 套一层薄 shim。
- 工具清单(每个 = 一个 9 站节点):
  | 工具 | 包的脚本 | 入参 | 出 |
  |---|---|---|---|
  | `team_discover` | oc-discover.sh | `kind:enum(mcp/plugin/profile/skill)`, `query` | 候选数组(name/desc/repo/match/safety_gate)|
  | `team_evaluate` | oss-health.sh | `repo:"owner/name"` | `{license,stars,forks,open_issues,desc}` |
  | `team_vet` | vet.sh | `target`, `kind` | findings 数组 + gate 结论(未装扫描器→降级 checklist)|
  | `team_write` | skill-creator/模板 | `kind`, `name`, `spec` | 写好的 as-code 草稿路径 + diff |
  | `team_checkup` | checkup.py | `mode:enum(roster/resource/usage)` | 体检报告(孤儿/缺描述/混淆/用量)|
  | `team_apply` | oc-team-apply.sh | `message`, `deploy_only?` | commit short-sha + 部署结果 |
  | `team_roster_read` | cat roster/resources/squad | `what` | 当前真相(防"凭印象答")|
- 注册:team-builder 的 `config.yaml` 加 `mcp_servers: team-ops`。selftest 校验工具集 == 节点集。
- 验收:在 webui chat 里说"给 idea-factory 找个网页抓取能力",agent **调 `team_discover(skill,"scrape")` → `team_evaluate` → `team_vet` → `team_write` → `team_apply`** 一气呵成,无需人贴 bash。

**R3 给 profile bind 基础 skill。** roster 里 team-builder `bind` 加:`{skill: research}` `{skill: arxiv}` `{skill: github}` `{skill: blogwatcher}`(名以 resources.yaml 实际登记为准;缺的先在 registry 登记)。让它**真能调研**一个能力,而非只 curl 索引。一行一个,现有设计直接支持。

### Phase 2 — 一致 + 跑得完

**R2 把 `team-ops-lifecycle` skill 瘦成"决策剧本"。** 删掉所有"怎么 bash"(进了 R1 工具),只留:① L1/L2/L3 怎么判 ② 9 站调哪个工具 ③ 门(HITL 在哪、第三方=不可信)。从"操作手册"变"playbook"——agent 用它**排序工具调用**,不用它记命令。

**R5 关占位死路。** 零摩擦的两个(gitleaks MIT、promptfoo MIT)真装进 team-builder 环境,让 vet/eval 跑完;装不了的工具在 `team_vet`/`team_write` 里**降级成人工 checklist**(返回"待人工核验项"),绝不报错死路。

### Phase 3 — 干净 + 可靠

**R4 统一入口。** team-builder(webui chat)= 唯一管理入口;`/team`(CC 手)退成**只读咨询薄壳**(查 `team_surface`/`team_resources`,任何改动一律回"去 team-builder 聊")。SOUL 已声明"几乎唯一真入口",架构补齐。

**R6 钉 tool-use 强模型。** 确认 team-builder 的 `brain-model` 路由到强 tool-calling 的 Claude(SOUL 已写默认 Anthropic;验证落实,必要时 profile 级 pin)。

## 4. team-ops 目录重组(按 pipeline 节点)

### 为什么重组(判断:值得,但绑定 R1 一起做)
当前 team-ops 混着**方法论文档 + 节点工具(扁平)+ routing-eval + test**,且流水线后半(write/apply/install)散在 `team/scripts/`。单看现在 9 个扁平文件勉强能忍,**但一旦上 R1**(每节点从 1 个脚本长出 {脚本 + config + MCP 工具 + schema}),扁平就乱了。**所以借 R1 一起按节点重组,不为美观单独 churn。**

### 业界惯例(tool-calling 系统怎么组织)
- **MCP reference servers / LangChain `tools/<integration>/` / CrewAI `tools/<tool>_tool/`**:**一个子目录 = 一个工具/能力**,内部布局一致(定义/schema + 实现 + 测试 + 文档)。
- **通用模式**:① 按能力/域分目录,不按文件类型;② **可执行工具**与**知识/方法论**分开;③ MCP server 把同域工具聚一处。

### 目标结构
```
team/team-ops/
  README.md                     # 流水线地图 + team-builder 怎么用(入口文档)
  pipeline/                     # ← 可执行节点工具,一节点一子目录(对齐惯例)
    discover/
      discover.sh               # = 原 oc-discover.sh
      sources.yaml              # 抽出硬编码的 registry/marketplace/awesome-list 端点
    evaluate/
      health.sh                 # = 原 oss-health.sh
    vet/
      vet.sh
      scanners.yaml             # 哪些扫描器 + 安装提示 + 降级策略
    checkup/
      checkup.py                # 治理 + 体检(roster/resource/usage 三模式)
    write/                      # [Phase2] skill-creator glue + roles/<role>.md 模板
    apply/
      apply.sh                  # = 原 team/scripts/oc-team-apply.sh(移入,见迁移)
  mcp/                          # ← R1:team-ops-mcp(wrap pipeline/* 成 typed 工具)
    server.py
    tools/                      # 一文件一工具:discover.py evaluate.py vet.py …
    schema/                     # 各工具 typed I/O 契约
  methodology/                  # ← 纯知识层(非工具)
    binding.md  patterns.md  STEWARDSHIP.md
  routing/                      # ← routing-eval 子系统,原样保留(已隔离得好)
  selftest_lifecycle.sh
```
**原则**:`pipeline/<node>/` = 动作的家(脚本 + 该节点 config),`mcp/` = 把它们暴露成工具,`methodology/` = 知识,`routing/` = 独立子系统。team/scripts/ 编译器**不动**(它是底座,不是 team-ops 节点)。

### 迁移步骤 + 引用更新清单(机械、可逐项核对)
1. `git mv` 四个脚本进 `pipeline/<node>/`(改名去 `oc-`/`oss-` 前缀,目录已表达语义)。
2. `oc-team-apply.sh`:从 `team/scripts/` 移入 `pipeline/apply/apply.sh`。**它是 apply 节点,归属 team-ops 更顺。**(决策点:也可保留原位只在文档引用——见 §5。)
3. 更新引用(漂移即 CI 红,逐项):
   - `resources.yaml` 的 `endpoint:` 字段(oc-discover/oss-health/vet/checkup 的 cli 条目)→ 指新路径。
   - `team-ops-lifecycle` skill 里的脚本路径 → 改成"调 `team_*` 工具"(R2 一起)。
   - `team-builder` SOUL 里 `team/scripts/oc-team-apply.sh` → 新路径(若移)。
   - `selftest_lifecycle.sh` 的路径。
   - `docs/design/team-ops-ecosystem-glue-plan.md` 的脚本引用。
4. `check_doc_drift.py` + `validate_roster.py` 必须全绿;补一条 selftest:`mcp/tools/*` 集合 == `pipeline/*` 节点集 == resources.yaml 注册集(三方一致,对齐 [[consistency-invariants-as-ci-rules]])。

## 5. 决策点(请 founder 拍板)
1. **oc-team-apply.sh 移不移?** 移入 `pipeline/apply/` 更内聚(代价:更新刚提交的 SOUL 引用);或留 `team/scripts/`(理由:它调编译器,算"半底座")。**建议移**——它是流水线节点,SOUL 引用一行更新可控。
2. **team-ops-mcp 的运行形态:** stdio(profile 拉起,最简,建议)vs http(像 brain-mcp 独占端口)。**建议 stdio**(同 lark-mcp,零端口管理)。
3. **基础 skill 范围:** research/arxiv/github/blogwatcher 是否够?要不要 web-search/rss?**建议先这 4 个**,跑起来再加。
4. **是否同时把 team/scripts/ 的"build vs deploy"也分目录?** 本提案**不动**它(避免一次动太多);留作后续。

## 6. 实施次序与验收
| 步 | 做 | 验收(可观测) |
|---|---|---|
| 1 | R1 team-ops-mcp 骨架(先包 discover/evaluate/checkup 三个已能跑的)+ 目录重组 | webui chat 里 agent 用 `team_discover`/`team_checkup` 工具,非 bash |
| 2 | R3 bind 基础 skill | agent 能 `research` 一个能力出带引用结论 |
| 3 | R2 瘦 skill + R5 装 gitleaks/promptfoo + 补 vet/write 工具 | 找能力→vet→写→apply 端到端不死路 |
| 4 | R4 `/team` 退位 + R6 钉模型 | 单入口、连续多工具调用稳定 |
每步过 `validate_roster` + `check_doc_drift` + 新增 `selftest_team_ops_mcp`;CLI 真实联网/装验证留 deploy-time。

## 7. 风险 / 边界
- **glue-only 守住**:team-ops-mcp 是**wrap 现有脚本的薄 shim**(非重造分析/扫描引擎);基础 skill 走 Hermes 原生 bind(非自造)。
- **第三方装 = HITL**:gitleaks/promptfoo 等装进运行时仍创始人拍板;工具只"装了就调、没装就降级"。
- **改运行栈 = 门**:注册 team-ops-mcp 到 profile + 重启 = 上线动作,先方案后 YES。
- **不可逆动作**:目录 `git mv` + 引用更新一批做、一次过 CI,避免半迁移态。

## 8. 未来设计点(backlog,待设计实现)

### 8.1 情境感知:project + hand 边界感知(★大设计点,✅已实现 2026-06-23)
> 落地:`team_hands`(engines.yaml 能力卡 excels_at/strengths/probe + 探活)+ `team_project_context`(squad+memory+board 聚合)两个 team-ops-mcp 工具 + SOUL"先加载情境"指令。selftest 工具集 8 + 每手有 card.excels_at。
team-builder 现在能管 roster,但缺**情境感知** —— 升到"情境感知的团队顾问"还差 project + hand 两维。

**设计原则(agent 专家定调,2026-06-23 与创始人讨论敲定):不做静态说明书。**
静态文档描述"项目都有啥/手都有啥"= 快照,当天过期 → agent 据快照判断 = 回到"凭印象"反模式(我们做 `team_roster_read` 正是为消灭它)。三类知识分开放:
| 知识类型 | 例子 | 放哪 |
|---|---|---|
| 稳定元模型 | 手分 none/cc/codex;squad 是啥 | SOUL(OC 背景)✓ |
| 慢变能力卡(说明书味)| CC 擅编码/PR/有 hook;Codex 擅 Windows GUI | **as-code:`engines.yaml`**(工具来端,非塞 prompt)|
| 动态实例态 | 现有哪些项目/squad/进度;哪些手在线 | **工具 live 查**,绝不写死 |

#### (a) project 维度 — `team_project_context(slug)`
现场聚合**脑侧数据**成项目画像(team-builder 在脑容器够得到,不碰远端手 repo,不违反失明)。返回**原料,不算缺口**(创始人定:gaps 由 LLM 判断,工具只给料):
```
{ slug,
  squad:    {roles:[…], resources:{skill/mcp/plugin}},      # 启用了谁/什么(hermes-home/projects/<slug>/squad.yaml)
  identity: {about, stage, constraints},                     # 项目画像,见下「身份来源」
  board:    {todo, doing, done, blocked}                     # 进度(kanban 该 slug 板)
}
```
- **身份来源(创始人「听你的」→ 定)**:主源 = 脑侧已有数据自动聚合(`projects/<slug>/memory.md` reflux 决策 + squad);**可选** `hermes-home/projects/<slug>/about.yaml`(人工策展一句话+阶段+硬约束)—— **存在就读、不强制**(不新增必维护的工件;要准就策展,不策展就靠 reflux)。
- team-builder 据这张画像**自己判断缺口**(如"idea-factory squad 只有 dev/pm,要跑假设验证缺 researcher")。

#### (b) hand 维度 — `team_hands()`
现场算"手的画像":读 `engines.yaml` 的能力卡 + **探活**。返回:
```
{ hands: [ { name, status: online|offline|unprobed, card: {…见下…} }, … ] }
```
- **能力卡 schema(创始人定:更结构化、可扩充)** —— 在 `engines.yaml` 每个 engine 下加 `card:` 块,设计成可持续加字段:
  ```yaml
  card:
    display: "Claude Code"
    role: executor              # executor / brain
    maturity: production        # production / experimental
    strengths: [编码实现/重构, PR·CI·git, 有 hook→squad门·ambient注入, skill/plugin/MCP 生态最全]
    constraints: [headless 走计量池(订阅红线), …]
    seat: { supports: [skill, mcp, plugin, subagent, hook] }   # 座位约束:能装哪些资源
    when_to_use: "coding / repo 操作 / 需 hook 或最小权限 subagent"
    probe: { kind: bridge|mcp|self, target: <socket/endpoint> }  # 探活方式
  # 未来可加:cost_profile / region / auth_state / skill_inventory …
  ```
- **探活(创始人:能简单实现就真 ping)**:按 `card.probe.kind` ——
  - `mcp`(Codex/Windows 手:a-win/a-cu/a-browser 在 `OC_WIN_TS_IP:89xx`)→ TCP/HTTP 可达探测(便宜,实现);
  - `bridge`(CC 手)→ 查 bridge 心跳/ socket;
  - `self`(Hermes,hand:none)→ 恒 online。
  - 探不动的标 `unprobed`(不死路)。

#### 衔接 + 落地
- 两工具都进 **team-ops-mcp**(延续 R1 范式);engines.yaml 加 `card:` 块(as-code,checkup 可治理)。
- **SOUL/skill 薄指令**:"聊具体项目 → 先 `team_project_context(slug)`;要派活/选手 → 先 `team_hands()`。据 live 情境判断缺口/选手,不凭印象。"(与 R1"先拿事实"同款)
- 建在:squad 模型(ADR 0038/0039)+ `hand`×`project` 两轴(ADR 0034)+ `engines.yaml`/bridge 之上。

#### 实现步骤(建议序)
1. **engines.yaml 加 `card:` 块**(cc/codex/hermes 各一张能力卡)+ 一条 selftest 校验每个 engine 有 card。
2. **`team_hands()`**:读 card + 按 probe.kind 探活 → 先做(自包含,不依赖项目数据)。
3. **`team_project_context(slug)`**:聚合 squad + project memory + board(+ 可选 about.yaml);board 读路径复用 kanban_tools。
4. **SOUL/skill** 补"先加载情境"指令 + selftest 工具集从 6 → 8。
5. 部署 + `hermes mcp test` + `hermes -z` 真跑闭环验证。

> 记录 2026-06-23(创始人讨论敲定 4 项决策:身份来源听 agent 专家、能力卡更结构化可扩充、ping 能做就做、gaps 归 LLM)。
