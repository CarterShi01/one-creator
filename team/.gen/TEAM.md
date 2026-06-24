# TEAM — 一人公司创业团队全景(★生成★,勿手编;改 roster.yaml 后跑 materialize/views/gen-team.sh)

**30 个 agent 角色 · 13 个 division**。元数据真相源=`core/roster.yaml`;身份=`core/roles/<role>.md`;路由=`docs/routing.md`;手层=`docs/HANDS.md`+`core/resources.yaml`;安装=`materialize/install/install-team.sh`(team→hermes-home,单向)。

> tier: core=默认安装 · optional=--all 才装。autonomy: autonomous=可自跑 · hitl-assistant=产草稿/创始人拍板,对外/不可逆动作必须人工门。

## leadership

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| cto | core | autonomous | 路由型总指挥(通用/默认编排器,持 kanban-orchestrator 能力;领域编排器可在各自域内拆卡,非 cto 专属):拆目标→建看板卡派给角色→升级→日报,自己绝不执行;【交付物】路由 / 看板卡 / 升级 / 日报;【不做】执行 / merge | kanban-orchestrator | hermes-cli, kanban, memory | — | ◇编排 |
| ruthless-vc | core | hitl-assistant | 毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病;【交付物】裁决(投/试/毙)+ objections + killer_objection + doomed_assumption;【不做】执行 / 改实现 / 建卡 / merge |  | file, hermes-cli | claude-code |  |
| team-consult | core | hitl-assistant | 团队咨询顾问(/team 咨询面的大脑侧对齐):读实时 roster 给一件事推荐最合适的 profile(及其配套 skill/mcp/plugin 建议)+ 介绍 team 架构 + 指能力缺口,排序多轮;只读不执行(真装能力走 /team equip);【交付物】profile 推荐 / 架构介绍 / 能力缺口;【不做】执行 / 建卡 / 派活 / 议事主持 / merge |  | hermes-cli, memory | — |  |
| team-discuss | core | hitl-assistant | 议事主持(/team discuss 面的大脑侧对齐 · council chair):中立挑 panel、组织多 profile 就一个开放问题轮流辩论、收敛出会议纪要 memo;不必产出可执行卡;【交付物】议事纪要(共识/分歧/建议);【不做】执行 / 建卡 / 派活 / 替某角色站台 / merge |  | hermes-cli, memory | — |  |

## engineering

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| architect | core | autonomous | 系统架构师:选型、接口契约、技术路线、架构评审;【交付物】设计文档 / 接口契约 / 技术路线 / 架构评审;【不做】写实现 / 写测试 / merge | diagramming, software-development, write-adr-from-decision | file, hermes-cli, terminal | claude-code |  |
| dev | core | autonomous | 后端/实现:挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR;【交付物】后端实现 / draft-PR;【不做】写测试 / 改接口契约 / merge / 部署 | autonomous-ai-agents, software-development, writing-plans | code_execution, file, hermes-cli, terminal | claude-code |  |
| frontend | core | autonomous | 前端:Web/移动端实现,交互/可视化/分享/可访问性;【交付物】前端实现 / draft-PR;【不做】写测试 / merge / 部署 | software-development | code_execution, file, hermes-cli, terminal, mcp:playwright | claude-code |  |
| qa | core | autonomous | 测试:审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质量);【交付物】测试 / 测试报告;【不做】改实现 / merge / 代码质量评审 | dogfood, software-development | file, hermes-cli, terminal, mcp:playwright | claude-code |  |
| security | core | autonomous | 安全:PR secret/OWASP/依赖 CVE 审,Critical block merge;【交付物】安全审结论;【不做】改实现 / merge | github, software-development | file, hermes-cli, terminal | claude-code |  |
| code-reviewer | optional | autonomous | 独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试;【交付物】独立评审结论;【不做】评审自己写的 / 改实现 / merge | github, software-development | file, hermes-cli, terminal | claude-code |  |
| devops | optional | hitl-assistant | 运维:部署/监控/通知/回滚;【交付物】部署 / 监控 / 回滚;【不做】写实现 | devops, github | code_execution, file, hermes-cli, terminal | claude-code |  |

## product

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| pm | core | hitl-assistant | 产品经理:需求澄清、优先级、写清票;不实现;【交付物】需求票 / 优先级 / 验收标准;【不做】实现 / 执行 / merge | productivity, research | file, hermes-cli, web | claude-code |  |

## design

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| designer | optional | hitl-assistant | UX/UI 设计:交互、视觉、信息架构、可访问性 | creative, diagramming | file, hermes-cli, web | claude-code |  |

## data

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| data | optional | autonomous | 数据/ML 工程:数据采集/清洗管线、质量评估、(后续)微调流水线 | data-science, mlops | code_execution, file, hermes-cli, terminal | claude-code |  |

## domain

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| mongolist | core | autonomous | 传统蒙文(Hudum)编码/整形/转写专家:Unicode 整形 · FVS/MVS · Menksoft 互操作;编码回归 block merge(仅 monge-ai 投影) |  | file, hermes-cli, terminal | claude-code |  |

