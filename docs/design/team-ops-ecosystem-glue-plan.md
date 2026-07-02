---
doc: design
title: "team-ops-lifecycle 链路 × 生态工具薄 glue 方案(逐节点调研 + 分阶段落地)"
status: draft
adrs: ["0025", "0036"]
last_reconciled: "2026-06-23"
---

# team-ops-lifecycle × 生态工具薄 glue 方案

> 状态:**方案设计 + 分阶段落地中(分支 `work/team-ops-ecosystem-glue`,不进 master,待 founder review)。**
> 缘起:team-builder 照 `team-ops-lifecycle`(9 站)管团队;每站调研生态有无"强大、成熟、可薄 glue"的开源工具,**能用直接用、不自建**(glue-only)。每节点一个研究 subagent 实证(2026-06-21)。

## 评估约束(为什么有的 adopt 有的 skip)
- **team-builder 是 `hand:none`**:在 Hermes 容器内跑、有 `terminal`+`file` toolset → **能直接跑 CLI / curl**,但**用不了 CC `/plugin`**(那是 hand:cc 资源)。所以"CC 插件"形态的工具(如 find-skills)对 team-builder 不可用。
- **薄 glue 优先级**:① 纯 HTTP(curl,零安装) > ② 单 CLI(容器内可装) > ③ 需 token/SaaS(降级或弃)。
- **别重造 OC 已有**:原生 kanban_decompose 路由、ruler 投影、checkup 混淆矩阵、score_native 路由 eval —— 已有的不推荐替换。
- **第三方 = 不可信代码**:任何外部工具装进来前过 vet 节点;装/部署是 **HITL**(创始人 YES 才执行)。

## 这层在三层里的位置(底座)
team-builder 管的能力栈分三层(2026-06-23 调研):**顶层 bridge**(异步手 run-id 一致性 + 失明面)+ **中层 scope**(resources labels 双轴 hand×project + squad + per-hand 投影)= **OC 骑在 Hermes 上的薄 glue,通用 registry 给不了、不可替**;**底座**(原始 skill/mcp/plugin 的【搜索/评估/管理】)= 本文档范围 = **可骑开源件的那层**。agentregistry/ToolHive 属"底座 registry",单盒+小策展团队下**现在不值得骑**(违最简),只偷字段;详见记忆 `OC能力层+bridge对开源registry=底座非替换关系`。

## 市场对标复核(2026-06-23)
对底座四子能力(发现/评估-健康/评估-安全/评估-质量)做了一轮市场 SOTA 对标,**结论:本文档选型大体经得起对标**,且多数风险此前已自捕:
- **已自带、本轮确认**:deps.dev **无 scorecard**(④已修正,要分得跑 Scorecard CLI)· promptfoo **被 OpenAI 收购**预警(已记)· **DeepEval skip**(重叠,复核仍 skip)。
- **本轮新增三条**(此前文档没有):
  1. **发现层:OpenAgentSkill**(2026 新)—— 已接进 `oc-discover.sh skill`(排序+安全门),补 awesome-list grep 短板(见 ③)。
  2. **安全层:Invariant `mcp-scan`** —— Cisco 之外的更轻第二道(poisoning 专精)+ **Cisco YARA 78% 误报**警示、靠 LLM-judge(见 ⑥)。
  3. **质量层:Inspect AI** —— 留作将来"路由+轨迹"评估的 backlog(见 ⑧)。

## 逐节点裁决

