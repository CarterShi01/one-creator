# Super Team 版图 — 一人公司全景(layers × roles × skills × hands × workmode)

> 把团队**全景**一张图看清:正交分层骨架 × 23 角色 × 每角色 skill × 执行 hand × workmode 切分 + 推荐清单。
> 地基:[`orthogonal-layers-and-orchestration.md`](orthogonal-layers-and-orchestration.md)(正交层)· [`workmode-pattern.md`](workmode-pattern.md)(手的状态隔离)· [`team/`](../team/)(花名册真相源)· [`team-references.md`](team-references.md)(调研出处)。
> 维护:角色全景见 `team/TEAM.md`(生成);本文是**叠加的 skill/hand/workmode 设计层**。

## 0. 四层正交骨架(the spine)
```
Hermes 实例(永远 1 个,常驻底座)
 ├─ workspace(项目轴)  = repo / terminal.cwd        每项目 1 个
 ├─ profile(角色轴)    = 身份+记忆+skill+tool+凭证+model  每角色 1 套(per-profile 独立)
 └─ Kanban(协作轴)     = 跨角色任务 DAG               每项目 1 块板
   CLAUDE.md/roadmap = 项目上下文(不是轴)
```
**开源嫁接铁律**:方法论 → **skill(上 profile)**· 执行 → **hand(上 workspace)**· 编排 → **Kanban**· 经营 → **人**。
**自动化 = 验证门(L1–L4)**,不只是 profile;**merge / 花钱 / 删数据 / 对外 = 永久留人**。

## 1. 三层叠加视图(一个角色 = profile × skills × hand × workmode)
```
profile(角色,team/profiles/<role>)
   = SOUL(身份) + config(model/toolsets/mcp) + skills[](方法论+领域) + 委派的 hand(s)
        │ 装方法论 skill                          │ 委派执行
        ▼                                         ▼
   skill 层(SKILL.md 标准,Hermes/CC 通用)     hand 层(CC/Codex/MCP/render…)
                                                  └ workmode:状态定位符按 profile 隔离 or 共享
```

## 2. 角色层(23 agent / 11 division + 3 human · 详见 team/TEAM.md)
leadership: cto·chief-of-staff · engineering: architect·dev·frontend·qa·security·code-reviewer·devops · product/design/data/domain: pm·designer·data·**mongolist** · gtm-marketing: market-researcher·content-writer·seo·social-media·growth·marketing-lead · sales/ops/strategy: sales·finance·support·researcher · 👤human: founder-ceo·legal·accounting。
tier: core 8 / optional 15 · autonomy: autonomous 13 / hitl-assistant 10。

## 3. SKILL 层(方法论+领域,装 profile;SKILL.md 开放标准)
**核心套件(每个 worker 都装 = "把活干好"的地板)**:`brainstorming` · `writing-plans`+`executing-plans` · `verification-before-completion` · `requesting/receiving-code-review` · `using-git-worktrees` · `writing-skills`(均 obra/superpowers,~221k★ MIT)。脑专用:`kanban-orchestrator`(cto)/ `kanban-worker`(worker)。

