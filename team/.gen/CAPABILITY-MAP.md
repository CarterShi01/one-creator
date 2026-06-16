# 团队能力图谱(CAPABILITY-MAP) — advisor.py build 生成,勿手改

> 编号稳定:R=角色 S=skill M=MCP P=plugin。命令行 `advisor.py show <ID>` 查详情、`advisor.py advise "<任务>"` 要推荐。


## 角色 (profile)

### [R25] chief-consultant  ·  leadership · hand=none · hitl-assistant
- 职责与边界:首席咨询顾问:给一件事推荐最合适的【角色+skill/mcp/plugin】并排序,多轮讨论;只推荐不执行;【交付物】能力推荐;【不做】执行 / 建卡 / 派活 / merge
- skills:—
- mcp:—
- plugins:anthropics-skills/document-skills

### [R26] cto  ·  leadership · hand=none · autonomous
- 职责与边界:路由型总指挥:拆目标→建看板卡派给角色→升级→日报,自己绝不执行;【交付物】路由 / 看板卡 / 升级 / 日报;【不做】执行 / merge
- skills:kanban-orchestrator
- mcp:—
- plugins:anthropics-skills/document-skills

### [R27] chief-of-staff  ·  leadership · hand=none · hitl-assistant
- 职责与边界:幕僚长:汇总各角色状态、追踪所有权/容量/阻塞、给创始人简报
- skills:productivity
- mcp:—
- plugins:anthropics-skills/document-skills

### [R28] architect  ·  engineering · hand=claude-code · autonomous
- 职责与边界:系统架构师:选型、接口契约、技术路线、架构评审;【交付物】设计文档 / 接口契约 / 技术路线 / 架构评审;【不做】写实现 / 写测试 / merge
- skills:software-development, diagramming, write-adr-from-decision
- mcp:—
- plugins:anthropics-skills/document-skills, superpowers/superpowers, wshobson/api-scaffolding, wshobson/backend-development

### [R29] dev  ·  engineering · hand=claude-code · autonomous
- 职责与边界:后端/实现:挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR;【交付物】后端实现 / draft-PR;【不做】写测试 / 改接口契约 / merge / 部署
- skills:software-development, autonomous-ai-agents, writing-plans
- mcp:—
- plugins:anthropics-skills/document-skills, official/commit-commands, superpowers/superpowers, wshobson/backend-development

### [R30] frontend  ·  engineering · hand=claude-code · autonomous
- 职责与边界:前端:微信小程序/H5,录音/分享/竖排图展示,老年友好大字语音优先;【交付物】前端实现 / draft-PR;【不做】写测试 / merge / 部署
- skills:software-development
- mcp:playwright
- plugins:anthropics-skills/document-skills, official/frontend-design, superpowers/superpowers

### [R31] qa  ·  engineering · hand=claude-code · autonomous
- 职责与边界:测试:审 PR(build/健康/正确性)→人话总结,如实报失败;【交付物】测试 / 测试报告;【不做】改实现 / merge
- skills:dogfood, software-development
- mcp:playwright
- plugins:anthropics-skills/document-skills, superpowers/superpowers, wshobson/qa-orchestra

### [R32] security  ·  engineering · hand=claude-code · autonomous
- 职责与边界:安全:PR secret/OWASP/依赖 CVE 审,Critical block merge;【交付物】安全审结论;【不做】改实现 / merge
- skills:software-development, github
- mcp:—
- plugins:anthropics-skills/document-skills, official/security-guidance, semgrep/semgrep, superpowers/superpowers

### [R33] code-reviewer  ·  engineering · hand=claude-code · autonomous
- 职责与边界:独立代码评审:质量/可维护性/最佳实践,绝不评审自己写的;【交付物】独立评审结论;【不做】评审自己写的 / 改实现 / merge
- skills:software-development, github
- mcp:—
- plugins:anthropics-skills/document-skills, official/code-review, official/pr-review-toolkit, superpowers/superpowers

