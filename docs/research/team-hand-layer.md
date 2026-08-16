> ⚠️ **历史调研档（去锚定、无权威）。** 旧 Team installer 的 hand/config 调研；系统现状以 `docs/design/` 为准。

> ⚠️ **已退役参考。** 插件候选调研仍可查阅，但本文的 Team profile 路径与安装动作已经失效。
> 当前 Hand 能力由 Agent Profile 编译为 release，再由 Distribution 的 target adapter 安装；参见
> [`agent-interface-release-lifecycle.md`](../design/agent-interface-release-lifecycle.md)。

# Team 手层 — hand + config(逐域已验证的最佳实践套件,带出处)

> 系统抽象 = **hand + config**。手层落地 = 给每个角色的手配 **config = 已打包的插件/marketplace 套件**(行业最佳实践整套装),**不逐个 skill 拼**。插件内部的 skill 是套件作者的事——我们照抄整套,换/配手 = 改插件清单。
> 本版每个功能域都**对比候选 + 标权威 + 给出处**(4 路 OSS 实查,2026-06)。配套:[`super-team-map.md`](super-team-map.md)·[`team-references.md`](team-references.md)·`team/profiles/<role>/`·[`external/mcp/`](../external/mcp/README.md)。

---

## 0. 定调:粒度 = 插件,优先级 = 官方一方 > 社区头部 > 自建
- **对的问题**:"这个角色的 CC 装哪几个**插件**",不是哪几个 skill。
- **取用顺序**:Hermes 自带(免费,§3)→ **Anthropic 官方一方插件**(最高权威)→ **社区头部套件**(wshobson/marketingskills 等,有 license + 维护 + 多 harness)→ **自建**(只在零 OSS 的领域缺口,§6)。
- **省 token**:CC/Codex 订阅 flat-cost,装整套不心疼;靠 ①每角色只装它那簇 ②跨角色共享同一套件。

