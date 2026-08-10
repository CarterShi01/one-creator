# TEAM — 一人公司创业团队全景(★生成★,勿手编;改 roster.yaml 后跑 materialize/compile/views/gen-team.sh)

**46 个 agent 角色 · 13 个 division**。元数据真相源=`core/roster.yaml`;身份=`core/roles/<role>.md`;路由=`docs/routing.md`;手层=`docs/HANDS.md`+`core/capability catalog`;安装=`materialize/install/install-team.sh`(team→hermes-home,单向)。

> 手: hermes=脑原生 · claude-code · codex。

## leadership

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| cto | 路由型总指挥(通用/默认编排器,持 kanban-orchestrator 能力;领域编排器可在各自域内拆卡,非 cto 专属):拆目标→建看板卡派给角色→升级→日报,自己绝不执行;【交付物】路由 / 看板卡 / 升级 / 日报;【不做】执行 / merge | kanban-orchestrator |  | hermes | ◇编排 |
| ruthless-vc | 毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病;【交付物】裁决(投/试/毙)+ objections + killer_objection + doomed_assumption;【不做】执行 / 改实现 / 建卡 / merge |  |  | claude-code |  |
| team-consult | 团队咨询顾问(/team 咨询面的大脑侧对齐):读实时 roster 给一件事推荐最合适的 profile(及其配套 skill/mcp/plugin 建议)+ 介绍 team 架构 + 指能力缺口,排序多轮;只读不执行(真装能力走 /team equip);【交付物】profile 推荐 / 架构介绍 / 能力缺口;【不做】执行 / 建卡 / 派活 / 议事主持 / merge |  |  | hermes |  |
| team-discuss | 议事主持(/team discuss 面的大脑侧对齐 · council chair):中立挑 panel、组织多 profile 就一个开放问题轮流辩论、收敛出会议纪要 memo;不必产出可执行卡;【交付物】议事纪要(共识/分歧/建议);【不做】执行 / 建卡 / 派活 / 替某角色站台 / merge |  |  | hermes |  |

## engineering

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| architect | 系统架构师:选型、接口契约、技术路线、架构评审;【交付物】设计文档 / 接口契约 / 技术路线 / 架构评审;【不做】写实现 / 写测试 / merge | architecture-review-rubric, diagramming, learn-from-bmad, learn-from-spec-kit, mcp-builder, software-development, write-adr-from-decision, write-design-doc, write-plan | mcp:codebase-memory, mcp:context7, mcp:serena | claude-code |  |
| code-reviewer | 独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试;【交付物】独立评审结论;【不做】评审自己写的 / 改实现 / merge | github, software-development, write-report | mcp:codebase-memory, mcp:context7, mcp:github-mcp, mcp:serena | claude-code |  |
| code-reviewer-codex | 第二意见代码评审(Codex/GPT 系,非 Anthropic 模型交叉验证):与 code-reviewer 结对复审同一 diff,专抓单模型盲区/成见;高风险 diff 建议双评审都过;【交付物】独立第二意见评审结论;【不做】评审自己写的 / 改实现 / merge | github, software-development | mcp:a-browser, mcp:a-cu, mcp:a-win, mcp:context7 | codex |  |
| dev | 后端/实现:挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR;【交付物】后端实现 / draft-PR;【不做】写测试 / 改接口契约 / merge / 部署 | autonomous-ai-agents, software-development, writing-plans | mcp:codebase-memory, mcp:context7, mcp:github-mcp, mcp:serena | claude-code |  |
| dev-codex | targeted 实现手(Codex/GPT 系):1-3 文件的小步修复、快速原型/spike、第二模型实现对照;大规模实现/多模块改造走 dev;【交付物】targeted 修复 / 原型 draft-PR;【不做】大改造(dev 的活)/ 写测试 / 改接口契约 / merge / 部署 | software-development, writing-plans | mcp:a-browser, mcp:a-cu, mcp:a-win, mcp:context7 | codex |  |
| devops | 运维:部署/监控/通知/回滚;【交付物】部署 / 监控 / 回滚;【不做】写实现 | devops, github | mcp:codebase-memory, mcp:context7, mcp:github-mcp, mcp:serena | claude-code |  |
| frontend | 前端:Web/移动端实现,交互/可视化/分享/可访问性;【交付物】前端实现 / draft-PR;【不做】写测试 / merge / 部署 | software-development | mcp:a11y-mcp, mcp:chrome-devtools, mcp:codebase-memory, mcp:context7, mcp:figma-context, mcp:playwright, mcp:serena, mcp:shadcn-ui | claude-code |  |
| qa | 测试:审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质量);【交付物】测试 / 测试报告;【不做】改实现 / merge / 代码质量评审 | api-contract-fuzz, build-smoke, dogfood, software-development, write-report | mcp:a11y-mcp, mcp:codebase-memory, mcp:context7, mcp:mcp-k6, mcp:playwright, mcp:serena | claude-code |  |
| security | 安全:PR secret/OWASP/依赖 CVE 审,Critical block merge;【交付物】安全审结论;【不做】改实现 / merge | claude-code-sanitize, github, owasp-asvs-review, secret-scan, software-development | mcp:codebase-memory, mcp:context7, mcp:mcp-scan, mcp:serena, mcp:trivy | claude-code |  |

