# TEAM — 一人公司创业团队全景(★生成★,勿手编;改 roster.yaml 后跑 scripts/gen-team.sh)

**23 个 agent 角色 · 11 个 division**。元数据真相源=`roster.yaml`;身份=`roles/<role>.md`;路由=`docs/routing.md`;手层=`docs/HANDS.md`+`catalog/plugins.yaml`;安装=`scripts/install-team.sh`(team→hermes-home,单向)。

> tier: core=默认安装 · optional=--all 才装。autonomy: autonomous=可自跑 · hitl-assistant=产草稿/创始人拍板,对外/不可逆动作必须人工门。

## leadership

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| cto | core | autonomous | 路由型总指挥:拆目标→建看板卡派给角色→升级→日报,自己绝不执行 | kanban-orchestrator | hermes-cli, kanban, memory | — | orchestrator |
| chief-of-staff | optional | hitl-assistant | 幕僚长:汇总各角色状态、追踪所有权/容量/阻塞、给创始人简报 | productivity | hermes-cli, kanban, memory | — | orchestrator |

## engineering

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| architect | core | autonomous | 系统架构师:选型、接口契约、技术路线、架构评审 | software-development, diagramming, write-adr-from-decision | hermes-cli, terminal, file | claude-code | leaf |
| dev | core | autonomous | 后端/实现:挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR | software-development, autonomous-ai-agents, writing-plans | hermes-cli, terminal, file, code_execution | claude-code | leaf |
| frontend | core | autonomous | 前端:微信小程序/H5,录音/分享/竖排图展示,老年友好大字语音优先 | software-development | hermes-cli, terminal, file, code_execution, mcp:playwright | claude-code | leaf |
| qa | core | autonomous | 测试:审 PR(build/健康/正确性)→人话总结,如实报失败 | dogfood, software-development | hermes-cli, terminal, file, mcp:playwright | claude-code | leaf |
| security | core | autonomous | 安全:PR secret/OWASP/依赖 CVE 审,Critical block merge | software-development, github | hermes-cli, terminal, file | claude-code | leaf |
| code-reviewer | optional | autonomous | 独立代码评审:质量/可维护性/最佳实践,绝不评审自己写的 | software-development, github | hermes-cli, terminal, file | claude-code | leaf |
| devops | optional | hitl-assistant | 运维:部署/监控/通知/回滚(平台 TBD;⚠️ 旧 Vercel 逻辑需按 monge-ai 重写) | devops, github | hermes-cli, terminal, file, code_execution | claude-code | leaf |

## product

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |
|---|---|---|---|---|---|---|---|
| pm | core | hitl-assistant | 产品经理:需求澄清、优先级、写清票;不实现 | productivity, research | hermes-cli, web, file | claude-code | leaf |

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
| mongolist | core | autonomous | 传统蒙文编码/整形/转写专家:Unicode 整形、FVS/MVS、Menksoft 互操作;编码回归 block merge | software-development | hermes-cli, terminal, file | claude-code | leaf |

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

## 👤 Human-only(不建 agent,补全 org chart)

- founder-ceo(方向/拍板/对外承诺/验收)
- legal(民族语言内容监管/微信内容安全/个人语音数据/ICP备案 —— 真人+专业SaaS)
- accounting(审计/税务/合规 —— 真人+记账SaaS)