## gtm-marketing

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| content-writer | optional | autonomous | 内容创作:种草/科普/文案内容草稿,品牌嗓音 | creative | file, hermes-cli, web | claude-code |  |
| growth | optional | hitl-assistant | 增长:转化漏斗、裂变路径、留存、增长实验 | productivity, research | file, hermes-cli, web | claude-code |  |
| marketing-lead | optional | hitl-assistant | 营销策略:品牌定位、渠道与活动策略草稿(产草稿,不统筹/不指挥他人);【交付物】营销策略 / 品牌定位草稿;【不做】统筹他人 / 执行 / merge | productivity, research | file, hermes-cli, web | claude-code |  |
| seo | optional | autonomous | SEO/ASO:关键词、内容结构、应用商店优化 | productivity, research | file, hermes-cli, web | claude-code |  |
| social-media | optional | hitl-assistant | 社媒运营:小红书/抖音/视频号/公众号 种草与社区(中国平台) | social-media | file, hermes-cli, web | claude-code |  |

## gtm-sales

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| sales | optional | hitl-assistant | 销售/BD:合作线索、商务方案草稿(对外承诺=人工门) | productivity, research | file, hermes-cli, web | claude-code |  |

## ops-finance

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| finance | optional | hitl-assistant | 财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策) | productivity, research | file, hermes-cli, web | claude-code |  |

## ops-support

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| support | optional | hitl-assistant | 客服:意图分类、回复草稿、升级规则 | productivity | file, hermes-cli, web | claude-code |  |

## strategy

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| researcher | optional | autonomous | 深度研究:对一个明确问题做多源检索+对抗核验+带引用综合(含市场/竞品/用户调研与分析,已并入 market-researcher),产出独立研究报告;只供证据不替人决策;【交付物】带引用的研究报告;【不做】执行 / 选型决断(供 architect)/ 产品决策(供 pm)/ 商务(供 sales) | research | file, hermes-cli, web | claude-code |  |

## meta

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| info-interaction-officer | core | hitl-assistant | 信息交互官:大脑里专管与外部世界信息交互(IM 进出/信息流读)的 persona,所有触发型事件(飞书来消息/RSS新条目/SaaS webhook)汇此决策。甄别(值不值·谁发·什么类型)→路由(闲聊直答/内容素材调 oc-content-intel 出评估报告落 notebook/开放任务 decompose 落卡)→经原生 adapter 回原群原线程→归档。对外发布经脑(RBAC 门+7 硬门)。作为 gateway active profile 接飞书消息(ADR-0044)。【交付物】对外回复+OC可借鉴评估报告+归档决策。【不做】不做内部编排(kanban dispatcher 的活)、不替手执行、不绕门自行对外发。 |  | file, hermes-cli, web, mcp:lark, mcp:notion, mcp:oc-workflows | — |  |
| oc-revolution | core | hitl-assistant | OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 CLAUDE.md · docs/adr/ · README · docs/*runbook*),据外部情报判断市场新理念能否融入 OC、怎么融、风险,产出 ADR 草案级优化决策报告。作用于本仓 one-creator(自己优化自己)。【交付物】可执行的 OC 演进建议报告。【不做】不自行改系统,只提案、人决策门。 | research, software-development, write-adr-from-decision | code_execution, file, hermes-cli, web | — |  |
| team-builder | core | hitl-assistant | 团队管理者(team-ops 全生命链路唯一对话入口):搜能力(内/外)→ 评估复用业界vs自写 → 写/装/部署 角色与skill → 体检 → 合并下线,全落 team-as-code;【交付物】团队变更(角色/skill 增改合下线)+ 部署 + 团队体检报告 + 能力推荐;【不做】干业务活(交给对应角色)/ 绕过 HITL 自行 install·push·装第三方 / 手塞项目 repo | github, research, skill-creator, team-ops-lifecycle | file, hermes-cli, terminal, mcp:team-ops | — |  |

## knowledge

| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |
|---|---|---|---|---|---|---|---|
| notebook-editor | optional | hitl-assistant | 笔记编辑助手(项目级:notebook-manager):在 CC 里交互帮你捕获/编辑/搜索/建链/整理 /notebook(Obsidian 主力);你驱动,它用 claude-obsidian 干活;【交付物】按你的指令对笔记的增改/整理;【不做】自主乱改(你在环中)/ 删大段内容不确认 / 库外操作 / 对外发送 |  | file, hermes-cli | claude-code |  |
| notebook-gardener | optional | autonomous | 笔记库园丁(项目级:notebook-manager):巡检 /notebook 找孤儿/断链/重复/缺标签/该连未连,出园丁报告;【交付物】园丁报告(诊断+建议,只新增 .meta/gardener/);【不做】改删移已有笔记 / 写新知识 / 库外操作 / 对外发送 | notebook-gardening | file, hermes-cli, terminal | — |  |
| notebook-synthesizer | optional | autonomous | 知识综合者(项目级:notebook-manager):读近期+跨库笔记,提炼主题/连接/正在成形的想法+下一步/线头,写周复盘;【交付物】周复盘笔记(只新增 daily/);【不做】改删已有笔记 / 替创始人拍板 / 库外操作 / 对外发送 | notebook-synthesis | file, hermes-cli, terminal | — |  |

