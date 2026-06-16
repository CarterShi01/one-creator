# TEAM — 一人公司创业团队全景(★生成★,勿手编;改 roster.yaml 后跑 scripts/gen-team.sh)

**30 个 agent 角色 · 13 个 division**。元数据真相源=`roster.yaml`;身份=`roles/<role>.md`;路由=`docs/routing.md`;手层=`docs/HANDS.md`+`bridge/plugins.yaml`;安装=`scripts/install-team.sh`(team→hermes-home,单向)。

> tier: core=默认安装 · optional=--all 才装。autonomy: autonomous=可自跑 · hitl-assistant=产草稿/创始人拍板,对外/不可逆动作必须人工门。

## leadership

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| chief-consultant | core | hitl-assistant | 首席咨询顾问:给一件事推荐最合适的【角色+skill/mcp/plugin】并排序,多轮讨论;只推荐不执行;【交付物】能力推荐;【不做】执行 / 建卡 / 派活 / merge |  | hermes-cli, memory | — | orchestrator |
| cto | core | autonomous | 路由型总指挥:拆目标→建看板卡派给角色→升级→日报,自己绝不执行;【交付物】路由 / 看板卡 / 升级 / 日报;【不做】执行 / merge | kanban-orchestrator | hermes-cli, kanban, memory | — | orchestrator |
| ruthless-vc | core | hitl-assistant | 毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病;【交付物】裁决(投/试/毙)+ objections + killer_objection + doomed_assumption;【不做】执行 / 改实现 / 建卡 / merge |  | hermes-cli, file | claude-code | leaf |
| chief-of-staff | optional | hitl-assistant | 幕僚长:汇总各角色状态、追踪所有权/容量/阻塞、给创始人简报 | productivity | hermes-cli, kanban, memory | — | orchestrator |

## engineering

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| architect | core | autonomous | 系统架构师:选型、接口契约、技术路线、架构评审;【交付物】设计文档 / 接口契约 / 技术路线 / 架构评审;【不做】写实现 / 写测试 / merge | software-development, diagramming, write-adr-from-decision | hermes-cli, terminal, file | claude-code | leaf |
| dev | core | autonomous | 后端/实现:挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR;【交付物】后端实现 / draft-PR;【不做】写测试 / 改接口契约 / merge / 部署 | software-development, autonomous-ai-agents, writing-plans | hermes-cli, terminal, file, code_execution | claude-code | leaf |
| frontend | core | autonomous | 前端:微信小程序/H5,录音/分享/竖排图展示,老年友好大字语音优先;【交付物】前端实现 / draft-PR;【不做】写测试 / merge / 部署 | software-development | hermes-cli, terminal, file, code_execution, mcp:playwright | claude-code | leaf |
| qa | core | autonomous | 测试:审 PR(build/健康/正确性)→人话总结,如实报失败;【交付物】测试 / 测试报告;【不做】改实现 / merge | dogfood, software-development | hermes-cli, terminal, file, mcp:playwright | claude-code | leaf |
| security | core | autonomous | 安全:PR secret/OWASP/依赖 CVE 审,Critical block merge;【交付物】安全审结论;【不做】改实现 / merge | software-development, github | hermes-cli, terminal, file | claude-code | leaf |
| code-reviewer | optional | autonomous | 独立代码评审:质量/可维护性/最佳实践,绝不评审自己写的;【交付物】独立评审结论;【不做】评审自己写的 / 改实现 / merge | software-development, github | hermes-cli, terminal, file | claude-code | leaf |
| devops | optional | hitl-assistant | 运维:部署/监控/通知/回滚(平台 TBD;⚠️ 旧 Vercel 逻辑需按 monge-ai 重写);【交付物】部署 / 监控 / 回滚;【不做】写实现 | devops, github | hermes-cli, terminal, file, code_execution | claude-code | leaf |

## product

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| pm | core | hitl-assistant | 产品经理:需求澄清、优先级、写清票;不实现;【交付物】需求票 / 优先级 / 验收标准;【不做】实现 / 执行 / merge | productivity, research | hermes-cli, web, file | claude-code | leaf |

## design

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| designer | optional | hitl-assistant | UX/UI 设计:老年友好、大字、语音优先、竖排蒙文排版 | creative, diagramming | hermes-cli, web, file | claude-code | leaf |

## data

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| data | optional | autonomous | 数据/ML 工程:纠错语料、质量评估、(后续)微调流水线 | data-science, mlops | hermes-cli, terminal, file, code_execution | claude-code | leaf |

## domain

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| mongolist | core | autonomous | 传统蒙文编码/整形/转写专家:Unicode 整形、FVS/MVS、Menksoft 互操作;编码回归 block merge;【交付物】蒙文编码模块 / 编码回归审;【不做】merge | software-development | hermes-cli, terminal, file | claude-code | leaf |

