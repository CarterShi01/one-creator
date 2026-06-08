# Team 手层细化 — 角色 → 任务 → 手 → 开源配置(落地版)

> 把 23 角色的**手(hand)层**从"单薄"做实:每个角色**要做什么 → 需要哪种手(skill 方法 / MCP 工具 / A2A 声明)→ 具体哪个开源插件或 skill 集 → 还差什么得自建**。
> 经 4 路开源深挖(2026-06,见文末源)。配套:[`super-team-map.md`](super-team-map.md)(L0–L6 全景)· [`team-references.md`](team-references.md)(OSS 出处)· `team/profiles/<role>/`(真相源)· [`external/mcp/`](../external/mcp/README.md) / [`external/cli/`](../external/cli/README.md)(手)。
> 维护:角色 config 改在 `team/profiles/<role>/`;本文是手层的**设计与映射**说明。

---

## 0. 怎么读(推导链 + 三个概念别混)
**推导链(每个角色都走一遍)**:`角色 → 要做的事 → 需要的手 → 具体开源配置 → 自建缺口`。
**三层正交(手有三种形态):**
- **skill** = 脑/手的**方法**(一篇 SKILL.md 流程,装进 profile,brain 用自己 toolset 执行)——"它会怎么做一件事"。
- **MCP** = **工具端点 / 外部手**(跑着的服务,agent 调它拿到自己做不了的能力:浏览器/飞书/蒙文整形)——"它能调用的一只手"。配在 `config.yaml: mcp_servers`,**不是 toolset、非自带**。
- **A2A** = agent 间的**能力声明 / 交接**(每个 `agent-card.json` 就是 A2A AgentCard,`x-oc` 段带 role/toolsets/mcp/hand,cto 据此路由)。⚠️ Hermes 暂无 live A2A 传输(upstream #514)→ 现在只用 AgentCard **schema** 当清单,实际命令链走 **Kanban**。

## 1. 切分原则(省 token + 合适粒度)
CC / Codex 是**订阅(flat-cost)**,所以约束**不是单次 token 费**,而是:
1. **别给每只手塞无关 skill** —— 每次调起都把无关 skill 灌进上下文 = 更慢、更贵、更不专注。**每角色只装它那一簇。**
2. **跨角色复用,别每角色复制** —— 文档技能、deep-research、营销库等**装一次,共享**(§3)。
3. **取用顺序:Hermes 自带(免费)→ 权威 OSS(superpowers/anthropics/kw/mkt)→ 自建(领域缺口)。** 自带够用就别叠 OSS;OSS 有就别自建。

`install-team.sh` 已支持按 `agent-card.skills` **裁剪**每个 profile 的 skill 集 —— 粒度就落在"每张 agent-card 声明哪几个"。

## 2. Hermes 自带基线(每个角色免费,别重复加)
### 2.1 Toolsets(原生;profile 的 `config.overrides.yaml: toolsets:` 里开)
| toolset | 给 profile 的能力 |
|---|---|
| `terminal` | 跑 shell(local/docker/ssh);FS 跨调用持久 |
| `file` | 读/写/搜/模糊补丁 文本文件 |
| `code_execution` | 跑 Python 脚本(可编程调 Hermes 工具) |
| `web` | 联网搜索 + 抽 URL/PDF 成 markdown |
| `browser` | **原生浏览器自动化**(开页/点/填/截图) |
| `kanban` | 多 agent 任务板(orchestrator/worker 生命周期) |
| `memory` | 跨会话持久记忆 |
| `skills` / `delegation` / `todo` | 建管 SKILL.md / 派隔离子 agent / 会话内待办 |
| `image_gen` / `vision` / `tts` / `video` | **原生**文生图(FAL)/ 看图 / 语音合成 / 视频 |
| `messaging` / `feishu_doc` / `session_search` | 发平台消息(Discord/飞书)/ 飞书文档 / 历史会话检索 |

> ⚠️ **`hermes-cli` 不是真 toolset**(是 CLI 本身)——各 profile 把它列在 toolsets 第一位是团队约定/可能 no-op,**清理时核对**。
> ⚠️ **MCP 不是 toolset**:每台 MCP 在 `config.yaml: mcp_servers` 单独开,以 `mcp_*` 露出,**非"免费给每个角色"**。

### 2.2 自带 bundled skills(13/16 声明项本就是原生,免费)
`software-development · autonomous-ai-agents · productivity · creative · research · data-science · mlops · devops · social-media · dogfood · github · kanban-orchestrator · kanban-worker`(`kanban-*` 在 `devops` 类下)——**全部 Hermes 自带,装即有,`hermes update` 同步且尊重本地改**。
**只有 3 个非原生**:`writing-plans`(本地已自建 `team/skills/writing-plans.md`)· `write-adr-from-decision`(本地已自建)· **`diagramming`(真缺口,见 §5)**。
> 含义:自带 skill 是**够用基线**;下面 §3/§4 的 OSS 只在"要更深/更专业"处**叠**,不是替换。

## 3. 全团队共享层(装一次,跨角色复用 → 省 token 的关键)
| 标签 | 来源 | 内容 | 谁用 |
|---|---|---|---|
| **[DOC]** | [anthropics/skills](https://github.com/anthropics/skills) | `xlsx · pptx · docx · pdf`(产物输出)+ `mcp-builder` · `skill-creator` | **全团队**(装全局 one-creator 声明层,非每角色) |
| **[SP]** | [obra/superpowers](https://github.com/obra/superpowers) | 工程方法论核心套件(见下) | 全**工程**手 |
| **[DR]** | 本地 `deep-research`(已装)+ [Weizhena/Deep-Research-skills](https://github.com/Weizhena/Deep-Research-skills) | 多源检索+核验+引用综合(后者带 HITL 大纲审批) | pm/finance/sales/market-researcher/**researcher** 共享 |
| **[MKT]** | [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) | 47 skills:CRO/文案/SEO/广告/邮件/增长/漏斗 | 全 **gtm**(content/seo/growth/marketing-lead)共享 |
| **[KW:x]** | [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) | 17 插件,按域:`product-management/finance/sales/customer-support/marketing/design/enterprise-search/small-business(31,founder 基座)` | 对应业务角色 |

**[SP] 工程核心套件(每个工程手都装,保持小)**:`brainstorming · writing-plans · test-driven-development · systematic-debugging · verification-before-completion · requesting/receiving-code-review · using-git-worktrees`。
> 核心经验:superpowers 是**流程库**不是知识库——把"头脑风暴→计划→TDD→根因调试→评审→收尾分支"做成**强制自动激活的工作流**,让任何手(CC/Codex)同一套纪律。`verification-before-completion` 正好把你"如实报失败"钉在流程上。
> `executing-plans · dispatching-parallel-agents · subagent-driven-development` 只给**编排型**(architect/dev),不是每个手都装。

## 4. 逐角色手层(23 角色;[标签]见 §3,"自带"= §2.2 免费基线)

### 4.1 Engineering(9)— 手=CC;基线=`software-development`(自带)+ [SP] 核心套件
| 角色 | 任务 | OSS 加深(`source/skill — 干啥`) | MCP | 自建 |
|---|---|---|---|---|
| architect | 选型/契约/路线/评审 | [SP] + `wshobson/api-design-principles`(REST/GraphQL 契约)· `wshobson/architecture-patterns`(Clean/Hexagonal/DDD)· [SP]`executing-plans`+`dispatching-parallel-agents`(驱动他手) | — | `diagramming`、`write-adr-from-decision`(已自建) |
| dev | 后端实现/委派 CC·Codex/draft PR | [SP] + [SP]`subagent-driven-development`+`dispatching-parallel-agents`(=委派机制)· `wshobson/fastapi-templates`或`nodejs-backend-patterns`(按栈)· `wshobson/git-advanced-workflows` | — | — |
| frontend | 小程序/H5/录音分享/竖排图展示 | `anthropics/frontend-design` · `anthropics/webapp-testing`(自验)· `wshobson/tailwind-design-system`或`react-state-management`(按栈) | **playwright**✅ | 小程序无 OSS skill,靠通用 |
| qa | 审 PR build/健康/正确性/如实报失败 | [SP](尤 `verification-before-completion`)· `wshobson/e2e-testing-patterns` · `anthropics/webapp-testing` | **playwright**✅ | `dogfood`(自带类目薄,补 checklist) |
| security | secret/OWASP/CVE 审,Critical block | [SP] + `wshobson/sast-configuration`(静析/秘钥/CVE)· `wshobson/stride-analysis-patterns`+`threat-mitigation-mapping` | `gh`/GitHub MCP(=`github`) | — |
| code-reviewer | 独立评审(不评自己) | [SP] + `wshobson/code-review-excellence`(分级 severity) | `gh`/GitHub MCP | — |
| devops | 部署/监控/通知/回滚 | `wshobson/deployment-pipeline-design`(带审批门=贴 L6 棘轮)· `github-actions-templates` · `secrets-management` | `gh`;部署目标走 remote-hand 桥 | — |
| data | 纠错语料/质量评估/微调 | `wshobson/data-quality-frameworks`(语料质量)· `ml-pipeline-workflow`(MLOps/后续微调) | (查语料库可加 DB-MCP) | — |
| mongolist | 传统蒙文整形/FVS-MVS/Menksoft;编码回归 block | [SP](`TDD`+`verification`,编码回归=测试门)· `wshobson/python-testing-patterns`(测试套) | **mongolian**⭐ · asr-tts/mt-zh-mn(质检) | **`encoding-review`**(无 OSS,必自建) |

> `github`(security/code-reviewer/devops)**不是 skill,是 `gh`/GitHub MCP 手**(走 workmode 共享身份)。`devops/data-science/mlops` 自带类目较泛 → 用上面 wshobson 具体 skill 加深。

### 4.2 Business / Leadership / Ops(7)— 业务角色手=CC;cto·chief-of-staff=脑侧(无 CC,Hermes toolset)
| 角色 | 任务 | 手 + OSS(`source/skill`)| 共享 | 自建/备注 |
|---|---|---|---|---|
| pm | 需求澄清/优先级/写票 | CC:`KW:product-management`(`write-spec`PRD/`synthesize-research`/`competitive-brief`/`sprint-planning`)+ [DOC]`docx` | [DR] | 占位 `productivity`→实为 product-management 插件 |
| finance | 成本/定价/runway/融资(草稿) | CC:`KW:finance`(`variance-analysis`/`financial-statements`/`reconciliation`)+ `KW:small-business`(`cash-flow-snapshot`/`tax-prep`)+ **[DOC]`xlsx`**(核心产物) | [DR] | 融资借 agency-agents `FP&A`/`Investment Researcher` 提示 |
| sales | 线索/商务方案草稿(对外=人工门) | CC:`KW:sales`(`account-research`/`call-prep`/`draft-outreach`/`forecast`)+ **[DOC]`pptx`**(方案) | [DR] | 对外发送永远 HITL |
| support | 意图分类/回复草稿/升级(老年友好) | CC:`KW:customer-support`(`ticket-triage`=意图分类/`draft-response`=回复草稿/`customer-escalation`/`kb-article`) | — | `lark`✅(工单/通知) |
| researcher | 多源检索+核验+引用综合 | CC:**[DR]** 为主 + `KW:enterprise-search/knowledge-synthesis`(内部源) | — | 占位 `research`→实为 deep-research |
| **cto** | 拆目标→建卡→升级→日报,**不执行** | **脑侧**:`kanban`+`memory` toolset + 自带 `kanban-orchestrator`;按 orchestrator-worker 教义 | — | 借 agency-agents `Agents Orchestrator` 提示 |
| **chief-of-staff** | 汇总状态/容量/阻塞/简报 | **脑侧**:`kanban`+`memory` + 状态汇总 skill | — | 借 agency-agents `Chief of Staff`+`Executive Summary Generator` |

> 粒度:业务角色**整插件装**(`KW:<域>` 的 skill 自动激活,是 Anthropic 成套设计),好过手挑单 skill。`productivity`/`research` 占位 → 映射到**对应域插件** + 共享 [DR],别用字面 `productivity` 插件(它只有 task/memory 管理)。

### 4.3 GTM / Marketing / Design(7)— 手=CC;基线=自带 `creative`/`social-media` + 共享 [MKT]
| 角色 | 任务 | OSS 加深 | MCP | 自建(CN/蒙文缺口) |
|---|---|---|---|---|
| market-researcher | 用户/痛点/竞品/需求信号 | [MKT]`customer-research`+`competitor-profiling`+`marketing-psychology` · `seo/keyword-research`(需求信号) | web/deep-research | **`mongolian-elderly-personas`**(中老年传统蒙文人群,无 OSS) |
| content-writer | 种草/科普/双语(中+蒙)草稿/嗓音 | [MKT]`copywriting`+`social`+`emails` · `KW:marketing`(brand-voice 文件锁嗓音)· `anthropics/brand-guidelines` | **image-gen**(种草图) | **`traditional-mongolian-copy`**(竖排蒙文+双语+长者语气) |
| seo | 关键词/内容结构/ASO | [seo lib](https://github.com/aaron-he-zhu/seo-geo-claude-skills)全套(keyword/serp/schema/技术 SEO/GEO)· [MKT]`programmatic-seo` | (可选 DataForSEO MCP) | **`aso-cn-appstores`**(华为/小米/OPPO/应用宝,无 OSS ASO) |
| social-media | 小红书/抖音/视频号/公众号 种草社区 | 基线自带 `social-media` + [MKT]`social`+`community-marketing` | **必需 cookie/playwright 发布手** + wechat-mp/xiaohongshu/douyin | **`social-media-cn`**(从 agency-agents-zh 的 CN 运营人设蒸馏) |
| growth | 漏斗/裂变/留存/实验 | [MKT]`ab-testing`+`cro`+`onboarding`+`referrals`+`churn-prevention`(**复用 [MKT],不另装**) | **posthog**(有用户后) | — |
| marketing-lead | 品牌定位/策略/渠道统筹 | [MKT]`marketing-plan`+`product-marketing`(嗓音真相源文件)+`launch`+`pricing` · `KW:marketing` | — | 拥有 `product-marketing.md`,其他 gtm 读它 |
| designer | UX/UI 老年友好/大字/语音优先/竖排排版 | `KW:design`(`/critique`·`/design-system`·`/accessibility`=WCAG 贴老年友好)· `anthropics/frontend-design`+`canvas-design`+`theme-factory` | **Excalidraw MCP**(线框,[excalidraw-mcp](https://github.com/excalidraw/excalidraw-mcp))· image-gen · (Figma) | `diagramming` · **`vertical-mongolian-typography`** |

> CN 平台**无开放发布 API** → social-media 的 **cookie/playwright 发布手是 GTM 动线的承重墙**(见 `remote-hand-bridge.md` 的登录态机器)。[MKT] 47-skill 库**装一次**,seo/growth/marketing-lead/content-writer 共享,别每角色重声明。

## 5. 自建缺口清单(OSS 全无 → 必须自造;用 [DOC]`skill-creator` / [SP]`writing-skills` 写成 SKILL.md)
| skill | 角色 | 为什么没有 OSS |
|---|---|---|
| **encoding-review** | mongolist | 传统蒙文 Unicode 整形/FVS-MVS 黄金集回归,领域唯一 |
| **traditional-mongolian-copy** | content-writer | 竖排蒙文 + 中蒙双语 + 长者语气,无 script-aware OSS |
| **vertical-mongolian-typography** | designer | 竖排蒙文 + 大字/老年无障碍排版规范 |
| **mongolian-elderly-personas** | market-researcher | 内蒙中老年传统蒙文人群画像/痛点 taxonomy |
| **aso-cn-appstores** | seo | 中国安卓商店 ASO,西方 SEO 库零覆盖 |
| **social-media-cn** | social-media | 小红书/抖音/公众号/视频号 平台 playbook(蒸馏 agency-agents-zh 人设) |
| **diagramming** | architect/designer | 非原生、无干净 OSS;包 Mermaid/Excalidraw 成 SKILL.md |
| **dogfood** | qa | 自带类目薄,补一份 dogfood checklist |

## 6. 原生 vs MCP(别重复造手)
Hermes **原生**就有 `image_gen`(FAL)/`browser`/`tts`/`feishu_doc`/`vision`。所以:
- **脑侧任务**能用原生就用原生(免费):飞书文档→`feishu_doc`、快速文生图→`image_gen`、看图→`vision`。
- **要特定实现 / 手侧独立 / 持登录态**才上 `external/mcp` 的版本:祝福图要 **ComfyUI+FLUX**(可控/可商用)→ `image-gen` MCP;**带登录态的浏览器**(发小红书)→ playwright/cookie 手;**飞书用户身份**(OAuth 持久)→ `lark` MCP(已接,比原生 feishu 多用户身份)。
- 一句话:**原生免费先用;`external/mcp` 是"换更专业实现 / 跨机持登录态"时的升级件。**

## 7. 落地动作(改 `team/profiles/<role>/` 后跑 `install-team.sh`)
1. **清理**:核对各 profile `toolsets` 里的 `hermes-cli`(非真 toolset);确认自带 13 skill 不重复 OSS。
2. **装共享层(一次)**:[DOC] 文档技能 + `mcp-builder` 进 one-creator 全局声明;[SP] 工程套件、[MKT] 营销库、[DR] 各装一份共享。
3. **按 §4 写回 agent-card.skills**:把占位(`productivity`/`research`/`creative` 等)换成真实 OSS skill 名或域插件,`install-team.sh` 据此裁剪。
4. **开自建 8 件**(§5):优先 `encoding-review`(护城河)+ `social-media-cn`(GTM 承重)。
5. **接手**:mongolian/asr-tts/mt-zh-mn(现在)→ cookie 发布手 + posthog(GTM/有用户)→ 见 `external/mcp` roadmap。

---

## 源(2026-06 实查)
[obra/superpowers](https://github.com/obra/superpowers) · [wshobson/agents](https://github.com/wshobson/agents) · [VoltAgent/awesome-claude-code-subagents](https://github.com/VoltAgent/awesome-claude-code-subagents) · [anthropics/skills](https://github.com/anthropics/skills) · [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) · [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) · [aaron-he-zhu/seo-geo-claude-skills](https://github.com/aaron-he-zhu/seo-geo-claude-skills) · [msitarzewski/agency-agents](https://github.com/msitarzewski/agency-agents) · [jnMetaCode/agency-agents-zh](https://github.com/jnMetaCode/agency-agents-zh) · [Weizhena/Deep-Research-skills](https://github.com/Weizhena/Deep-Research-skills) · Hermes 自带 [skills-catalog](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/skills-catalog.md) / [tools-reference](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/tools-reference.md)。