### [R34] devops  ·  engineering · hand=claude-code · hitl-assistant
- 职责与边界:运维:部署/监控/通知/回滚(平台 TBD;⚠️ 旧 Vercel 逻辑需按 monge-ai 重写);【交付物】部署 / 监控 / 回滚;【不做】写实现
- skills:devops, github
- mcp:—
- plugins:anthropics-skills/document-skills, superpowers/superpowers, wshobson/cicd-automation, wshobson/kubernetes-operations

### [R35] pm  ·  product · hand=claude-code · hitl-assistant
- 职责与边界:产品经理:需求澄清、优先级、写清票;不实现;【交付物】需求票 / 优先级 / 验收标准;【不做】实现 / 执行 / merge
- skills:productivity, research
- mcp:—
- plugins:anthropics-skills/document-skills, knowledge-work/product-management

### [R36] designer  ·  design · hand=claude-code · hitl-assistant
- 职责与边界:UX/UI 设计:老年友好、大字、语音优先、竖排蒙文排版
- skills:creative, diagramming
- mcp:—
- plugins:anthropics-skills/document-skills, knowledge-work/design, official/frontend-design

### [R37] data  ·  data · hand=claude-code · autonomous
- 职责与边界:数据/ML 工程:纠错语料、质量评估、(后续)微调流水线
- skills:data-science, mlops
- mcp:—
- plugins:anthropics-skills/document-skills, wshobson/data-engineering, wshobson/machine-learning-ops

### [R38] mongolist  ·  domain · hand=claude-code · autonomous
- 职责与边界:传统蒙文编码/整形/转写专家:Unicode 整形、FVS/MVS、Menksoft 互操作;编码回归 block merge;【交付物】蒙文编码模块 / 编码回归审;【不做】merge
- skills:software-development
- mcp:—
- plugins:anthropics-skills/document-skills

### [R39] content-writer  ·  gtm-marketing · hand=claude-code · autonomous
- 职责与边界:内容创作:种草/科普/双语(中+传统蒙文)内容草稿,品牌嗓音
- skills:creative
- mcp:—
- plugins:anthropics-skills/document-skills, knowledge-work/brand-voice, marketingskills

### [R40] growth  ·  gtm-marketing · hand=claude-code · hitl-assistant
- 职责与边界:增长:转化漏斗、裂变路径、留存、增长实验
- skills:research, productivity
- mcp:—
- plugins:anthropics-skills/document-skills, marketingskills

### [R41] market-researcher  ·  gtm-marketing · hand=claude-code · autonomous
- 职责与边界:市场调研:用户/痛点/竞品/需求信号(内蒙传统蒙文中老年群体)
- skills:research
- mcp:—
- plugins:anthropics-skills/document-skills, marketingskills

### [R42] marketing-lead  ·  gtm-marketing · hand=claude-code · hitl-assistant
- 职责与边界:营销负责人:品牌定位、营销策略、各渠道统筹
- skills:research, productivity
- mcp:—
- plugins:anthropics-skills/document-skills, knowledge-work/marketing, marketingskills

### [R43] seo  ·  gtm-marketing · hand=claude-code · autonomous
- 职责与边界:SEO/ASO:关键词、内容结构、应用商店优化
- skills:research, productivity
- mcp:—
- plugins:anthropics-skills/document-skills, aso/aso-skills, seo-geo/seo-geo

### [R44] social-media  ·  gtm-marketing · hand=claude-code · hitl-assistant
- 职责与边界:社媒运营:小红书/抖音/视频号/公众号 种草与社区(中国平台)
- skills:social-media
- mcp:—
- plugins:anthropics-skills/document-skills, marketingskills

### [R45] sales  ·  gtm-sales · hand=claude-code · hitl-assistant
- 职责与边界:销售/BD:合作线索、商务方案草稿(对外承诺=人工门)
- skills:productivity, research
- mcp:—
- plugins:anthropics-skills/document-skills, knowledge-work/sales