| 节点 | 选用 | 裁决 | glue | 接入点 |
|---|---|---|---|---|
| ① 澄清需求 | — | 无工具(纯对话) | — | — |
| ② 搜内部 | 向量库/embedding | **skip(过度工程)** | — | 改为"LLM 读全表选"(28 角色/60 资源,整表塞进一次 Opus 调用比 RAG 更准、零依赖) |
| ③ 搜外部 | **官方 MCP Registry REST API** + **OpenAgentSkill resolve API** | **adopt** | S | resources.yaml `cli`(curl+jq);skill 子模式接 OpenAgentSkill(排序+安全门,胜过 grep);ccpi/Glama=maybe;find-skills=skip(hand:none) |
| ④ 评估 复用vs自写 | **deps.dev API**(Google OSS Insights) | **adopt** | S | resources.yaml `cli`(curl 免 key,拿 license+stars/forks/issues;**scorecard 需 CLI 兜底**);OpenSSF Scorecard CLI=安全分兜底;ScanCode=license 复核 |
| ⑤ 写/取 → as-code | **Anthropic skill-creator** | **adopt** | S | 装进 team-builder `skills/`(产 SKILL.md);CC `/agents`=手侧 subagent;obra/superpowers `writing-skills`=方法论模板;`roles/<role>.md`(L2/SOUL)生态无对应物→维持自有模板 |
| ⑥ vet(第三方安全) | **Cisco skill-scanner + mcp-scanner** | **adopt** | S | resources.yaml `cli`(Apache-2.0,本地 YARA 模式免 key);+ gitleaks(secret,MIT);semgrep(已注册)留代码层 |
| ⑦ 装/部署 | ruler(现有) | **维持** | — | 不替换;rulesync 仅作"触发线"(见下) |
| ⑧ 验证/体检 | **skill-creator eval + promptfoo** | **adopt** | S–M | skill 质量=**新独立线**(不进 checkup);promptfoo 接本地 cli-proxy:8317;路由仍走 score_native |
| ⑨ 维护/合并/下线 | **kanban board SQL 聚合(零依赖)** | **adopt** | S | `checkup.py --usage`(GROUP BY assignee + task_runs.outcome);Langfuse=maybe-later(LLM 级,非 STEWARDSHIP) |

## 接入细节(每个 adopt 项)

### ③ 搜外部 — 官方 MCP Registry API
- 真相源:`https://registry.modelcontextprotocol.io/v0.1/servers?search=<kw>&limit=50`(MIT,免 auth,实测可直 fetch)。
- glue:`team/team-ops/pipeline/discover/discover.py <mode> <kw>`,**四类资源**(已登记 resources.yaml `cli`,team-builder terminal 直跑,**全 live 实测通过**):
  - `mcp` → 官方 MCP Registry `…/v0.1/servers?search=`(响应 `.servers[].server.{name,description,repository.url}`)
  - `plugin` → `raw …/anthropics/claude-plugins-official/main/.claude-plugin/marketplace.json` + ccpi `marketplace.extended.json`(带 `verification.score`)
  - `profile` → `raw …/VoltAgent/awesome-claude-code-subagents/main/README.md`(name+desc+路径,grep)
  - `skill` → **① OpenAgentSkill `…/api/agent/resolve?task=<活>&agent=claude`**(免 auth;返回 选中skill+备选+`match_score`+`recommendation_reasons`+**安全门** `safety_gate`{badge/permission 提示/安全分};**2026-06-23 已接入并 live 验证**)+ **② awesome-list 粗筛兜底** + 原生 `/skills search`
- **OpenAgentSkill(2026 新,"agent skill 界的 npm")补位的正是旧 awesome-list grep 的短板**:把"活"映射成排序后的候选 + 自带审计/权限/安全分,team-builder 不必再手肉排序。当**额外货源**接(它是托管 API=外部依赖,不替自有 curl 源;不可达即降级看兜底)。
- skip:find-skills(6★ 且 CC 插件,hand:none 不可用);PulseMCP(B2B key);目录站 SPA(无可 curl 索引)。

### ④ 评估 — deps.dev API
- `https://api.deps.dev/v3/projects/<整体 percent-encode 的 github.com/owner/repo>` → **license + starsCount + forksCount + openIssuesCount + description**(免 key,**实测 2026-06**)。⚠️ 该端点**无 scorecard 字段**(调研时误以为有,已修正)。
- glue:`team/team-ops/pipeline/evaluate/health.py <owner/repo>` → 标准化 JSON 信号;已登记 `resources.yaml` `cli`。**实测通过**(semgrep/semgrep → LGPL-2.1 / 15.5k★)。
- 兜底:要 OpenSSF 安全分 → Scorecard CLI(`ghcr.io/ossf/scorecard`,需 GITHUB_AUTH_TOKEN);license 存疑 → ScanCode。
- AI-agent/skill 质量评分器:生态暂无成熟件 → 继续人肉 + 用上面评底层 repo。

