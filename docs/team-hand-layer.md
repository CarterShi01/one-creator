# Team 手层 — hand + config(装套件,不手挑 skill)

> 系统的抽象是 **hand + config**。手层落地 = 给每个角色的手配一份 **config = 已打包的插件/套件清单**(行业最佳实践,marketplace 直接整套装),**不是**逐个 skill 去拼。
> 插件内部有哪些 skill 是套件作者的事——我们**照抄整套**。换/配手 = 改 config(插件清单)。
> 经 4 路 OSS 实查(2026-06,见文末)。配套:[`super-team-map.md`](super-team-map.md)(L0–L6)· [`team-references.md`](team-references.md)(出处)· `team/profiles/<role>/`(真相源)· [`external/mcp/`](../external/mcp/README.md)·[`external/cli/`](../external/cli/README.md)(手)。

---

## 0. 定调:粒度 = 插件/套件,不是 skill
- **对的问题**:"这个角色的 CC 装哪几个**插件**?" —— 不是"装哪几个 skill"。
- **三种手都一样**:CC 装 CC 插件 marketplace;Codex 装多-harness 套件;MCP 手本身就是套件级(一台 server = 一种能力)。
- **hand + config 的意义**:能力声明在 config(插件清单),手随时可换/可重建;细到 skill 反而破坏这层抽象 + 难维护。

## 1. 取用顺序 + 省 token
**顺序:Hermes 自带(免费)→ 装权威插件套件 → 自建(只在无套件的领域缺口)。**
CC/Codex 是**订阅 flat-cost**,装整套不心疼;省 token 靠两条:**①每角色只装它那一簇插件(别全塞);②跨角色共享同一套件(装一次)。**

## 2. 可直接整套装的套件(marketplace / 插件)— 行业最佳实践,照抄
| 套件 | 装法 | 内含(整套抄) | 多 harness | 给谁 |
|---|---|---|---|---|
| **superpowers** | CC plugin(`/plugin marketplace add obra/superpowers` → install) | 工程方法论全流程:brainstorm→plan→TDD→根因调试→评审→收尾(强制工作流) | CC | 全**工程**手 |
| **wshobson/agents** | CC marketplace(84 插件,装对应**域插件**) | backend / frontend / testing-qa / security / devops / data-ml / git 等域插件(含 agents+skills+commands) | **CC·Codex·Cursor·Gemini·Copilot** | 工程,按域 |
| **anthropics/knowledge-work-plugins** | CC marketplace(装对应**域插件**) | `product-management · finance · sales · customer-support · marketing · design · enterprise-search · small-business(31,founder 基座)` | CC | 业务/产品/设计 |
| **anthropics/skills** | 官方技能(整装) | 文档/产物:`xlsx · pptx · docx · pdf` + `mcp-builder · skill-creator` | CC | **全团队共享** |
| **coreyhaines31/marketingskills** | `npx skillkit install`(整包 47 skill) | CRO/文案/SEO/广告/邮件/增长/漏斗 | CC | 全 **gtm** 共享 |
| **seo-geo-claude-skills** | 整装 | 关键词/SERP/schema/技术 SEO/GEO(20 skill) | CC | seo |
| (Codex 备手) wshobson 同源多 harness;~~oh-my-codex~~ 无 license 仅参考 | — | — | Codex | — |

> 关键:这些都是**装一次即得全套**的成熟件;**别再把它们拆成散 skill 写进 config**。

## 3. Hermes 自带基线(免费,先用,别被套件重复覆盖)
- **Toolsets(原生)**:`terminal · file · code_execution · web · browser · kanban · memory · skills · delegation · todo · image_gen(FAL) · vision · tts · video · messaging · feishu_doc · session_search`。
- **自带 bundled skills(13 个,免费)**:`software-development · autonomous-ai-agents · productivity · creative · research · data-science · mlops · devops · social-media · dogfood · github · kanban-orchestrator · kanban-worker`。
- ⚠️ `hermes-cli` **不是真 toolset**(清理时核对);⚠️ **MCP 不是 toolset**(`config.yaml: mcp_servers` 单独开)。
> 含义:自带是**够用基线**;§2 套件只在"要更专业/更深"时**叠在上面**,不是替换。原生 `image_gen/browser/tts/feishu_doc` 能用就先用(§6)。

## 4. 逐角色 config(hand + 装哪些套件;[DOC]=anthropics 文档技能,全团队共享)

### 4.1 Engineering(9)— 手=CC · config = **superpowers + wshobson 对应域插件**
| 角色 | config(装的套件) | MCP | 自建 |
|---|---|---|---|
| architect | superpowers + wshobson `backend`(架构/契约域) | — | `diagramming`、`write-adr-from-decision`(已自建) |
| dev | superpowers + wshobson `backend` + `git` | — | — |
| frontend | superpowers + wshobson `frontend` | playwright✅ | — |
| qa | superpowers + wshobson `testing-qa` | playwright✅ | `dogfood` |
| security | superpowers + wshobson `security` | gh/GitHub MCP | — |
| code-reviewer | superpowers + wshobson `security`/review 域 | gh/GitHub MCP | — |
| devops | superpowers + wshobson `devops` | gh;部署走 remote-hand 桥 | — |
| data | superpowers + wshobson `data-ml` | (DB-MCP 可选) | — |
| mongolist | superpowers + wshobson `testing-qa`(编码回归=测试门) | **mongolian**⭐·asr-tts·mt-zh-mn | **encoding-review**(无套件) |