**角色 → 推荐 skill(源)**:
| 角色 | skills(源) |
|---|---|
| cto/chief-of-staff | kanban-orchestrator(Hermes)· dispatching-parallel-agents(superpowers)· productivity/notion/google-workspace(knowledge-work/Hermes) |
| architect | writing-plans·brainstorming(superpowers)· spike·architecture-diagram·excalidraw(Hermes) |
| dev | TDD·executing-plans·git-worktrees·requesting-code-review(superpowers)· python-debugpy·github-pr-workflow(Hermes) |
| frontend | dev套 + claude-design·popular-web-designs·sketch(Hermes)· web-app-testing(anthropics) |
| qa | dogfood(Hermes)·TDD·verification-before-completion(superpowers)·web-app-testing |
| security | requesting-code-review(Hermes,pre-commit 扫描)·systematic-debugging + 内置 /security-review |
| code-reviewer | receiving/requesting-code-review(superpowers)·github-code-review·simplify-code(Hermes) |
| devops | kanban-worker·github-repo-management·github-auth(Hermes)·systematic-debugging |
| pm | **product-management plugin**(write-spec/plan-roadmap/synthesize-research)(knowledge-work)·notion·github-issues |
| designer | claude-design·excalidraw·baoyu-infographic·sketch(Hermes)·design-md(anthropics) |
| data | **data plugin**(write-sql/run-analysis/build-dashboard)·jupyter-live-kernel·xlsx |
| **mongolist** | ⚠️ **GAP → 自建 `encoding-review`**(见 §6) |
| market-researcher | marketing:competitive-brief·customer-research(coreyhaines31)·blogwatcher·arxiv·deep-research |
| content-writer | content-creation/draft-content(knowledge-work)·copywriting·content-strategy(coreyhaines31)·humanizer·docx |
| seo | **seo-geo-claude-skills**(全套)+ ai-seo/programmatic-seo/schema(coreyhaines31) |
| social-media | xurl(X,Hermes)·youtube-content · ⚠️ **CN 平台 GAP → 自建 social-media-cn** |
| growth | cro/onboarding/referrals/ab-testing/churn(coreyhaines31)·analytics |
| marketing-lead | brand-review/campaign-plan/email-sequence(knowledge-work)·launch/pricing(coreyhaines31) |
| sales | **sales plugin**(research-prospect/call-prep/draft-outreach/battlecards)·cold-email(coreyhaines31)·pptx |
| finance | **finance plugin**(reconcile/statements/variance/close)·xlsx·pricing |
| support | **customer-support plugin**(triage/draft-response/escalate/kb-article) |
| researcher | deep-research·arxiv·research-paper-writing·blogwatcher·enterprise-search |

**权威源**:obra/superpowers(221k★)· anthropics/skills(148k★)+ knowledge-work-plugins(19.7k★)+ claude-plugins-official(29.6k★)· Hermes skills-catalog · coreyhaines31/marketingskills(32.5k★,MIT)· aaron-he-zhu/seo-geo-claude-skills(1.5k★)· agentskills.io。
⚠️ 业务 skill **不共享记忆**:顺序交接时把上游产出粘进下游 prompt 或走看板卡。

## 4. HAND 层(执行后端 · 工具/MCP + 接法 + workmode + 优先级)
| # | hand | 干什么 | 工具(★·license) | 接法 | workmode | 优先级 |
|---|---|---|---|---|---|---|
| 1 | **Claude Code** ✅ | 主编码/agentic | Anthropic CC | CLI+shim | **isolate**(CLAUDE_CONFIG_DIR/profile) | now |
| 2 | **Playwright MCP** ✅ | 浏览器/抓取/无头QA | microsoft/playwright-mcp(28.5k·Apache) | MCP 服务 | MCP-per-profile | now |
| 3 | **Lark MCP** ✅ | IM+文档+日历 | larksuite/lark-openapi-mcp(官方·MIT) | MCP 服务 | MCP-per-profile | now |
| 4 | **deep-research** ✅ | 多源研究综合 | 本地 skill | 脑 skill | — | now |
| 5 | **web-search/fetch MCP** | 便宜常规检索 | exa-mcp + mcp/fetch(MIT) | MCP/config.yaml | SaaS-key/MCP-per-profile | **add now** |
| 6 | **office-doc skills** | 投资 deck/spec/财务表/PDF | anthropics/skills docx·pptx·xlsx·pdf(源可见,非OSS) | 脑 skill(全局) | — | **add now** |
| 7 | **Mongolian MCP** 🔨 | 转码+竖排整形+转写断言 | 自建:suragch/mongol_code + HarfBuzz hb-shape + Pango;HuffmanTranslit 自写 | 建 stdio MCP | MCP-per-profile(mongolist) | **add now(护城河)** |
| 8 | **Codex** | 第 2 编码手(并发 worktree) | openai/codex(75k·Apache,也是 MCP) | CLI+shim(choose-engine 路由) | **isolate**(CODEX_HOME) | 并发时 |
| 9 | image-gen | 祝福图生成背景 | FLUX(fal/Replicate API)/ComfyUI-MCP | API/MCP skill | SaaS-account | 内容期 |
| 10 | video | 短视频(语音→竖排揭示) | manim-mcp(MIT)/ Remotion(⚠️非OSS,>3人收费) | MCP/CLI skill | isolate/MCP | later |
| 11 | slides(web) | git 内 deck | slidev/agent-slides(MIT) | CLI skill | isolate | later |
| 12 | design/diagram | 架构图/信息图 | excalidraw-mcp(官方,4.6k) | MCP | MCP-per-profile | later |
| 13 | data/notebook | EDA/ASR质量/比价 | datalayer/jupyter-mcp(BSD) | MCP | MCP-per-profile | later |
| 14 | email | 外联/press/回执 | pimalaya/himalaya(4.7k·MIT) | CLI skill | isolate(HOME)/SaaS | later |
| 15 | **CN 社媒发布** | 小红书/抖音/视频号发文 | xpzouying/xiaohongshu-mcp(14k,cookie) | MCP **+ HITL 门** | SaaS-account | later·**人工门** |
| — | **GitHub CLI** ✅ | repo/PR/CI 操作 | gh | CLI+shim | **share**(GH_CONFIG_DIR 固定,一账号全角色) | now |