### ⑤ 写/取 — skill-creator(+ superpowers 方法论)
- skill-creator(`anthropics/skills`,Apache-2.0):装进 team-builder `skills/`,7 阶段产 SKILL.md + 自带 eval(见 ⑧)。
- superpowers `writing-skills`/`brainstorming`(MIT):写作纪律/模板,抄进 OC skill 模板或装入 team-builder。
- CC `/agents`(原生):手侧生成 `.claude/agents/*.md` subagent。
- 缺口:`roles/<role>.md`(L2/SOUL)无生态对应物 → 维持 OC 自有模板 + roster 一行。

### ⑥ vet — Cisco skill-scanner + mcp-scanner(+ gitleaks)
- skill-scanner(`cisco-ai-defense/skill-scanner`,Apache-2.0,~2.2k★):静态+YARA+命令管道 taint,扫 skill/plugin 的 `curl|sh`/读凭证/外发/prompt-injection;输出 json/sarif。
- mcp-scanner(`cisco-ai-defense/mcp-scanner`,Apache-2.0):扫 MCP server tool 描述(tool-poisoning/注入);三引擎 inspect-API + YARA + LLM-judge,可独立或合用。
  - ⚠️ **YARA 单独用误报高**(2026 审计:433 工具中 YARA 标 27、真问题仅 6 ≈ **78% 误报**)→ **靠它的 LLM-judge 引擎**(judge 接本地 cli-proxy:8317,同 score_native 范式),别只吃 YARA。
  - **备选/第二道:`invariantlabs-ai/mcp-scan`**(2026 另一主力,更轻、专打 tool-poisoning/rug-pull/cross-origin shadowing,**只读 metadata**)。Cisco=语义全面但重,Invariant=poisoning 专精但轻;二者可叠(Invariant 快筛 poisoning + Cisco LLM-judge 语义)。
- gitleaks(MIT):secret 扫描,纯离线。
- semgrep(已在 resources.yaml):留作 plugin/MCP 附带**代码**的 SAST 层。
- 流水线:fetch/clone 候选 → `skill-scanner`(或 mcp-scanner)+ gitleaks + semgrep → 非空 findings = HITL 门 → 通过才 install-team。
- **装这些 CLI 本身 = deploy-time + HITL**;本方案只落"注册 + 调用 glue + 未装时降级提示"。

### ⑧ 验证 — skill-creator eval(skill 质量)+ promptfoo
- **两条线分清**:①skill 质量(新,本节点)vs ②路由(已有 checkup/score_native,不动)。
- skill-creator eval:`evals/evals.json` → with-skill vs baseline 双 subagent 跑分 → benchmark pass_rate delta。配置随 skill 走 `team/skills/<skill>/evals/`。executor 走 CC 计量通道(**禁用订阅 OAuth shim,封号线**)。
- promptfoo(MIT,Anthropic 自用):`promptfooconfig.yaml`,judge 一行接 `http://localhost:8317/v1`(同 score_native 范式);作细粒度断言/CI 回归门。
- skip:DeepEval/OpenAI evals(与 promptfoo 重叠 + 本地 grader 可靠性差;2026-06-23 复核仍 skip——DeepEval 偏 pytest-CI 门,OC 路由门已有 score_native,不重复)。
- **backlog:Inspect AI(英国 AISI,开源)** —— 它强在 **agent 轨迹评估**(评整条执行路径:每次工具调用/每步推理/每轮,非只看终答)。当前 OC 的"评 skill 质量"用 promptfoo 够;**将来若要评团队【路由+多步执行轨迹】的质量**(超出 score_native 的单步分类),再上 Inspect AI。

