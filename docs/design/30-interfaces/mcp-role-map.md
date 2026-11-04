---
doc: design
title: "双 MCP Role 图谱"
status: current
summary: "从两个 MCP 的命令面到完整子 Role 树，统一展示职责、Skill 与 Tool 数量。"
canon_ref: interfaces
last_reconciled: "2026-11-04"
owns: [mcp-role-map]
---

# 双 MCP Role 图谱

术语索引：[Task DAG](../glossary.md#task-dag)、[Root Task](../glossary.md#root-task)、[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、
[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、
[Substrate](../glossary.md#substrate)、[Runtime Provider](../glossary.md#runtime-provider)、
[authority](../glossary.md#authority)、[principal](../glossary.md#principal)。

> 本页由 `tools/architecture/generate_mcp_role_map.py` 从当前 Contexture 声明确定性生成。
> Role 树与 Cockpit“系统与设置 → 图谱”使用同一份结构化产物；请勿手工维护第二棵树。

## 1. 两个命令面

| MCP | Endpoint | 执行边界 | Gateway tools | Prompts | Role / Skill / Tool |
|---|---|---|---|---|---|
| Runtime MCP | `:8932 /mcp` | `runtime` | `contexture_discover`, `contexture_inspect`, `contexture_open`, `contexture_invoke_read_only`, `contexture_invoke` | `do`, `next`, `ask`, `result`, `learn`, `adopt`, `oc`, `work`, `project`, `team`, `goto` | 82 / 63 / 365 |
| Architecture MCP | `:8933 /architecture/mcp` | `disclosure-only` | `contexture_discover`, `contexture_inspect`, `contexture_open` | `brain`, `goto` | 23 / 1 / 6 |

## 2. Runtime MCP

```text
├── `project` — Manage the Project tree, lifecycle, resources and workspace bindings; not Tasks.
│   ├── `project/types` — Resolve mandatory Project Types to Team Roles before typed work.
│   └── `project/resource` — Read and govern a Project's Resource tree and promotion queue.
├── `project-intent` — Manage a Project's normative decisions, constraints, links and review states.
├── `project-adoption` — Review and adopt local Agent evidence into a Project.
├── `work` — Manage Tasks, status, dependencies, plans and attempts; not Project direction or identity.
│   ├── `work/planning` — Inspect Team candidates, preview, and idempotently commit an allocated Task DAG.
│   ├── `work/task-execution` — Execute one ordinary Task from its managed inputs.
│   │   └── `work/task-execution/task-result` — Publish reviewable Task findings and acceptance evidence.
│   └── `work/root-task-execution` — Execute and consolidate the unique Root Task of one affair.
│       └── `work/root-task-execution/root-task-result` — Consolidate one complete affair and consider long-term Project knowledge.
│           ├── `work/root-task-execution/root-task-result/task-result` — Publish reviewable Task findings and acceptance evidence.
│           └── `work/root-task-execution/root-task-result/project-knowledge` — Contribute selected Root findings to curated Project knowledge.
├── `hands` — Control existing Hand Sessions and Task links; never offload this chat's work.
│   └── `hands/execution-control` — Handle an explicit actionable Message and remotely inspect or control existing Hand execution sites; not a general task-execution or delegation mechanism.
├── `infrastructure` — Read Machine identity, platform, trust and recovery; live Hosts are hands.
│   └── `infrastructure/machines` — Own stable Machine identity, platform, trust boundary, and recovery declarations.
├── `team` — 谁来做：业务身份、它们会什么、够得到什么。
│   ├── `team/area` — Area Project 的强制 Type Role：定义长期责任域的边界、标准、Resource 和审查方法。
│   ├── `team/ambient-officer` — 态势感知官:读创始人手写的物理世界声明文件 founder-ambient/ambient.local.md(人设/工作环境/人际/系统构建环境/投资),关联到他当下要做的事,产…
│   ├── `team/automation-operator` — 自动执行员:领取已通过 Project Policy 准入的 Task，在指定工作区内执行，需要判断或授权时通过 Omnigent 原生 HITL 交还人工。
│   ├── `team/architect` — 系统架构师：选型、接口契约、技术路线、架构评审。不写实现，不 merge。
│   ├── `team/code-reviewer` — 独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试
│   ├── `team/code-reviewer-codex` — 第二意见代码评审(Codex/GPT 系,非 Anthropic 模型交叉验证):与 code-reviewer 结对复审同一 diff,专抓单模型盲区/成见;高风险 diff…
│   ├── `team/claude-vscode-operator` — Windows 工作区 Claude 自动执行员:在日常 VS Code 工作区对应的 OC-owned Claude 运行时执行 automatic Task；与后台 Claude SDK 通道保持显式可区分。
│   ├── `team/content-writer` — 内容创作:种草/科普/文案内容草稿,品牌嗓音
│   ├── `team/copilot-operator` — Copilot 自动执行员:在 Copilot 运行时领取已通过 Project Policy 准入的 Task，在指定工作区内执行，需要判断或授权时通过 Omnigent 原生 HITL 交还人工。
│   ├── `team/copilot-vscode-operator` — Windows 工作区 Copilot 自动执行员:在日常 VS Code 工作区对应的受管运行时执行 automatic Task；与后台 Copilot 通道保持显式可区分。
│   ├── `team/cto` — 路由型总指挥：把目标拆成别人能领走的任务图，按能力派活，升级与日报。自己不执行，不合并。
│   ├── `team/data` — 数据/ML 工程:表格与数据集整理、格式转换、数据采集/清洗管线、质量评估、模型训练输入与(后续)微调流水线;【不做】普通笔记编辑
│   ├── `team/designer` — UX/UI 设计:交互、视觉、信息架构、可访问性
│   ├── `team/dev` — 后端实现:修复 bug、实现业务逻辑/算法/API/数据库,挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR
│   ├── `team/dev-codex` — targeted 实现手(Codex/GPT 系):1-3 文件的小步修复、快速原型/spike、第二模型实现对照;大规模实现/多模块改造走 dev
│   ├── `team/devops` — 运维:部署/监控/通知/回滚
│   ├── `team/finance` — 财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策)
│   ├── `team/frontend` — 前端:Web/移动端实现,交互/可视化/分享/可访问性
│   ├── `team/goal` — Goal Project 的强制 Type Role：定义有限结果的创建、修改、Resource 和审查方法。
│   ├── `team/growth` — 增长执行机制:转化漏斗、老带新裂变路径、留存、可度量增长实验;【不做】品牌/渠道/活动方向草案(marketing-lead)
│   ├── `team/HumanAgentCoIntent` — 维护人类意图、代码实际行为与 Agent 实施工作之间的可审查对齐：把代码解释为 Responsibilities 和 Workflows，维护人类拥有的目标设计，识别当前实现与目标之间的差异，并形成带版本与证据的实施上下文。不替人决定产品意图，也不直接承担代码实现。
│   ├── `team/info-interaction-officer` — Information Hermes 的固定决策 Profile：经 Information Role 处理 IM、信息流和 webhook。
│   ├── `team/marketing-lead` — 营销策略:品牌定位、拉新方向、渠道与活动 campaign 策略草稿(产方向草案,不统筹/不指挥他人)
│   ├── `team/mcp-canary` — 接线验证件（一次性，验完即删）：端到端验证一条外部 MCP 的接线是否通。不干业务活。
│   ├── `team/mongolist` — 传统蒙文(Hudum)编码/整形/转写专家:Unicode 整形 · FVS/MVS · Menksoft 互操作;编码回归 block merge(仅 monge-ai 投影)
│   ├── `team/notebook-editor` — Notebook Hermes 的交互式 Vault 管理身份；经 OC MCP 搜索、读取、创建、精确编辑、移动与软删除 Obsidian Markdown 笔记。
│   ├── `team/oc-revolution` — OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 docs/design/ · docs/adr/ · README · docs/*runboo…
│   ├── `team/office-docs-codex` — Office 文档产出(Codex 原生 $slides/$doc/$pdf/$spreadsheet system skills,零安装):把素材/大纲/数据变成排版好的 pp…
│   ├── `team/personal-assistant` — 个人助理:可显式调用的个人生产力查询角色；Resident Hermes 自身才是 Cockpit 日常问答的默认身份
│   ├── `team/pm` — 产品经理:需求澄清、优先级、写清票;不实现
│   ├── `team/project-learner` — Project 组合审查者：按树、tag 与当前 Work 事实提出继续、暂停、拆分或合并建议
│   ├── `team/qa` — 测试/质量保障:复现用户缺陷与偶发故障、回归验证,审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质量)
│   ├── `team/researcher` — 深度研究:对一个明确问题做多源检索+对抗核验+带引用综合(含市场/竞品/用户调研与分析,已并入 market-researcher),产出独立研究报告;只供证据不替人决策
│   ├── `team/ruthless-vc` — 毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病
│   ├── `team/sales` — 销售/BD:合作线索、商务方案草稿(对外承诺=人工门)
│   ├── `team/security` — 安全:PR secret/OWASP/依赖 CVE 审,Critical block merge
│   ├── `team/seo` — SEO/ASO:搜索/应用商店排名、竞品排名变化、关键词、内容结构与优化
│   ├── `team/social-media` — 社媒运营:小红书/抖音/视频号/公众号的发布、评论区互动与回复、种草与社区(中国平台);【不做】跨渠道客服分类与升级(support)
│   ├── `team/support` — 客服:意图分类、回复草稿、升级规则
│   ├── `team/team-consult` — 团队咨询顾问：读实时花名册，给一件事推荐最合适的身份与配套装备，并指出能力缺口。只读，不落卡。
│   ├── `team/team-discuss` — 议事主持：中立挑 panel，组织多个身份就一个开放问题轮流辩论，收敛成纪要。不产可执行卡。
│   ├── `team/windows-vps-operation` — 通过持久登录的远端 Windows 工作环境完成网页与原生桌面应用操作；统一组织结构化浏览器、Windows UI Automation 和视觉 Computer Use 三个执行面，选择最可靠、最可审查的路径完成操作。不负责机器生命周期、基础设施维护、代码开发或业务内容决策。
│   │   ├── `team/windows-vps-operation/browser` — 通过持久登录的远端 Windows 浏览器执行网页操作。
│   │   ├── `team/windows-vps-operation/windows-ui` — 通过 Windows UI Automation 与系统 primitive 操作原生应用。
│   │   └── `team/windows-vps-operation/computer-use` — 结构化浏览器与 UIA 无法可靠操作时的视觉 Computer Use 兜底。
│   └── `team/ops` — Internal Role for inspecting, developing, governing, and operating Team itself.
│       ├── `team/ops/inspect` — Read Team declarations and bindings.
│       ├── `team/ops/discover` — Find evidence-backed Team gaps and external capabilities.
│       ├── `team/ops/develop` — Build and evaluate Team candidates without applying them.
│       ├── `team/ops/govern` — Promote, review, and decide Team changes.
│       └── `team/ops/operate` — Operate providers, runs, and background routines.
├── `information` — Ingest, enrich, triage and deliver connector events; not document storage.
├── `message` — Read and disposition this principal's durable Inbox.
├── `notebook` — Manage Obsidian Vault notes independently from Project Resources.
├── `account` — Manage accounts, admission, permissions and session revocation.
├── `resident` — Manage unattended work and external service connections supplied by persistent Agent providers; not Code Agent Sessions, Machines, or Team tools.
│   ├── `resident/providers` — Inspect persistent Agent provider bindings, capability offers, and observed readiness.
│   ├── `resident/automations` — Manage unattended work definitions and inspect their provider executions.
│   │   ├── `resident/automations/definitions` — Read and change unattended work intent, triggers, context, and output policy.
│   │   └── `resident/automations/runs` — Start and diagnose concrete executions of Resident Automation Definitions.
│   └── `resident/connections` — Inspect external channels, data sources, and applications reachable through Resident providers.
├── `schedule` — Manage scheduled work and provider jobs.
├── `audit` — Maintain metadata-only change receipts.
└── `oc` — OC 的命令入口：新建/绑定项目、规划任务、接入本机等完整流程。
```

| Role ref | 功能 | 子 Role | Skills | Tools |
|---|---|---:|---:|---:|
| `project` | Manage the Project tree, lifecycle, resources and workspace bindings; not Tasks. | 2 | 0 | 11 |
| `project/types` | Resolve mandatory Project Types to Team Roles before typed work. | 0 | 0 | 1 |
| `project/resource` | Read and govern a Project's Resource tree and promotion queue. | 0 | 0 | 13 |
| `project-intent` | Manage a Project's normative decisions, constraints, links and review states. | 0 | 0 | 13 |
| `project-adoption` | Review and adopt local Agent evidence into a Project. | 0 | 0 | 6 |
| `work` | Manage Tasks, status, dependencies, plans and attempts; not Project direction or identity. | 3 | 0 | 13 |
| `work/planning` | Inspect Team candidates, preview, and idempotently commit an allocated Task DAG. | 0 | 5 | 5 |
| `work/task-execution` | Execute one ordinary Task from its managed inputs. | 1 | 0 | 3 |
| `work/task-execution/task-result` | Publish reviewable Task findings and acceptance evidence. | 0 | 0 | 3 |
| `work/root-task-execution` | Execute and consolidate the unique Root Task of one affair. | 1 | 0 | 3 |
| `work/root-task-execution/root-task-result` | Consolidate one complete affair and consider long-term Project knowledge. | 2 | 0 | 0 |
| `work/root-task-execution/root-task-result/task-result` | Publish reviewable Task findings and acceptance evidence. | 0 | 0 | 3 |
| `work/root-task-execution/root-task-result/project-knowledge` | Contribute selected Root findings to curated Project knowledge. | 0 | 0 | 6 |
| `hands` | Control existing Hand Sessions and Task links; never offload this chat's work. | 1 | 0 | 20 |
| `hands/execution-control` | Handle an explicit actionable Message and remotely inspect or control existing Hand execution sites; not a general task-execution or delegation mechanism. | 0 | 0 | 14 |
| `infrastructure` | Read Machine identity, platform, trust and recovery; live Hosts are hands. | 1 | 0 | 0 |
| `infrastructure/machines` | Own stable Machine identity, platform, trust boundary, and recovery declarations. | 0 | 0 | 3 |
| `team` | 谁来做：业务身份、它们会什么、够得到什么。 | 43 | 0 | 0 |
| `team/area` | Area Project 的强制 Type Role：定义长期责任域的边界、标准、Resource 和审查方法。 | 0 | 1 | 0 |
| `team/ambient-officer` | 态势感知官:读创始人手写的物理世界声明文件 founder-ambient/ambient.local.md(人设/工作环境/人际/系统构建环境/投资),关联到他当下要做的事,产… | 0 | 1 | 0 |
| `team/automation-operator` | 自动执行员:领取已通过 Project Policy 准入的 Task，在指定工作区内执行，需要判断或授权时通过 Omnigent 原生 HITL 交还人工。 | 0 | 0 | 0 |
| `team/architect` | 系统架构师：选型、接口契约、技术路线、架构评审。不写实现，不 merge。 | 0 | 5 | 2 |
| `team/code-reviewer` | 独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试 | 0 | 1 | 10 |
| `team/code-reviewer-codex` | 第二意见代码评审(Codex/GPT 系,非 Anthropic 模型交叉验证):与 code-reviewer 结对复审同一 diff,专抓单模型盲区/成见;高风险 diff… | 0 | 1 | 2 |
| `team/claude-vscode-operator` | Windows 工作区 Claude 自动执行员:在日常 VS Code 工作区对应的 OC-owned Claude 运行时执行 automatic Task；与后台 Claude SDK 通道保持显式可区分。 | 0 | 0 | 0 |
| `team/content-writer` | 内容创作:种草/科普/文案内容草稿,品牌嗓音 | 0 | 1 | 0 |
| `team/copilot-operator` | Copilot 自动执行员:在 Copilot 运行时领取已通过 Project Policy 准入的 Task，在指定工作区内执行，需要判断或授权时通过 Omnigent 原生 HITL 交还人工。 | 0 | 0 | 0 |
| `team/copilot-vscode-operator` | Windows 工作区 Copilot 自动执行员:在日常 VS Code 工作区对应的受管运行时执行 automatic Task；与后台 Copilot 通道保持显式可区分。 | 0 | 0 | 0 |
| `team/cto` | 路由型总指挥：把目标拆成别人能领走的任务图，按能力派活，升级与日报。自己不执行，不合并。 | 0 | 1 | 0 |
| `team/data` | 数据/ML 工程:表格与数据集整理、格式转换、数据采集/清洗管线、质量评估、模型训练输入与(后续)微调流水线;【不做】普通笔记编辑 | 0 | 0 | 0 |
| `team/designer` | UX/UI 设计:交互、视觉、信息架构、可访问性 | 0 | 2 | 0 |
| `team/dev` | 后端实现:修复 bug、实现业务逻辑/算法/API/数据库,挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR | 0 | 1 | 10 |
| `team/dev-codex` | targeted 实现手(Codex/GPT 系):1-3 文件的小步修复、快速原型/spike、第二模型实现对照;大规模实现/多模块改造走 dev | 0 | 1 | 2 |
| `team/devops` | 运维:部署/监控/通知/回滚 | 0 | 0 | 9 |
| `team/finance` | 财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策) | 0 | 2 | 0 |
| `team/frontend` | 前端:Web/移动端实现,交互/可视化/分享/可访问性 | 0 | 1 | 14 |
| `team/goal` | Goal Project 的强制 Type Role：定义有限结果的创建、修改、Resource 和审查方法。 | 0 | 1 | 0 |
| `team/growth` | 增长执行机制:转化漏斗、老带新裂变路径、留存、可度量增长实验;【不做】品牌/渠道/活动方向草案(marketing-lead) | 0 | 2 | 0 |
| `team/HumanAgentCoIntent` | 维护人类意图、代码实际行为与 Agent 实施工作之间的可审查对齐：把代码解释为 Responsibilities 和 Workflows，维护人类拥有的目标设计，识别当前实现与目标之间的差异，并形成带版本与证据的实施上下文。不替人决定产品意图，也不直接承担代码实现。 | 0 | 0 | 4 |
| `team/info-interaction-officer` | Information Hermes 的固定决策 Profile：经 Information Role 处理 IM、信息流和 webhook。 | 0 | 0 | 24 |
| `team/marketing-lead` | 营销策略:品牌定位、拉新方向、渠道与活动 campaign 策略草稿(产方向草案,不统筹/不指挥他人) | 0 | 2 | 0 |
| `team/mcp-canary` | 接线验证件（一次性，验完即删）：端到端验证一条外部 MCP 的接线是否通。不干业务活。 | 0 | 0 | 0 |
| `team/mongolist` | 传统蒙文(Hudum)编码/整形/转写专家:Unicode 整形 · FVS/MVS · Menksoft 互操作;编码回归 block merge(仅 monge-ai 投影) | 0 | 0 | 0 |
| `team/notebook-editor` | Notebook Hermes 的交互式 Vault 管理身份；经 OC MCP 搜索、读取、创建、精确编辑、移动与软删除 Obsidian Markdown 笔记。 | 0 | 0 | 0 |
| `team/oc-revolution` | OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 docs/design/ · docs/adr/ · README · docs/*runboo… | 0 | 2 | 0 |
| `team/office-docs-codex` | Office 文档产出(Codex 原生 $slides/$doc/$pdf/$spreadsheet system skills,零安装):把素材/大纲/数据变成排版好的 pp… | 0 | 0 | 0 |
| `team/personal-assistant` | 个人助理:可显式调用的个人生产力查询角色；Resident Hermes 自身才是 Cockpit 日常问答的默认身份 | 0 | 0 | 0 |
| `team/pm` | 产品经理:需求澄清、优先级、写清票;不实现 | 0 | 3 | 7 |
| `team/project-learner` | Project 组合审查者：按树、tag 与当前 Work 事实提出继续、暂停、拆分或合并建议 | 0 | 0 | 0 |
| `team/qa` | 测试/质量保障:复现用户缺陷与偶发故障、回归验证,审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质量) | 0 | 1 | 14 |
| `team/researcher` | 深度研究:对一个明确问题做多源检索+对抗核验+带引用综合(含市场/竞品/用户调研与分析,已并入 market-researcher),产出独立研究报告;只供证据不替人决策 | 0 | 1 | 0 |
| `team/ruthless-vc` | 毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病 | 0 | 0 | 0 |
| `team/sales` | 销售/BD:合作线索、商务方案草稿(对外承诺=人工门) | 0 | 2 | 0 |
| `team/security` | 安全:PR secret/OWASP/依赖 CVE 审,Critical block merge | 0 | 3 | 2 |
| `team/seo` | SEO/ASO:搜索/应用商店排名、竞品排名变化、关键词、内容结构与优化 | 0 | 2 | 0 |
| `team/social-media` | 社媒运营:小红书/抖音/视频号/公众号的发布、评论区互动与回复、种草与社区(中国平台);【不做】跨渠道客服分类与升级(support) | 0 | 0 | 0 |
| `team/support` | 客服:意图分类、回复草稿、升级规则 | 0 | 1 | 0 |
| `team/team-consult` | 团队咨询顾问：读实时花名册，给一件事推荐最合适的身份与配套装备，并指出能力缺口。只读，不落卡。 | 0 | 0 | 0 |
| `team/team-discuss` | 议事主持：中立挑 panel，组织多个身份就一个开放问题轮流辩论，收敛成纪要。不产可执行卡。 | 0 | 0 | 0 |
| `team/windows-vps-operation` | 通过持久登录的远端 Windows 工作环境完成网页与原生桌面应用操作；统一组织结构化浏览器、Windows UI Automation 和视觉 Computer Use 三个执行面，选择最可靠、最可审查的路径完成操作。不负责机器生命周期、基础设施维护、代码开发或业务内容决策。 | 3 | 0 | 0 |
| `team/windows-vps-operation/browser` | 通过持久登录的远端 Windows 浏览器执行网页操作。 | 0 | 0 | 12 |
| `team/windows-vps-operation/windows-ui` | 通过 Windows UI Automation 与系统 primitive 操作原生应用。 | 0 | 0 | 19 |
| `team/windows-vps-operation/computer-use` | 结构化浏览器与 UIA 无法可靠操作时的视觉 Computer Use 兜底。 | 0 | 0 | 9 |
| `team/ops` | Internal Role for inspecting, developing, governing, and operating Team itself. | 5 | 0 | 0 |
| `team/ops/inspect` | Read Team declarations and bindings. | 0 | 1 | 5 |
| `team/ops/discover` | Find evidence-backed Team gaps and external capabilities. | 0 | 1 | 9 |
| `team/ops/develop` | Build and evaluate Team candidates without applying them. | 0 | 1 | 9 |
| `team/ops/govern` | Promote, review, and decide Team changes. | 0 | 1 | 9 |
| `team/ops/operate` | Operate providers, runs, and background routines. | 0 | 1 | 14 |
| `information` | Ingest, enrich, triage and deliver connector events; not document storage. | 0 | 0 | 6 |
| `message` | Read and disposition this principal's durable Inbox. | 0 | 0 | 5 |
| `notebook` | Manage Obsidian Vault notes independently from Project Resources. | 0 | 0 | 8 |
| `account` | Manage accounts, admission, permissions and session revocation. | 0 | 0 | 10 |
| `resident` | Manage unattended work and external service connections supplied by persistent Agent providers; not Code Agent Sessions, Machines, or Team tools. | 3 | 0 | 1 |
| `resident/providers` | Inspect persistent Agent provider bindings, capability offers, and observed readiness. | 0 | 1 | 3 |
| `resident/automations` | Manage unattended work definitions and inspect their provider executions. | 2 | 0 | 0 |
| `resident/automations/definitions` | Read and change unattended work intent, triggers, context, and output policy. | 0 | 2 | 9 |
| `resident/automations/runs` | Start and diagnose concrete executions of Resident Automation Definitions. | 0 | 1 | 5 |
| `resident/connections` | Inspect external channels, data sources, and applications reachable through Resident providers. | 0 | 1 | 3 |
| `schedule` | Manage scheduled work and provider jobs. | 0 | 0 | 11 |
| `audit` | Maintain metadata-only change receipts. | 0 | 0 | 1 |
| `oc` | OC 的命令入口：新建/绑定项目、规划任务、接入本机等完整流程。 | 0 | 10 | 0 |

## 3. Architecture MCP

```text
├── `one-creator-system` — Read One Creator by stable product responsibilities and authority seams.
│   ├── `one-creator-system/product-direction` — Own why work exists, where it belongs, and how acceptance is judged.
│   ├── `one-creator-system/hand-management` — Expose the Hand abstraction while separating identity, reference joins, and live execution custody.
│   │   └── `one-creator-system/hand-management/hands-control` — Own the execution-resource facade and Task-to-Session reference seam.
│   ├── `one-creator-system/work-lifecycle` — Separate business Task/DAG authority from one-turn automation custody.
│   │   ├── `one-creator-system/work-lifecycle/task-authority` — Own Project Task lifecycle and dependency semantics without a shadow business graph.
│   │   └── `one-creator-system/work-lifecycle/task-automation` — Own one automatic Task turn without creating a second business lifecycle.
│   ├── `one-creator-system/resident-capabilities` — Describe the provider-neutral boundary for persistent Agent capabilities.
│   ├── `one-creator-system/knowledge-context` — Own durable Project Resources while preserving Notebook authority.
│   └── `one-creator-system/deployment-boundaries` — Explain declared deployed units without turning them into product owners.
└── `one-creator-business` — Read OC App through its real business-domain ownership boundaries.
    ├── `one-creator-business/project` — Own the nested Project tree, inert Tags, lifecycle, access, and Project Resources.
    ├── `one-creator-business/project-intent` — Own the typed normative intent graph inside a Project.
    ├── `one-creator-business/project-adoption` — Reconcile historical local Agent evidence into a reviewable OC adoption plan.
    ├── `one-creator-business/work` — Own Project Tasks, their lifecycle, and the single business dependency DAG.
    ├── `one-creator-business/automation` — Own scheduling, retry, concurrency, and durable pause for one automatic Task turn.
    ├── `one-creator-business/hands` — Own the OC-facing facade for Omnigent Agent, Host, Harness, and Session lifecycle.
    ├── `one-creator-business/infrastructure` — Own machine identity and assurance exposed to OC business policy.
    ├── `one-creator-business/team` — Own Profiles, Hands, Skills, roster composition, and declaration decisions.
    ├── `one-creator-business/notebook` — Own the OC-facing contract for external Markdown and Git knowledge.
    ├── `one-creator-business/account` — Own platform accounts, session epoch, and admission credentials.
    ├── `one-creator-business/schedule` — Own scheduled-work semantics, authorization, and provider-job ownership.
    └── `one-creator-business/audit` — Own metadata-only, owner-scoped change receipts.
```

| Role ref | 功能 | 子 Role | Skills | Tools |
|---|---|---:|---:|---:|
| `one-creator-system` | Read One Creator by stable product responsibilities and authority seams. | 6 | 1 | 0 |
| `one-creator-system/product-direction` | Own why work exists, where it belongs, and how acceptance is judged. | 0 | 0 | 0 |
| `one-creator-system/hand-management` | Expose the Hand abstraction while separating identity, reference joins, and live execution custody. | 1 | 0 | 0 |
| `one-creator-system/hand-management/hands-control` | Own the execution-resource facade and Task-to-Session reference seam. | 0 | 0 | 1 |
| `one-creator-system/work-lifecycle` | Separate business Task/DAG authority from one-turn automation custody. | 2 | 0 | 0 |
| `one-creator-system/work-lifecycle/task-authority` | Own Project Task lifecycle and dependency semantics without a shadow business graph. | 0 | 0 | 1 |
| `one-creator-system/work-lifecycle/task-automation` | Own one automatic Task turn without creating a second business lifecycle. | 0 | 0 | 1 |
| `one-creator-system/resident-capabilities` | Describe the provider-neutral boundary for persistent Agent capabilities. | 0 | 0 | 2 |
| `one-creator-system/knowledge-context` | Own durable Project Resources while preserving Notebook authority. | 0 | 0 | 1 |
| `one-creator-system/deployment-boundaries` | Explain declared deployed units without turning them into product owners. | 0 | 0 | 0 |
| `one-creator-business` | Read OC App through its real business-domain ownership boundaries. | 12 | 0 | 0 |
| `one-creator-business/project` | Own the nested Project tree, inert Tags, lifecycle, access, and Project Resources. | 0 | 0 | 0 |
| `one-creator-business/project-intent` | Own the typed normative intent graph inside a Project. | 0 | 0 | 0 |
| `one-creator-business/project-adoption` | Reconcile historical local Agent evidence into a reviewable OC adoption plan. | 0 | 0 | 0 |
| `one-creator-business/work` | Own Project Tasks, their lifecycle, and the single business dependency DAG. | 0 | 0 | 0 |
| `one-creator-business/automation` | Own scheduling, retry, concurrency, and durable pause for one automatic Task turn. | 0 | 0 | 0 |
| `one-creator-business/hands` | Own the OC-facing facade for Omnigent Agent, Host, Harness, and Session lifecycle. | 0 | 0 | 0 |
| `one-creator-business/infrastructure` | Own machine identity and assurance exposed to OC business policy. | 0 | 0 | 0 |
| `one-creator-business/team` | Own Profiles, Hands, Skills, roster composition, and declaration decisions. | 0 | 0 | 0 |
| `one-creator-business/notebook` | Own the OC-facing contract for external Markdown and Git knowledge. | 0 | 0 | 0 |
| `one-creator-business/account` | Own platform accounts, session epoch, and admission credentials. | 0 | 0 | 0 |
| `one-creator-business/schedule` | Own scheduled-work semantics, authorization, and provider-job ownership. | 0 | 0 | 0 |
| `one-creator-business/audit` | Own metadata-only, owner-scoped change receipts. | 0 | 0 | 0 |

## 使用方式

文档保留完整静态基线；Cockpit 使用可搜索、可展开的树和节点详情面板。Architecture 中出现的
Runtime ref 只证明业务域投影仍与发布面相交，不赋予 Architecture MCP 调用能力。
Role、Skill 与 Tool 的标准字段来自 `contexture.node-catalog/v1`；外层 `oc.mcp-role-map/2` 只聚合两个 Application 的 endpoint、Host 命令面与 OC source extension。
框架的 loopback Debug inspector 是开发工具，不是 Architecture MCP，也不会增加 Agent 可见内容。

代码锚点：`oc_app/bootstrap/application.py:1`、`oc_app/architecture/application.py:1`、
`tools/architecture/generate_mcp_role_map.py:1`、`cockpit/panel/src/role-map.ts:1`。