### 4.2 Business / Leadership / Ops(7)— 业务手=CC;cto·chief-of-staff=**脑侧(无 CC)**
| 角色 | config | MCP | 备注 |
|---|---|---|---|
| pm | knowledge-work `product-management` + [DOC] | — | 占位 `productivity`→该域插件 |
| finance | knowledge-work `finance` + `small-business` + [DOC](`xlsx` 核心) | — | 融资借 agency-agents 提示 |
| sales | knowledge-work `sales` + [DOC](`pptx`) | — | 对外发送=HITL |
| support | knowledge-work `customer-support` | lark✅ | 意图分类/回复草稿在该插件内 |
| researcher | **deep-research**(本地已装)+ knowledge-work `enterprise-search` | — | 占位 `research`→deep-research |
| **cto** | 脑侧:`kanban`+`memory` + 自带 `kanban-orchestrator` | — | orchestrator-worker 教义;无 CC |
| **chief-of-staff** | 脑侧:`kanban`+`memory` + 状态汇总 | lark✅ | 无 CC |

> deep-research 这一份**共享**给 pm/finance/sales/researcher,别每角色复制。

### 4.3 GTM / Marketing / Design(7)— 手=CC · config 多为**共享套件**
| 角色 | config | MCP | 自建(CN/蒙文) |
|---|---|---|---|
| market-researcher | **marketingskills**(共享)+ deep-research | web | mongolian-elderly-personas |
| content-writer | **marketingskills** + knowledge-work `marketing`(brand-voice 锁嗓音) | image-gen | **traditional-mongolian-copy** |
| seo | **seo-geo-claude-skills** + marketingskills | (DataForSEO 可选) | **aso-cn-appstores** |
| social-media | 自带 `social-media` + marketingskills | **cookie/playwright 发布手** + wechat-mp/xiaohongshu/douyin | **social-media-cn** |
| growth | **marketingskills**(复用,不另装) | posthog(有用户后) | — |
| marketing-lead | **marketingskills** + knowledge-work `marketing` | — | 拥有 `product-marketing.md`,他角色读 |
| designer | knowledge-work `design` + anthropics `frontend-design`/`canvas-design` | **Excalidraw MCP** + image-gen | `diagramming`·**vertical-mongolian-typography** |

> marketingskills 47-skill 库**装一次**,content/seo/growth/marketing-lead/market-researcher 共享。CN 平台无开放发布 API → social-media 的 **cookie 发布手是 GTM 承重墙**(见 `remote-hand-bridge.md`)。

## 5. 自建缺口(无现成套件 → 必自造;用 `skill-creator`/`writing-skills` 写成 SKILL.md)
encoding-review(mongolist·护城河)· social-media-cn(GTM 承重)· aso-cn-appstores(中国安卓商店,西方 SEO 套件零覆盖)· traditional-mongolian-copy · vertical-mongolian-typography · mongolian-elderly-personas · diagramming(architect/designer)· dogfood(qa)。
> 这 8 个是 **CN/蒙文领域 OSS 全无**的,才需要细到 skill 自建;其余一律装套件。优先 encoding-review + social-media-cn。

## 6. 原生 vs MCP(别重复造手)
Hermes 原生有 `image_gen(FAL)/browser/tts/feishu_doc/vision` → **脑侧任务能用原生就用(免费)**;**要特定实现/手侧独立/持登录态**才上 `external/mcp` 版本(祝福图要 ComfyUI+FLUX→image-gen MCP;带登录态浏览器→playwright/cookie;飞书用户身份→lark MCP)。**原生免费先用,MCP 是升级件。**

## 7. config 怎么落地(机制 → 改 install-team.sh)
- 每 profile 的 CC = 独立 `CLAUDE_CONFIG_DIR`。装 config = 在该目录跑 **Claude Code 的 plugin/marketplace**(`/plugin marketplace add <repo>` + `/plugin install <plugin>@<marketplace>`);Codex 用其多-harness 套件同理。
- **`install-team.sh` 升级**:从"裁剪 skills/ 目录"改为"按 agent-card 声明的**插件清单**给每个 profile 装插件"。
- **agent-card 里记的是插件清单**(如 `superpowers`、`wshobson/backend`、`knowledge-work/finance`),**不是散 skill**——这才贴 hand+config 抽象。
- 共享套件([DOC]/marketingskills/deep-research)装在能复用的层级,多角色引用,不每角色复制。

---

## 源(2026-06 实查)
[superpowers](https://github.com/obra/superpowers) · [wshobson/agents](https://github.com/wshobson/agents)(marketplace,多 harness)· [knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) · [anthropics/skills](https://github.com/anthropics/skills) · [marketingskills](https://github.com/coreyhaines31/marketingskills) · [seo-geo-claude-skills](https://github.com/aaron-he-zhu/seo-geo-claude-skills) · [agency-agents-zh](https://github.com/jnMetaCode/agency-agents-zh)(CN 人设,蒸馏自建用)· Hermes 自带 [skills-catalog](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/skills-catalog.md)/[tools-reference](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/tools-reference.md)。