### ⑨ 维护 — board SQL 聚合(零新依赖)
- 关键发现:STEWARDSHIP 要的"角色被派多少/成功率"**已全在 board SQLite**:`tasks.assignee` + `task_runs.outcome`(completed/crashed/timed_out/gave_up)+ `created_at`。
- glue:`checkup.py --usage` → GROUP BY assignee 出派工数/最近 0 派工(=动态下线候选);与现有静态信号(描述薄/混淆对)合并成 STEWARDSHIP 报告。读路径复用 brain-mcp `kanban_tools`(known_boards/list_cards,内部走 `hermes_native.kb()`,ADR 0033)。
- **下线语义(founder 定:disable 或 删)**:无独立 `disabled` 字段,用现成机制 —— 软 disable=roster `tier: optional` / 解 binding(+webui 面板 `skills.disabled`);硬删=删 roster/resources 条目 → `git diff` 留痕 → `install-team` 自动 prune 出运行时。
- skip:Langfuse/AgentOps/Phoenix/Helicone —— 都是 **LLM-trace 粒度**,与 STEWARDSHIP 的 **role/card 粒度**对不上;引入=多套服务+许可/收购风险,违 glue-only。Langfuse 记 backlog(仅当未来要 LLM 级可观测=另一个问题)。

### ⑦ 装/部署 — 维持 ruler,设触发线
- OC 已"自有 IR(roster_resolver→manifest)+ 租 fan-out(ruler)" = 正确的 glue 缝;无工具胜过此架构。
- **rulesync 触发线**(`dyoshikawa/rulesync`,MIT,更活跃,hooks/permissions/subagents 一等公民):仅当 OC 的投影 IR **真要扇出 hooks/permissions/per-role 最小权限**(对齐 [[card-must-carry-role]])时,才考虑换后端;现在不换(ruler 的 skills/subagents 实验态够用)。

## 分阶段落地(D1–D5;均不进 master)

- **D1 发现+评估 glue**(③④):`oc-discover.sh` + `oss-health.sh` + resources.yaml `cli` 两条 + lifecycle §3/§4 接线。纯 curl,零安装。
- **D2 vet 扫描**(⑥):resources.yaml 注册 skill-scanner/mcp-scanner/gitleaks `cli` + lifecycle §6 vet 流水线 + 一个 `vet.sh` 包装(未装→HITL 安装提示降级)。
- **D3 维护用量**(⑨):`checkup.py --usage` SQL 聚合 + STEWARDSHIP 接线。
- **D4 写+验证**(⑤⑧):skill-creator/superpowers 注册为 team-builder 能力(deploy-time 装) + promptfoo `cli` 注册 + lifecycle §5/§8 + skill 质量线模板 `evals/` 约定。
- **D5 搜内部 prompt 改造**(②):lifecycle §2 改"LLM 读全表选";⑦ 写入 rulesync 触发线说明。

每阶段过 `validate_roster` + `check_doc_drift` + 相关 selftest;CLI 真实联网/安装验证留 deploy-time(沙箱 egress 受限,见 [[remote-hand-windows-vps-building]] 类网络纪律)。

## 风险 / 边界
- **联网 glue 已 live 实测**(2026-06,本环境 egress 通):oc-discover 四模式 + oss-health 真返结果(并据此修了 MCP `.server` 层级 + deps.dev 编码/字段两个 bug)。`--usage`(读 board)仍需 deploy 环境(无 vendor)。
- **第三方 CLI 安装 = HITL**:skill-scanner/gitleaks/skill-creator 等装进运行时由创始人拍板;glue 只负责"装了就调、没装就提示"。
- **计量红线**:skill-creator eval 的 executor 必须走计量通道,严禁订阅 OAuth shim([[oauth-haiku-shim-caused-account-ban]])。
- **promptfoo 被 OpenAI 收购(2026-03)**:留意开源治理走向;当前 MIT 可用。

## 来源(逐节点 subagent 实证)
MCP Registry API · **OpenAgentSkill resolve API** · deps.dev/OpenSSF Scorecard/ScanCode · anthropics/skills skill-creator + obra/superpowers · cisco-ai-defense/skill-scanner + mcp-scanner(+ **invariantlabs-ai/mcp-scan**)+ gitleaks · ruler/rulesync · promptfoo + skill-creator eval(+ **Inspect AI** backlog)· kanban board schema(task_runs/tasks)+ Langfuse。
> 2026-06-23 市场对标复核见上节;OpenAgentSkill 已接入 `oc-discover.sh` 并 live 验证。