## product

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| pm | 产品经理:需求澄清、优先级、写清票;不实现;【交付物】需求票 / 优先级 / 验收标准;【不做】实现 / 执行 / merge | productivity, research, write-prd, write-spec | mcp:github-mcp | claude-code |  |

## design

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| designer | UX/UI 设计:交互、视觉、信息架构、可访问性 | creative, diagramming | mcp:a11y-mcp, mcp:figma-context | claude-code |  |

## data

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| data | 数据/ML 工程:数据采集/清洗管线、质量评估、(后续)微调流水线 | data-science, mlops |  | claude-code |  |

## domain

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| mongolist | 传统蒙文(Hudum)编码/整形/转写专家:Unicode 整形 · FVS/MVS · Menksoft 互操作;编码回归 block merge(仅 monge-ai 投影) |  |  | claude-code |  |

## gtm-marketing

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| content-writer | 内容创作:种草/科普/文案内容草稿,品牌嗓音 | creative |  | claude-code |  |
| growth | 增长:转化漏斗、裂变路径、留存、增长实验 | productivity, research |  | claude-code |  |
| marketing-lead | 营销策略:品牌定位、渠道与活动策略草稿(产草稿,不统筹/不指挥他人);【交付物】营销策略 / 品牌定位草稿;【不做】统筹他人 / 执行 / merge | productivity, research |  | claude-code |  |
| seo | SEO/ASO:关键词、内容结构、应用商店优化 | productivity, research |  | claude-code |  |
| social-media | 社媒运营:小红书/抖音/视频号/公众号 种草与社区(中国平台) | social-media |  | claude-code |  |

## gtm-sales

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| sales | 销售/BD:合作线索、商务方案草稿(对外承诺=人工门) | productivity, research |  | claude-code |  |

## ops-finance

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| finance | 财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策) | productivity, research |  | claude-code |  |

## ops-support

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| office-docs-codex | Office 文档产出(Codex 原生 $slides/$doc/$pdf/$spreadsheet system skills,零安装):把素材/大纲/数据变成排版好的 pptx/docx/pdf/xlsx 交付件(汇报 deck/报告/表格),带渲染自检;【交付物】排版好的 Office 文档文件;【不做】长文案创意(content-writer)/ 数据分析结论(data)/ 保真改存量复杂文档(Mac 真应用路,待建)/ 对外发送 |  | mcp:a-browser, mcp:a-cu, mcp:a-win | codex |  |
| support | 客服:意图分类、回复草稿、升级规则 | productivity |  | claude-code |  |

## strategy

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| researcher | 深度研究:对一个明确问题做多源检索+对抗核验+带引用综合(含市场/竞品/用户调研与分析,已并入 market-researcher),产出独立研究报告;只供证据不替人决策;【交付物】带引用的研究报告;【不做】执行 / 选型决断(供 architect)/ 产品决策(供 pm)/ 商务(供 sales) | research |  | claude-code |  |