**先加这 3–5 个(杠杆÷成本)**:① **office-doc skills**(零基建,解锁 deck/财务/spec)② **Mongolian MCP(自建)**= 唯一护城河、无 OSS、服务端竖排在此(非扩散模型)③ **web-search/fetch MCP**(常规检索别动重型 deep-research)④ **Codex**(真上并发 worktree 才加)⑤ image-gen API(内容生产启动时)。其余按"任务拉动"再加,别提前堆。

## 5. WORKMODE 切分(手的状态定位符:隔离 vs 共享)
| 模式 | 何时用 | 杠杆 | 例 |
|---|---|---|---|
| **isolate**(per-profile) | 手有专属 config-dir 变量 + 各角色要不同配置/历史/凭证 | shim 把变量指 `$HERMES_HOME/<hand>` | CC=`CLAUDE_CONFIG_DIR`、Codex=`CODEX_HOME`、video/slides/email=HOME |
| **share**(一身份全角色) | 手是单一账号、跨角色共用同一身份 | 变量钉**固定**共享路径 | GitHub CLI=`GH_CONFIG_DIR`(一次登录全角色用) |
| **MCP-per-profile** | 非 CLI 手(MCP server) | profile 的 `config.yaml mcp_servers:`(无需 shim) | playwright、lark、Mongolian-MCP、excalidraw、jupyter |
| **SaaS-account-as-config** | 云手(状态在账号,本地无文件) | per-profile env 选用哪份凭证/账号 | image-gen API、Exa、CN 社媒 cookie |
> 共同点:`$HERMES_HOME` 在 terminal 子进程已 per-profile(Hermes 注入)→ 三杠杆派生路径自动按角色分叉。glue 只是"把变量指过去"。
> 凭证**共享 vs 独立是选择**:共享=凭证文件软链到一份(CC 现在的做法,一次登录全角色);独立=放真文件(各角色各账号)。

## 6. GAP → 自建清单(无好 OSS,这是差异化所在)
1. **mongolist `encoding-review` skill + Mongolian MCP**(护城河):Unicode 整形/FVS/MVS 校验 + mongol_code/HarfBuzz/HuffmanTranslit 往返黄金集 + r12a 校验 + 服务端竖排;编码回归 block merge。
2. **social-media-cn skills**(小红书/抖音/视频号/公众号):从 `agency-agents-zh` 的中国市场人设起底稿(persona+playbook,非成品 skill)。
3. **devops deploy-`<platform>` skill**:按 monge-ai 实际平台(HF/Modal/Fly/Docker)写,GitHub 生命周期已有 skill 覆盖。

## 7. 落地优先级(roadmap)
- **现在**:核心套件 superpowers 装上 CC 手;office-doc skills;web-search/fetch MCP;开建 Mongolian MCP + encoding-review。
- **跑顺后**:business plugins(pm/finance/sales/support/marketing/data)按角色装;coreyhaines31/seo-geo 给 gtm。
- **扩规模**:Codex(并发)、image-gen、CN 社媒(HITL)、video/slides/diagram/jupyter——任务拉动再加。
- **始终**:方法论上 profile、执行上 workspace、编排走 Kanban、经营留人;merge/花钱/对外永久人工门。

## 附:源(权威+活跃)
superpowers · anthropics/{skills,knowledge-work-plugins,claude-plugins-official} · Hermes skills-catalog · coreyhaines31/marketingskills · aaron-he-zhu/seo-geo-claude-skills · agentskills.io · playwright-mcp · lark-openapi-mcp · exa-mcp · openai/codex · suragch/mongol_code+HarfBuzz · manim-mcp · slidev/agent-slides · excalidraw-mcp · jupyter-mcp · xiaohongshu-mcp。(完整 stars/license 见 `team-references.md` + 本次两份调研。)