## 1. 安装机制(config 怎么落到手上 —— 三个目标互不通用)
**CC 插件**(每 profile 的 `CLAUDE_CONFIG_DIR`):
- 交互:`/plugin marketplace add <owner/repo>` → `/plugin install <name>@<marketplace>`。
- **headless**:`claude plugin install <name>@<mkt> --scope user|project|local`。
- **声明式(可复现,推荐 baked 进 profile)**:`settings.json` 里 `enabledPlugins: {"name@mkt": true}` + `extraKnownMarketplaces`。
- **每 CLAUDE_CONFIG_DIR 隔离**插件/凭证/agents/hooks —— *设计如此,但有未修 bug* [anthropics/claude-code#15071](https://github.com/anthropics/claude-code/issues/15071)(plugins/marketplaces 缓存仍漏到 `~/.claude`);依赖前在装的版本上验证。
- **插件 = 整套 bundle**:skills + slash-commands + subagents + MCP + hooks + LSP → 装一个 = 得全套。
- **官方 marketplace `claude-plugins-official`**:CC 启动即自动可用(无需 add);含 `code-review`/`commit-commands`/`security-guidance`/`pr-review-toolkit`/`frontend-design`/LSP/外部集成(github/notion/slack/figma/sentry…)。⚠️ **superpowers 与 knowledge-work-plugins 都不在官方目录里**,各走自有 marketplace。

**Codex skill**(若用 Codex 手):格式不同(`.agents/skills` + `SKILL.md` 按 agentskills.io + `AGENTS.md`),**不能直接吃 CC 插件**;"多 harness"(wshobson)= 同源**各自生成**产物,不是同一份文件复用。

**Hermes profile skill**(脑侧):装在 `~/.hermes/skills`,与 CC 插件**是两个安装目标**——装 CC 插件不会给脑加 skill,反之亦然。

> 结论:一个角色可能要**分别**装 CC 插件 + (可选)Codex skill + (脑侧角色)Hermes skill。`install-team.sh` 据 `team/plugins.yaml`,用官方 `claude plugin` CLI 装进各 profile 的 `CLAUDE_CONFIG_DIR`(角色元数据/division 取自 `roster.yaml`)。

## 2. Hermes 自带基线(免费,先用)
- **Toolsets(原生)**:`terminal·file·code_execution·web·browser·kanban·memory·skills·delegation·todo·image_gen(FAL)·vision·tts·video·messaging·feishu_doc·session_search`。⚠️ `hermes-cli` 非真 toolset;⚠️ MCP 非 toolset(`config.yaml: mcp_servers` 单开)。
- **自带 bundled skills(13,免费)**:`software-development·autonomous-ai-agents·productivity·creative·research·data-science·mlops·devops·social-media·dogfood·github·kanban-orchestrator·kanban-worker`。
> 自带是**够用基线**;下面套件只在"要更专业"处叠。原生 `image_gen/browser/tts/feishu_doc` 能用先用(§5)。

## 3. 逐域最佳实践全景(★验证版 · 安装目标 + 权威 + 出处)

### 3.1 Engineering
| 功能域 | 角色 | 最佳套件(安装目标) | 为什么最佳(权威信号) | 出处 |
|---|---|---|---|---|
| 工程方法论 | 全工程 | **superpowers**(`obra/superpowers-marketplace`) | ~215k★ MIT,Jesse Vincent,v5.1(2026-05);brainstorm→plan→TDD→根因→两段评审 强制流程;真多 harness | [superpowers](https://github.com/obra/superpowers) |
| 代码评审 | code-reviewer | **官方 `code-review` + `pr-review-toolkit`**(claude-plugins-official) | **一方 Anthropic**=最高权威;多 agent PR 评审 | [claude-plugins-official](https://github.com/anthropics/claude-plugins-official) |
| Git 工作流 | dev/全工程 | **官方 `commit-commands`** | 一方 Anthropic | 同上 |
| 安全(SAST/CVE/secret) | security | **Semgrep 插件**(真扫描,官方 marketplace)**+ 官方 `security-guidance`**(补充,非 SAST) | Semgrep=真 SAST/SCA/secret 引擎,厂商维护;security-guidance 默认启用但只是 LLM 审 | [semgrep](https://github.com/semgrep/mcp-marketplace) |
| 前端(通用 web) | frontend | **官方 `frontend-design`** | 一方 Anthropic,生产级 UI | [claude-plugins-official](https://github.com/anthropics/claude-plugins-official) |
| 后端/API/架构 | architect/dev | **wshobson** `backend-development`+`api-scaffolding` | 无一方;wshobson 36.5k★ MIT 多 harness,域权威 | [wshobson/agents](https://github.com/wshobson/agents) |
| 测试/QA/e2e | qa | **wshobson** `qa-orchestra` | 无一方;10-agent + Chrome-MCP 实时 e2e | [wshobson/agents](https://github.com/wshobson/agents) |
| DevOps/CI/IaC | devops | **wshobson** `cicd-automation`+`kubernetes-operations`(锁定单厂商时用官方 `terraform`/`aws-*` 厂商插件) | wshobson 一站覆盖;厂商插件更专 | [wshobson](https://github.com/wshobson/agents)·[official vendor](https://github.com/anthropics/claude-plugins-official) |
| 数据/ML/MLOps | data | **wshobson** `machine-learning-ops`+`data-engineering` | 唯一成套 ETL+训练+MLOps | [wshobson/agents](https://github.com/wshobson/agents) |
| 前端(微信小程序/H5) | frontend | ⚠️**自建**(无权威插件) | 仅 whinc `miniprogram-ci`(窄/低权威/查 license) | §6 |
| 蒙文编码回归 | mongolist | ⚠️**自建 `encoding-review`** | 领域唯一,零 OSS | §6 |

> 修正:工程**不是 wshobson 一把梭**——代码评审/git/前端/安全用**官方一方 / Semgrep**(权威更高),wshobson 只用在后端/测试/devops/数据(官方无一方处)。

### 3.2 Business / Leadership / Ops
| 功能域 | 角色 | 最佳套件 | 为什么最佳 | 出处 |
|---|---|---|---|---|
| 产品管理 | pm | **kw `product-management`**(`anthropics/knowledge-work-plugins`) | 官方 Anthropic,Apache-2.0,~19.7k★;`/write-spec` PRD/路线图/研究综合 | [knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) |
| 财务(close/会计) | finance | **kw `finance`** | 官方;variance/对账/月结 | 同上 |
| 财务(runway/定价·founder) | finance | **kw `small-business`**(cash-flow/margin/price) | 官方;solo 前瞻(`finance` 偏 close,不覆盖 FP&A) | [small-business](https://github.com/anthropics/knowledge-work-plugins/tree/main/small-business) |
| 销售/BD | sales | **kw `sales`** | 官方;含 CRM 连接器(HubSpot/Close) | 同上 |
| 客服 | support | **kw `customer-support`** | 官方;triage/草稿回复/KB | 同上 |
| 深度研究 | researcher(+共享) | **本地 `deep-research`**(已装)为主;升级=**199-biotechnologies/claude-deep-research-skill** | 已装零成本;199-bio 带来源可信度评分+校验 | [199-bio](https://github.com/199-biotechnologies/claude-deep-research-skill) |
| 文档/产物输出 | **全团队** | **anthropics/skills `document-skills`**(docx/pptx/xlsx/pdf) | de-facto——驱动 Claude 原生文件功能;~148k★。⚠️ **source-available 非开源**(仅文档技能),内部用 OK,分发前看条款 | [anthropics/skills](https://github.com/anthropics/skills) |
| founder 一体化 | finance/sales/support 兜底 | **kw `small-business`**(15 skill+15 workflow,带 router) | 官方;solo/SMB 量身,一装覆盖财/销/客/合同/税 | [small-business](https://github.com/anthropics/knowledge-work-plugins/tree/main/small-business) |
| 编排/状态(脑侧) | cto/chief-of-staff | Hermes `kanban`+`memory` + 自带 `kanban-orchestrator`;借 agency-agents `Agents Orchestrator`/`Chief of Staff` 提示 | 脑侧无 CC;orchestrator-worker 教义 | [agency-agents](https://github.com/msitarzewski/agency-agents) |

### 3.3 GTM / Marketing / Design
| 功能域 | 角色 | 最佳套件 | 为什么最佳 | 出处 |
|---|---|---|---|---|
| 营销/文案/内容 | content-writer/marketing-lead | **coreyhaines31/marketingskills**(`npx skillkit install`) | 32.5k★ MIT,Corey Haines(Conversion Factory)权威,v2.3(2026-05),50+ skill | [marketingskills](https://github.com/coreyhaines31/marketingskills) |
| 增长/CRO/漏斗 | growth | **marketingskills**(同库 cro/ab-testing/onboarding/churn/referrals) | 同上;CRO 是其本行 | 同上 |
| SEO/GEO | seo | **aaron-he-zhu/seo-geo-claude-skills** | 2.1k★ Apache-2.0,v9.9(2026-06),CORE-EEAT+CITE+GEO 全覆盖 | [seo-geo](https://github.com/aaron-he-zhu/seo-geo-claude-skills) |
| ASO(通用) | seo | **eronred/aso-skills** | 1.5k★ MIT,40+ skill(含 android-aso/关键词/截图/本地化) | [aso-skills](https://github.com/eronred/aso-skills) |
| 设计/UX/无障碍 | designer | **kw `design`**(`/accessibility` WCAG2.1AA) | 官方;老年低视力关键;含 Figma MCP | [kw design](https://github.com/anthropics/knowledge-work-plugins/tree/main/design) |
| 品牌嗓音 | content/marketing-lead | **kw `partner-built/brand-voice`** | 官方;`brand-voice-enforcement` 读 `.claude/brand-voice-guidelines.md` | [brand-voice](https://github.com/anthropics/knowledge-work-plugins/tree/main/partner-built/brand-voice) |
| 社媒(西方) | social-media | **marketingskills `social`** | 同 marketingskills 权威 | [marketingskills](https://github.com/coreyhaines31/marketingskills) |
| 社媒 CN(小红书 读/析) | social-media | **lucasygu/redbook**(327★ MIT,接 xiaohongshu-mcp) | 唯一活跃 XHS skill;⚠️ 发布 captcha 不稳→只当读析 | [redbook](https://github.com/lucasygu/redbook) |
| CN 运营人设(参考) | social-media/market-researcher | **jnMetaCode/agency-agents-zh**(14.3k★ MIT,**改用非装**) | 50 CN agent(小红书/抖音/公众号/视频号)提示,蒸馏进自建 | [agency-agents-zh](https://github.com/jnMetaCode/agency-agents-zh) |
| ASO 中国安卓商店 | seo | ⚠️**自建**(定论,零 OSS) | 华为/小米/OPPO/vivo/应用宝 算法各异,无任何插件 | §6 |
| CN 跨平台发布(小红书+抖音+公众号) | social-media | ⚠️**自建 + cookie 手**(定论) | 无成套;单平台工具脆弱;无开放发布 API | §6 |
| 竖排传统蒙文排版 | designer/content | ⚠️**自建**(定论) | 无任何插件;靠字体/CSS 工程 + WCAG 审 | §6 |

> 避雷:`waynefu2020/xhs-studio`(5★ 无 license,弃)· `pmprompt` PM 插件(41★ 单人,仅模板用)· VoltAgent(优质但是 `.md` 文件库,**非一键 marketplace**,只作 copy-from 参考)。

## 4. 逐角色 config(装哪几个插件 = §3 的落地;[DOC]=anthropics document-skills,全团队共享)
**Engineering(手=CC)**:全员 `superpowers`(方法论)+ [DOC] ·
architect/dev `wshobson:backend`(dev 加 `commit-commands`)· frontend 官方 `frontend-design`(+自建小程序)· qa `wshobson:qa-orchestra`+playwright · security `Semgrep`+官方`security-guidance` · code-reviewer 官方 `code-review`+`pr-review-toolkit` · devops `wshobson:cicd`+`k8s` · data `wshobson:ml-ops`+`data-eng` · mongolist 自建 `encoding-review`+mongolian MCP。
**Business(手=CC;cto/chief-of-staff 脑侧无 CC)**:pm `kw:product-management`+[DOC] · finance `kw:finance`+`kw:small-business`+[DOC:xlsx] · sales `kw:sales`+[DOC:pptx] · support `kw:customer-support`+lark · researcher 本地 `deep-research`(共享给 pm/finance/sales)。
**GTM/Design(手=CC)**:content-writer `marketingskills`+`kw:brand-voice`+image-gen+自建`蒙文文案` · seo `seo-geo`+`aso-skills`+自建`CN-ASO` · social-media `marketingskills:social`+`redbook`+cookie 发布手+自建`social-cn` · growth `marketingskills`(复用)+posthog · marketing-lead `marketingskills`+`kw:marketing` · designer `kw:design`+官方`frontend-design`+Excalidraw MCP+自建`竖排蒙文排版` · market-researcher `marketingskills`+deep-research+自建`蒙文长者画像`。
> 共享装一次:[DOC] / marketingskills(47) / deep-research —— 多角色引用,别每角色复制。

## 5. 原生 vs MCP(别重复造手)
Hermes 原生有 `image_gen(FAL)/browser/tts/feishu_doc/vision` → 脑侧任务用原生(免费);**要特定实现/手侧独立/持登录态**才上 `external/mcp`(祝福图 ComfyUI+FLUX→image-gen;带登录态浏览器→playwright/cookie;飞书用户身份→lark)。

## 6. 自建缺口(已确证零 OSS → 必自建;用 `skill-creator`/`writing-skills` 写 SKILL.md)
| skill | 角色 | 定论依据 |
|---|---|---|
| **encoding-review** | mongolist | 传统蒙文 Unicode 整形/FVS-MVS 回归,领域唯一(护城河) |
| **aso-cn-appstores** | seo | 中国安卓商店 ASO,eronred/aso-skills 明确仅 Apple+Google Play,零 CN 覆盖 |
| **social-media-cn(+cookie 发布手)** | social-media | 无 小红书+抖音+公众号 成套;单平台工具脆弱;无开放发布 API(GTM 承重) |
| **vertical-mongolian-typography** | designer/content | 无任何插件处理竖排传统蒙文/长者排版 |
| **traditional-mongolian-copy** | content-writer | 无 script-aware 文案套件 |
| **mongolian-elderly-personas** | market-researcher | 内蒙中老年传统蒙文人群画像,无 OSS |
| **diagramming · dogfood** | architect/designer · qa | 非原生、无干净 OSS;包 Mermaid/Excalidraw、补 dogfood checklist |
> 优先:**encoding-review(护城河)+ social-media-cn(GTM 承重)+ aso-cn(CN 安卓 App 必需)**。

## 7. 落地动作(改 `team/profiles/<role>/` 后跑 `install-team.sh`)
1. **清理**:核对 `toolsets` 里 `hermes-cli`(非真 toolset);自带 13 skill 不与套件重复。
2. **装共享层(一次)**:[DOC] / marketingskills / deep-research / 官方 marketplace(自动可用)。
3. **`plugins.yaml` 记插件清单**(`superpowers`、`wshobson:backend`、`kw:finance`…);**`install-team.sh`** 按清单用官方 `claude plugin marketplace add` + `claude plugin install` 装(**非手写 settings.json**,避静默合并 bug #27247/#17832;注意 #15071 隔离,验证版本)。
4. **Codex 手另装**(`.agents/skills`/`AGENTS.md`,格式不同,别指望复用 CC 插件)。
5. **开自建**(§6):encoding-review → social-media-cn → aso-cn。

---

## 源(2026-06 实查)
官方:[claude-plugins-official](https://github.com/anthropics/claude-plugins-official)·[knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins)·[anthropics/skills](https://github.com/anthropics/skills)·[CC plugins 文档](https://code.claude.com/docs/en/discover-plugins)·[plugins-reference](https://code.claude.com/docs/en/plugins-reference)·[#15071](https://github.com/anthropics/claude-code/issues/15071) · 社区:[superpowers](https://github.com/obra/superpowers)/[marketplace](https://github.com/obra/superpowers-marketplace)·[wshobson/agents](https://github.com/wshobson/agents)·[marketingskills](https://github.com/coreyhaines31/marketingskills)·[seo-geo](https://github.com/aaron-he-zhu/seo-geo-claude-skills)·[eronred/aso-skills](https://github.com/eronred/aso-skills)·[lucasygu/redbook](https://github.com/lucasygu/redbook)·[agency-agents-zh](https://github.com/jnMetaCode/agency-agents-zh)·[199-bio deep-research](https://github.com/199-biotechnologies/claude-deep-research-skill)·[davila7/claude-code-templates](https://github.com/davila7/claude-code-templates)·[semgrep mcp-marketplace](https://github.com/semgrep/mcp-marketplace) · Codex:[skills](https://developers.openai.com/codex/skills)/[AGENTS.md](https://developers.openai.com/codex/guides/agents-md) · Hermes:[skills-catalog](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/skills-catalog.md)/[tools-reference](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/tools-reference.md)。