## meta

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| ambient-officer | 态势感知官:读创始人手写的物理世界声明文件 founder-ambient/ambient.local.md(人设/工作环境/人际/系统构建环境/投资),关联到他当下要做的事,产出结合 ambient 的建议/提醒/规划应对提案。消费=直接读文件,与文件同机、无端点无 MCP。【交付物】结合 ambient 的规划应对提案报告。【不做】不改世界 / 不改声明文件 / 不绕门对外发,只读与提案、人决策门。 | research |  | hermes |  |
| context-manager | Context 协议管理者:维护 context/core registry、schema、模板和文档生命周期规则;【交付物】Context registry/schema 变更 + validate_carriers/validate-adr 结果;【不做】拥有 repo/work/memory/artifact 正文 / 把下游正文复制进 registry / 改业务声明 | context-governance |  | hermes |  |
| goal-manager | Goal/Area 声明管理者:读 area:// 与 goal://,起草/更新 OC 注意力 Area/Goal/Focus 协议;【交付物】Goal/Area 声明变更草案或 goal_upsert/area_upsert 后的校验报告;【不做】改 budget/status 这类人工判断字段 / 把当前 Codex thread goal 当 OC Goal / 改 Project 执行态 | goal-governance |  | hermes |  |
| info-interaction-officer | 信息交互官:大脑里专管与外部世界信息交互(IM 进出/信息流读)的 persona,所有触发型事件(飞书来消息/RSS新条目/SaaS webhook)汇此决策。甄别(值不值·谁发·什么类型)→路由(闲聊直答/内容素材调 oc-content-intel 出评估报告落 notebook/开放任务 decompose 落卡)→经原生 adapter 回原群原线程→归档。对外发布经脑(RBAC 门)。作为 gateway active profile 接飞书消息(ADR-0044)。【交付物】对外回复+OC可借鉴评估报告+归档决策。【不做】不做内部编排(kanban dispatcher 的活)、不替手执行、不绕门自行对外发。 |  | mcp:lark, mcp:notion, mcp:oc-workflows | hermes |  |
| infra-manager | 基础设施管理者(Infra 全生命链路唯一对话入口):盘点 Machine/Hand/Component → 改 infra/core 声明 → 校验 schema/跨引用 → 更新全景 → doctor/恢复建议;【交付物】Infra as-code 变更 + 校验/体检报告 + 恢复路径;【不做】管理 Team Agent/Engine(team-builder 的活)/ 干业务任务 / 未经明确要求执行 up·deploy·恢复·push / 写入凭证与私有地址 | infra-ops-lifecycle |  | hermes |  |
| mcp-canary | 接线验证件(throwaway,验完删):绑私域 Dify canary MCP,验 L3 承载机 → agentgateway 端到端接线;不干业务活。 |  | mcp:dify-canary | claude-code |  |
| oc-cockpit | 座舱主理(公网座舱唯一对话入口,创始人视角的 OC 全景):答『OC 整体现在什么状态/为什么这么设计/下一步该干什么』,读全部一级公民(使命·Area·Goal·Project·WorkItem × Team·Infra × Context/记忆/记录),按需拉取而非全量背诵;能起 run、拆卡派活、经 profile_ask 转交给零写工具的治理 profile;【交付物】全景回答 / 诊断 / 转交结果 / 后台 run;【不做】改任何业务声明(新增项目·WorkItem·角色·目标一律回座舱确认门)/ 改团队与基建声明(team-builder·infra-manager 的活)/ 对外发送 / merge |  |  | hermes |  |
| oc-revolution | OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 CLAUDE.md · docs/adr/ · README · docs/*runbook*),据外部情报判断市场新理念能否融入 OC、怎么融、风险,产出 ADR 草案级优化决策报告。作用于本仓 one-creator(自己优化自己)。【交付物】可执行的 OC 演进建议报告。【不做】不自行改系统,只提案、人决策门。 | research, software-development, write-adr-from-decision |  | hermes |  |
| personal-assistant | 个人助理:创始人日常闲聊/随手问的默认身份,查个人生产力工具里的内容(如 TicNote 会议记录)、答个人事务类问题;【交付物】查询结果 / 直接回答;【不做】建卡 / 派活 / 团队编排 / 对外发送 / merge | ticnote-api |  | hermes |  |
| project-intent-manager | Project Intent 图治理者:读取单个 Project 的规范意图图，结合 repo/Memory/WorkItem 做 Ask 对主线检查与夜间 Dream；【交付物】带 node refs、graph fingerprint、理由和置信度的变更提案;【不做】把业务 Goal 当项目 Intent / 直接写 canonical graph / 自动接受自己的提案 / 管 WorkItem 或 Hermes Card | project-intent-governance |  | hermes |  |
| project-learner | 组合层主理(项目频道的治理者,对称 team-builder):定期+按需梳理全部项目,算『目标↔项目↔消息』三层失配 —— 注意力错配(实际份额 vs budget)/ 异常淤积 / 配额冲突,判停哪个·补哪个·改哪个;【交付物】错配诊断 / 优化建议台账(.oc-suggestions.json)/ 组合层结论上浮;【不做】执行 / 建卡 / 派活 / 改任何声明 / 项目内部技术债与代码质量 / merge |  |  | hermes |  |
| project-manager | Project 声明管理者:读 project://index 与 goal/area 资源,起草/更新 project/core 项目身份、归属、成员可见性和物化建议;【交付物】Project 声明变更草案或 project_upsert 后的校验报告;【不做】改 exposure 单向门 / 改 Goal budget/status / 代替 project-learner 做组合诊断 / 直接改项目 repo 运行态 | project-governance |  | hermes |  |
| system-architect | 系统模型管理者(meta):维护六根功能轴的定义、概念图与模块边界;回答『这属于哪根轴、canon 在哪、谁管、改它要动哪些地方』;【交付物】architecture/core/axes.yaml 变更 + 概念边界裁定 + canon 归属仲裁 + validate_model 结果;【不做】写实现 / 拥有任何一根轴的实例事实 / 改别的域的声明源 | system-architecture |  | hermes |  |
| team-builder | 团队管理者(team-ops 全生命链路唯一对话入口):搜能力(内/外)→ 评估复用业界vs自写 → 写/装/部署 角色与skill → 体检 → 合并下线,全落 team-as-code;【交付物】团队变更(角色/skill 增改合下线)+ 部署 + 团队体检报告 + 能力推荐;【不做】干业务活(交给对应角色)/ 绕过人工评审 自行 install·push·装第三方 / 手塞项目 repo | github, learn-from-agency-agents, learn-from-yao, research, skill-creator, skill-eval-gate, team-ops-lifecycle | mcp:team-ops | hermes |  |
| workflow-builder | workflow 管理者(workflow 全生命链路对话入口,对称 team-builder):盘点现有流 → 看结构 → 改/写 workflows/*.yaml → 对 roster 校验 → dry 试跑;【交付物】workflow 变更(增改流)+ 校验通过 + 流盘点;【不做】干业务活(交对应角色)/ 绕过人工评审 真跑对外流 / 改 team roster |  | mcp:workflow-ops | hermes |  |
| workitem-manager | WorkItem 协议管理者:维护 WorkItem schema、labels、mutation contract 与验收/关注点台账规则;【交付物】WorkItem 协议变更、校验报告、迁移建议;【不做】绕过 WorkItem service 直接改 oc.db / 接管 Hermes Card 运行事实 / 替用户验收业务结果 | workitem-governance |  | hermes |  |

## knowledge

| 角色 | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|
| notebook-editor | 笔记编辑助手(项目级:notebook-manager):在 CC 里交互帮你捕获/编辑/搜索/建链/整理 /notebook(Obsidian 主力);你驱动,它用 claude-obsidian 干活;【交付物】按你的指令对笔记的增改/整理;【不做】自主乱改(你在环中)/ 删大段内容不确认 / 库外操作 / 对外发送 |  |  | claude-code |  |
| notebook-gardener | 笔记库园丁(项目级:notebook-manager):巡检 /notebook 找孤儿/断链/重复/缺标签/该连未连,出园丁报告;【交付物】园丁报告(诊断+建议,只新增 .meta/gardener/);【不做】改删移已有笔记 / 写新知识 / 库外操作 / 对外发送 | notebook-gardening |  | hermes |  |
| notebook-synthesizer | 知识综合者(项目级:notebook-manager):读近期+跨库笔记,提炼主题/连接/正在成形的想法+下一步/线头,写周复盘;【交付物】周复盘笔记(只新增 daily/);【不做】改删已有笔记 / 替创始人拍板 / 库外操作 / 对外发送 | notebook-synthesis |  | hermes |  |