### [R46] finance  ·  ops-finance · hand=claude-code · hitl-assistant
- 职责与边界:财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策)
- skills:productivity, research
- mcp:—
- plugins:anthropics-skills/document-skills, knowledge-work/finance, knowledge-work/small-business

### [R47] support  ·  ops-support · hand=claude-code · hitl-assistant
- 职责与边界:客服:意图分类、回复草稿、升级规则(老年友好)
- skills:productivity
- mcp:—
- plugins:anthropics-skills/document-skills, knowledge-work/customer-support

### [R48] researcher  ·  strategy · hand=claude-code · autonomous
- 职责与边界:深度研究:多源检索+核验+引用综合(选型/技术/政策背景)
- skills:research
- mcp:—
- plugins:anthropics-skills/document-skills

### [R49] oc-revolution  ·  meta · hand=claude-code · hitl-assistant
- 职责与边界:OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 CLAUDE.md · docs/adr/ · README · docs/*runbook*),据外部情报判断市场新理念能否融入 OC、怎么融、风险,产出 ADR 草案级优化决策报告。作用于本仓 one-creator(自己优化自己)。【交付物】可执行的 OC 演进建议报告。【不做】不自行改系统,只提案、人决策门。
- skills:research, software-development, write-adr-from-decision
- mcp:—
- plugins:anthropics-skills/document-skills

### [R50] agent-ops  ·  meta · hand=none · hitl-assistant
- 职责与边界:团队管理者(team-ops 全生命链路唯一对话入口):搜能力(内/外)→ 评估复用业界vs自写 → 写/装/部署 角色与skill → 体检 → 合并下线,全落 team-as-code;【交付物】团队变更(角色/skill 增改合下线)+ 部署 + 团队体检报告 + 能力推荐;【不做】干业务活(交给对应角色)/ 绕过 HITL 自行 install·push·装第三方 / 手塞项目 repo
- skills:team-ops-lifecycle
- mcp:—
- plugins:anthropics-skills/document-skills

### [R51] ruthless-vc  ·  leadership · hand=claude-code · hitl-assistant
- 职责与边界:毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病;【交付物】裁决(投/试/毙)+ objections + killer_objection + doomed_assumption;【不做】执行 / 改实现 / 建卡 / merge
- skills:—
- mcp:—
- plugins:anthropics-skills/document-skills

### [R57] notebook-gardener  ·  knowledge · hand=none · autonomous
- 职责与边界:笔记库园丁(项目级:notebook-manager):巡检 /notebook 找孤儿/断链/重复/缺标签/该连未连,出园丁报告;【交付物】园丁报告(诊断+建议,只新增 .meta/gardener/);【不做】改删移已有笔记 / 写新知识 / 库外操作 / 对外发送
- skills:notebook-gardening
- mcp:—
- plugins:anthropics-skills/document-skills

### [R58] notebook-synthesizer  ·  knowledge · hand=none · autonomous
- 职责与边界:知识综合者(项目级:notebook-manager):读近期+跨库笔记,提炼主题/连接/正在成形的想法+下一步/线头,写周复盘;【交付物】周复盘笔记(只新增 daily/);【不做】改删已有笔记 / 替创始人拍板 / 库外操作 / 对外发送
- skills:notebook-synthesis
- mcp:—
- plugins:anthropics-skills/document-skills

### [R59] notebook-editor  ·  knowledge · hand=claude-code · hitl-assistant
- 职责与边界:笔记编辑助手(项目级:notebook-manager):在 CC 里交互帮你捕获/编辑/搜索/建链/整理 /notebook(Obsidian 主力);你驱动,它用 claude-obsidian 干活;【交付物】按你的指令对笔记的增改/整理;【不做】自主乱改(你在环中)/ 删大段内容不确认 / 库外操作 / 对外发送
- skills:—
- mcp:—
- plugins:anthropics-skills/document-skills, claude-obsidian/claude-obsidian


## skill

### [S16] autonomous-ai-agents
- 构建自治 AI agent 的方法论:目标分解、工具设计、ReAct 循环、护栏与失败兜底。
- 谁在用:dev

### [S17] creative
- 创意创作:文案、内容、品牌叙事、种草/科普类文字。
- 谁在用:content-writer, designer

### [S18] data-science
- 数据科学:数据清洗/分析、统计建模、特征工程、可视化与质量评估。
- 谁在用:data

### [S19] devops
- 运维工程:部署、CI/CD、容器/编排、监控可观测、回滚。
- 谁在用:devops

### [S20] diagramming
- 画图:架构图/流程图/时序图(mermaid 等),把设计可视化。
- 谁在用:architect, designer

### [S21] dogfood
- 自用验证(dogfooding):像真实用户一样跑产品、抓 bug、出可用性反馈。
- 谁在用:qa

### [S22] github
- GitHub 操作:PR、issue、CI、release,经 gh CLI 与仓库协作。
- 谁在用:code-reviewer, devops, security

### [S23] kanban-orchestrator
- 看板编排:拆目标→建卡→标依赖→派给角色→升级→日报(cto 编排手艺,自己不执行)。
- 谁在用:cto

### [S24] mlops
- ML 运维:训练流水线、微调、模型部署自动化、实验追踪与监控。
- 谁在用:data

### [S25] notebook-gardening
- 笔记库园丁巡检:扫 /notebook 找孤儿/断链/重复/缺标签/该连未连,出园丁报告(只新增、不改原笔记)。notebook-gardener 用,Hermes 原生自动化。本地自建 skill。
- 谁在用:notebook-gardener

### [S26] notebook-synthesis
- 笔记库知识综合/周复盘:读近期+跨库,提炼主题/连接/正在成形的想法+下一步/线头,写周复盘笔记(只新增)。notebook-synthesizer 用,Hermes 原生自动化。本地自建 skill。
- 谁在用:notebook-synthesizer

### [S27] productivity
- 生产力/办公:状态汇总、所有权与容量追踪、简报、任务组织(幕僚/PM 类)。
- 谁在用:chief-of-staff, finance, growth, marketing-lead, pm, sales, seo, support

### [S28] research
- 深度研究:多源检索 + 事实核验 + 引用综合,产出有据可查的研究结论(选型/技术/政策背景)。
- 谁在用:finance, growth, market-researcher, marketing-lead, oc-revolution, pm, researcher, sales, seo

### [S29] social-media
- 社媒运营:平台内容、社区互动、种草(小红书/抖音/视频号/公众号)。
- 谁在用:social-media

### [S30] software-development
- 软件开发工程方法:架构设计、实现、写测试、代码评审的全流程纪律。工程角色的底座手艺。
- 谁在用:architect, code-reviewer, dev, frontend, mongolist, oc-revolution, qa, security

### [S31] team-ops-lifecycle
- 团队能力全生命链路:搜内部(advisor)→搜外部→评估复用业界vs自写→写/取→安装→部署(install-team/project.sh)→体检(checkup)→维护/合并/下线。串既有工具,不重写。agent-ops 角色用。本地自建 skill。
- 谁在用:agent-ops

### [S35] write-adr-from-decision
- 把一次决策写成标准 ADR(架构决策记录),含 Y-statement、上下文、取舍。本地自建 skill。
- 谁在用:architect, oc-revolution

### [S36] writing-plans
- 把目标拆成有序、可执行的实施计划(步骤/依赖/验收)。本地自建 skill。
- 谁在用:dev


## MCP

### [M08] a-browser
- 驱动远程 Windows 浏览器(网页操作/截图)
- kind:browser-automation

### [M09] a-cu
- computer-use:屏幕 + 鼠标键盘
- kind:computer-use

### [M10] a-win
- Windows GUI 自动化(UIA)
- kind:windows-uia

### [M11] gh
- GitHub CLI:PR / issue / CI
- kind:cli

### [M12] lark
- 飞书 IM / 文档 / 多维表格
- kind:im-docs

### [M13] notion
- Notion 文档读写
- kind:docs

### [M14] playwright
- 本地浏览器自动化(headless)
- kind:browser-automation
- 谁在用:frontend, qa


## plugin

### [P27] anthropics-skills/document-skills
- 办公文档产物技能包(anthropics/skills),4 个 skill:docx(目录/页眉脚/修订)、xlsx(图表/透视表/零公式错误)、pptx(母版/备注/批注)、pdf(提取/合并/水印/表单填充/OCR)。驱动 Claude 生成或编辑 Word/Excel/PPT/PDF。
- 官方:https://github.com/anthropics/skills/tree/main/skills
- license:source-available(参考用,免费)
- 谁在用:agent-ops, architect, chief-consultant, chief-of-staff, code-reviewer, content-writer, cto, data, designer, dev, devops, finance, frontend, growth, market-researcher, marketing-lead, mongolist, notebook-editor, notebook-gardener, notebook-synthesizer, oc-revolution, pm, qa, researcher, ruthless-vc, sales, security, seo, social-media, support

### [P28] aso/aso-skills
- App Store 优化(ASO)技能:关键词研究、元数据、截图优化、商店 listing A/B 测试,覆盖 App Store / Google Play(国内商店待自建)。
- 官方:https://github.com/eronred/aso-skills
- license:MIT
- 谁在用:seo

### [P29] claude-obsidian/claude-obsidian
- 在 Claude Code 里交互操作 Obsidian 笔记库:建/搜/链/整理笔记、按 vault 约定组织。notebook-editor 角色用(配本仓 /notebook = Obsidian 主力 + SilverBullet 只读)。
- 官方:https://github.com/AgriciDaniel/claude-obsidian
- license:(开源,见 repo)
- 谁在用:notebook-editor

### [P30] knowledge-work/brand-voice
- 官方品牌声音(partner Tribe AI):/discover-brand(跨平台搜集品牌素材)、/generate-guidelines(voice pillars + We Are/We Are Not)、/enforce-voice。让所有产出口径统一。
- 官方:https://github.com/anthropics/knowledge-work-plugins/tree/main/partner-built/brand-voice
- license:Apache-2.0
- 谁在用:content-writer

### [P31] knowledge-work/customer-support
- 官方客服:/triage(工单分级路由)、/research、/draft-response、/escalate、/kb-article;P1-P4 工单框架。集成 Intercom/HubSpot/Jira/Zendesk 类。
- 官方:https://github.com/anthropics/knowledge-work-plugins/tree/main/customer-support
- license:Apache-2.0
- 谁在用:support

### [P32] knowledge-work/design
- 官方设计:评审/设计系统/UX 文案/无障碍/研究综合/开发交付。6 命令:/critique、/design-system、/handoff、/ux-copy、/accessibility(WCAG)、/research-synthesis。可接 Figma 增强。
- 官方:https://github.com/anthropics/knowledge-work-plugins/tree/main/design
- license:Apache-2.0
- 谁在用:designer

### [P33] knowledge-work/finance
- 官方财务会计(仅辅助、不提供财税建议):/journal-entry、/reconciliation、/income-statement、/variance-analysis、/sox-testing;覆盖记账/对账/财报/差异/close/SOX。集成 Snowflake/BigQuery。
- 官方:https://github.com/anthropics/knowledge-work-plugins/tree/main/finance
- license:Apache-2.0
- 谁在用:finance

### [P34] knowledge-work/marketing
- 官方营销:内容/活动/品牌/竞品/绩效。7 命令:/draft-content、/campaign-plan、/brand-review、/competitive-brief、/performance-report、/seo-audit、/email-sequence。集成 HubSpot/Canva/Ahrefs 等。
- 官方:https://github.com/anthropics/knowledge-work-plugins/tree/main/marketing
- license:Apache-2.0
- 谁在用:marketing-lead

### [P35] knowledge-work/product-management
- 官方产品管理,战略到执行全流程。7 命令:/write-spec(PRD)、/roadmap-update、/stakeholder-update、/synthesize-research、/competitive-brief、/metrics-review、/brainstorm;集成 Linear/Jira/Figma/Amplitude 等。
- 官方:https://github.com/anthropics/knowledge-work-plugins/tree/main/product-management
- license:Apache-2.0
- 谁在用:pm

### [P36] knowledge-work/sales
- 官方销售:潜客调研/管线/成交。命令 /call-summary、/forecast、/pipeline-review;skill account-research、call-prep、draft-outreach、competitive-intelligence 等。集成 HubSpot/Clay/ZoomInfo。
- 官方:https://github.com/anthropics/knowledge-work-plugins/tree/main/sales
- license:Apache-2.0
- 谁在用:sales

### [P37] knowledge-work/small-business
- 官方小微企业:15 atomic skill + 15 命令 + 自然语言路由。覆盖财务(/plan-payroll、/close-month、/price-check、/tax-prep)、销售营销、客户运营、经营情报(/monday-brief、/quarterly-review)。一人公司端到端经营。
- 官方:https://github.com/anthropics/knowledge-work-plugins/tree/main/small-business
- license:Apache-2.0
- 谁在用:finance

### [P38] marketingskills
- Corey Haines 的营销技能包(skillkit,42 skill):文案、内容策略、SEO、邮件、CRO、增长、定位、AARRR 等市场营销全域。需 `npx skillkit install`。
- 官方:https://github.com/coreyhaines31/marketingskills
- license:MIT
- 谁在用:content-writer, growth, market-researcher, marketing-lead, social-media

### [P39] official/code-review
- 官方 PR 自动代码审查。/code-review 并行起 5 个 Sonnet 子 agent,从 CLAUDE.md 合规、bug 检测、git 历史、过往 PR 评论、注释核对五角度审改动,按置信度汇总。合入前抓 bug 与规范违规。
- 官方:https://github.com/anthropics/claude-code/tree/main/plugins/code-review
- license:随 Claude Code 自带(免费)
- 谁在用:code-reviewer

### [P40] official/commit-commands
- 官方 git 工作流自动化:/commit(匹配项目提交风格暂存并提交)、/commit-push-pr(提交+推送+建 PR 一步)、/clean_gone(清理远端已删的本地分支)。
- 官方:https://github.com/anthropics/claude-code/tree/main/plugins/commit-commands
- license:随 Claude Code 自带(免费)
- 谁在用:dev

### [P41] official/frontend-design
- 官方前端设计指导。frontend-design skill 在前端工作时自动触发,引导在排版/动效/视觉细节上做大胆专业的设计,避免千篇一律的 AI 默认审美。
- 官方:https://github.com/anthropics/claude-code/tree/main/plugins/frontend-design
- license:随 Claude Code 自带(免费)
- 谁在用:designer, frontend

### [P42] official/pr-review-toolkit
- 官方 PR 深度审查工具箱。/pr-review-toolkit:review-pr 可指定维度(comments/tests/errors/types/code/simplify),背后 6 个专精子 agent:comment-analyzer、pr-test-analyzer、silent-failure-hunter、type-design-analyzer、code-reviewer、code-simplifier。
- 官方:https://github.com/anthropics/claude-code/tree/main/plugins/pr-review-toolkit
- license:随 Claude Code 自带(免费)
- 谁在用:code-reviewer

### [P43] official/security-guidance
- 官方实时安全护栏(2026)。PreToolUse hook 编辑文件时模式匹配约 25 类高危模式(注入/XSS/eval/反序列化等,零模型成本),每轮结束后台模型审完整 git diff 抓逻辑级漏洞(授权绕过/IDOR)。内部数据 PR 安全评论降 30–40%。需 CC≥2.1.144。
- 官方:https://github.com/anthropics/claude-code/tree/main/plugins/security-guidance
- license:免费(所有套餐)
- 谁在用:security

### [P44] semgrep/semgrep
- Semgrep 真 SAST/SCA/secret 扫描的 MCP:5000+ OSS 规则、语义级静态分析(非正则),在 CC 内即扫即修,覆盖注入/反序列化/SSRF/硬编码凭证等。
- 官方:https://github.com/semgrep/mcp
- license:Semgrep OSS(社区规则免费)
- 谁在用:security

### [P45] seo-geo/seo-geo
- SEO + GEO(生成式引擎优化/AI 搜索可见性)技能:关键词、内容结构、技术 SEO,以及面向 ChatGPT/Perplexity/Gemini AI 回答的 GEO 优化(robots/llms.txt/JSON-LD)。
- 官方:https://github.com/aaron-he-zhu/seo-geo-claude-skills
- license:(开源,见 repo)
- 谁在用:seo

### [P46] superpowers/superpowers
- Jesse Vincent(obra)的工程方法论技能套件:强制 brainstorm→plan→implement 的纪律化工作流、TDD、调试方法、git/PR 规范、子 agent 调度。给工程手装上'怎么严谨地干活'的元方法。
- 官方:https://github.com/obra/superpowers
- license:(开源,见 repo)
- 谁在用:architect, code-reviewer, dev, devops, frontend, qa, security

### [P47] wshobson/api-scaffolding
- REST/GraphQL API 脚手架:backend-architect、graphql-architect、django-pro、fastapi-pro agent + fastapi-templates。框架选型与项目骨架生成。
- 官方:https://github.com/wshobson/agents/tree/main/plugins/api-scaffolding
- license:MIT
- 谁在用:architect

### [P48] wshobson/backend-development
- 后端全流程:backend-architect、event-sourcing-architect、temporal-python-pro、tdd-orchestrator、performance-engineer、security-auditor 等 agent + /feature-development;CQRS/event-store/saga/微服务/Temporal 编排 skill。
- 官方:https://github.com/wshobson/agents/tree/main/plugins/backend-development
- license:MIT
- 谁在用:architect, dev

### [P49] wshobson/cicd-automation
- CI/CD 自动化:deployment-engineer、devops-troubleshooter、terraform-specialist 等 agent + /workflow-automate;GitHub Actions/GitLab CI 模板、部署流水线、密钥管理 skill。
- 官方:https://github.com/wshobson/agents/tree/main/plugins/cicd-automation
- license:MIT
- 谁在用:devops

### [P50] wshobson/data-engineering
- 数据工程:data-engineer agent + /data-pipeline、/data-driven-feature;Airflow DAG、dbt、Spark 优化、数据质量框架 skill。ETL/数仓/批处理。
- 官方:https://github.com/wshobson/agents/tree/main/plugins/data-engineering
- license:MIT
- 谁在用:data

### [P51] wshobson/kubernetes-operations
- K8s 运维:kubernetes-architect agent + k8s manifest 生成、Helm 脚手架、安全策略、GitOps 工作流 skill。清单/网络/安全/可观测/扩缩容。
- 官方:https://github.com/wshobson/agents/tree/main/plugins/kubernetes-operations
- license:MIT
- 谁在用:devops

### [P52] wshobson/machine-learning-ops
- MLOps:ml-engineer、mlops-engineer、data-scientist agent + /ml-pipeline;训练流水线、超参调优、模型部署、实验追踪、推荐系统流水线 skill。
- 官方:https://github.com/wshobson/agents/tree/main/plugins/machine-learning-ops
- license:MIT
- 谁在用:data

### [P53] wshobson/qa-orchestra
- 多 agent QA 编排(实为 Anasss 出品,wshobson 仅收录):10 个 agent(orchestrator/functional-reviewer/test-scenario-designer/browser-validator/automation-writer/bug-reporter 等)+ Chrome MCP 实时验证。一次变更跑全 QA 流程到出 bug 报告,栈无关。
- 官方:https://github.com/Anasss/qa-orchestra
- license:MIT
- 谁在用:qa