## gtm-marketing

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| content-writer | optional | autonomous | 内容创作:种草/科普/双语(中+传统蒙文)内容草稿,品牌嗓音 | creative | hermes-cli, web, file | claude-code | leaf |
| growth | optional | hitl-assistant | 增长:转化漏斗、裂变路径、留存、增长实验 | research, productivity | hermes-cli, web, file | claude-code | leaf |
| market-researcher | optional | autonomous | 市场调研:用户/痛点/竞品/需求信号(内蒙传统蒙文中老年群体) | research | hermes-cli, web, file | claude-code | leaf |
| marketing-lead | optional | hitl-assistant | 营销负责人:品牌定位、营销策略、各渠道统筹 | research, productivity | hermes-cli, web, file | claude-code | leaf |
| seo | optional | autonomous | SEO/ASO:关键词、内容结构、应用商店优化 | research, productivity | hermes-cli, web, file | claude-code | leaf |
| social-media | optional | hitl-assistant | 社媒运营:小红书/抖音/视频号/公众号 种草与社区(中国平台) | social-media | hermes-cli, web, file | claude-code | leaf |

## gtm-sales

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| sales | optional | hitl-assistant | 销售/BD:合作线索、商务方案草稿(对外承诺=人工门) | productivity, research | hermes-cli, web, file | claude-code | leaf |

## ops-finance

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| finance | optional | hitl-assistant | 财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策) | productivity, research | hermes-cli, web, file | claude-code | leaf |

## ops-support

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| support | optional | hitl-assistant | 客服:意图分类、回复草稿、升级规则(老年友好) | productivity | hermes-cli, web, file | claude-code | leaf |

## strategy

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| researcher | optional | autonomous | 深度研究:多源检索+核验+引用综合(选型/技术/政策背景) | research | hermes-cli, web, file | claude-code | leaf |

## meta

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| agent-ops | core | hitl-assistant | 团队管理者(team-ops 全生命链路唯一对话入口):搜能力(内/外)→ 评估复用业界vs自写 → 写/装/部署 角色与skill → 体检 → 合并下线,全落 team-as-code;【交付物】团队变更(角色/skill 增改合下线)+ 部署 + 团队体检报告 + 能力推荐;【不做】干业务活(交给对应角色)/ 绕过 HITL 自行 install·push·装第三方 / 手塞项目 repo | team-ops-lifecycle | hermes-cli, terminal, file | — | leaf |
| oc-revolution | core | hitl-assistant | OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 CLAUDE.md · docs/adr/ · README · docs/*runbook*),据外部情报判断市场新理念能否融入 OC、怎么融、风险,产出 ADR 草案级优化决策报告。作用于本仓 one-creator(自己优化自己)。【交付物】可执行的 OC 演进建议报告。【不做】不自行改系统,只提案、人决策门。 | research, software-development, write-adr-from-decision | hermes-cli, web, file, code_execution | claude-code | leaf |

## knowledge

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| notebook-editor | optional | hitl-assistant | 笔记编辑助手(项目级:notebook-manager):在 CC 里交互帮你捕获/编辑/搜索/建链/整理 /notebook(Obsidian 主力);你驱动,它用 claude-obsidian 干活;【交付物】按你的指令对笔记的增改/整理;【不做】自主乱改(你在环中)/ 删大段内容不确认 / 库外操作 / 对外发送 |  | hermes-cli, file | claude-code | leaf |
| notebook-gardener | optional | autonomous | 笔记库园丁(项目级:notebook-manager):巡检 /notebook 找孤儿/断链/重复/缺标签/该连未连,出园丁报告;【交付物】园丁报告(诊断+建议,只新增 .meta/gardener/);【不做】改删移已有笔记 / 写新知识 / 库外操作 / 对外发送 | notebook-gardening | hermes-cli, file, terminal | — | leaf |
| notebook-synthesizer | optional | autonomous | 知识综合者(项目级:notebook-manager):读近期+跨库笔记,提炼主题/连接/正在成形的想法+下一步/线头,写周复盘;【交付物】周复盘笔记(只新增 daily/);【不做】改删已有笔记 / 替创始人拍板 / 库外操作 / 对外发送 | notebook-synthesis | hermes-cli, file, terminal | — | leaf |

## 👤 Human-only(不建 agent,补全 org chart)

- founder-ceo(方向/拍板/对外承诺/验收)
- legal(民族语言内容监管/微信内容安全/个人语音数据/ICP备案 —— 真人+专业SaaS)
- accounting(审计/税务/合规 —— 真人+记账SaaS)

