> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../design/`](../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 ~75 角色蓝图的真相源已迁 `team/core/roster.yaml`;留深度论证档。

# OC Super-Team 蓝图 —— 一人超级个体的全职能 AI 团队(免费 SOTA 组合)

> 状态:调研稿(2026-06-11)。本文是"一人公司组建 super-team"的可执行蓝图:从一人公司视角推导
> 需要哪些角色,每个角色给 **3 个排序的【免费·不花钱】SOTA 组合**(执行器 hand + 具体 plugin/skill/MCP)。
> 调研方式:20 个方向各派 subagent 深度 web 调研 + 对齐 OC team 组织模型(ADR 0014/0015)。
>
> **本文是项目级决策载体(随 repo 走,不进大脑 MEMORY)。** 大脑只留一行指针。

## 0. 怎么用这份文档

- **真相源仍是 `team/core/roster.yaml`(assignment)+ `team/tools.yaml` + `team/bridge/{engines,plugins}.yaml`(ADR 0016:catalog 已解散)。** 本文是"该往里填什么"的设计依据,不是第二套真相源。
- 每个角色给 ①②③ 三档组合,**默认采用 ①**;②③ 是降级/场景化备选。
- "需新增目录条目" = 该 marketplace/MCP 当前不在 catalog,落地时要先加 catalog 再在 roster 引用。
- **plugin slug 以装时 `/plugin` 列表为准**(本文为调研推断,可能需校正);per-profile 插件隔离有未修 bug `anthropics/claude-code#15071`,依赖前在装的版本验证。
- 落地遵守 OC 铁律:编排归 Hermes;外手=异步 pull+report;board 唯一写者;7 硬门(merge/push/删/花钱/对外/改凭证/法务)永远人工;改 vendor 类代码注释用英文。

---

## 1. 五条贯穿全局的判断(先读这个)

1. **执行器几乎统一 = `claude-code`**(active)。能力差异全在 `plugins / skills / mcp` 三件,吻合 ADR 0014 profile-unit(技能整包物化到一张椅子)。codex 仅作二供;媒体/数据/审核类能力大量落在 **tool(本地 CLI / 自托管 MCP)**,而非 CC 插件。

2. **三个"通用底座"应进 `defaults` 共享**:
   - **Serena MCP**(`oraios/serena`,MIT,LSP 符号级语义检索,30+ 语言)= 所有工程手的头号默认 MCP,token 效率碾压全文 grep。
   - **document-skills**(`anthropics-skills/document-skills`,已在 `defaults.plugins`)= 所有产文档/产物手。
   - **superpowers**(`obra/superpowers-marketplace`,已在 `defaults.division_plugins.engineering`)= 工程 division 共享方法论。

3. **真缺口 —— 要自研投入,不是装现成**:
   - 🩸 **传统蒙文是全团队最大真空**:① 中→传统蒙文直达 MT 不存在(须经西里尔中转 + 人校);② 传统蒙文 TTS 仅 `walker-hyf/MnTTS` + MnTTS2(8–30h 数据、女声为主、无老年音色、无现成 MCP);③ 蒙文 UGC 内容审核无任何现成模型(Detoxify/LlamaGuard/ShieldGemma 均不含蒙文)。这三块是 `mongolist`+`data`+`voice-tts`+`content-moderator` 的核心自研任务,**短期蒙文内容人工复核占比必须高于中文**。
   - **中国平台 MCP 空白**:巨量引擎/腾讯广告/小红书聚光/微信广告后台**均无官方/社区 MCP**(只有 SDK)。投放/发布执行必走 **a-browser 远程 Windows 手 + 人工门**。海外 Google/Meta 有官方 MCP 是反差。

4. **免费陷阱(逐项标注,别踩)**:
   - **Context7**:2026-01 砍到 1000 req/月、60 req/小时 → 只配给低频的 architect/dev,不进全工程底座。
   - **promptfoo**:2026-03 被 OpenAI 收购,开源前景未明 → pin 当前 MIT 版,别依赖其托管服务。
   - **Chroma MCP**:2026-04 有未修 SQL 注入 → 仅本地可信环境,生产 RAG 用 Qdrant。
   - **F5-TTS / XTTS-v2**:CC-BY-NC / CPML 非商用许可(Coqui 已倒闭无处购证)→ 只作内部原型,不可进生产;商用 TTS 用 **Piper**(MIT/GPL)。
   - **PostHog 自托管极重**(Kafka/ClickHouse/Redis)→ 先用免费云额度(1M events/月),能自托管的轻量替代是 **Umami v3**。
   - **CodeQL** 仅对公开/OSS 仓免费,私有仓需付费 GHAS。

5. **高频自动化调模型必走内网 router / 本地 Ollama**(promptfoo/DSPy 优化循环、eval、审核模型),**别碰订阅 OAuth** —— 同 `oauth-haiku-shim-caused-account-ban` 封号教训。`claude -p` headless 自 2026-06-15 计入按量信用池,默认被 `cc-headless-guard.sh` 拦,创始人手动开。

---

## 2. 主花名册总览(按 division;每座只列 ①最优组合)

> ②③ 备选 + 完整 roster 行 + catalog 条目见 §5 各方向详细附录。新增 division 已标注。

### 编排层(hand:none,Hermes 直驱)
| 座 | tier | ① 组合 |
|---|---|---|
| cto | core | skills:[kanban-orchestrator](已有) |
| chief-of-staff | optional | skills:[productivity / knowledge-work-productivity] |

### People / Agent-Ops(新 division `people` —— 管理 AI 团队本身)
| 座 | tier | ① 组合 |
|---|---|---|
| **agent-ops** | core | CC + 自建 `seat-validator`+`capability-drift-audit`(= ADR 0014 Phase3 座位校验落地) |
| capability-curator | optional | CC + semgrep + 自建 `capability-intake` + promptfoo 质量门 |
| onboarding-engineer | optional | CC + 自建 `seat-provision`(包 install-team.sh)+ SkillKit |
| hr-draft | optional | CC + knowledge-work/human-resources(招真人 JD/offer 草稿) |

### 工程-核心(engineering)
| 座 | tier | ① 组合 |
|---|---|---|
| architect | core | CC + plugins:[official/feature-dev, wshobson/c4-architecture] + mcp:[serena, context7] |
| dev | core | CC + plugins:[official/feature-dev, wshobson/backend-development, official/commit-commands] + mcp:[serena, github-mcp] |
| frontend | core | CC + plugins:[official/frontend-design, wshobson/frontend-mobile-development] + mcp:[chrome-devtools, serena] |
| **fullstack** | core(新) | CC + plugins:[wshobson/full-stack-orchestration, official/feature-dev] + mcp:[serena, github-mcp, chrome-devtools] |
| **mobile** | optional(新) | CC + plugins:[wshobson/frontend-mobile-development, wshobson/multi-platform-apps] + mcp:[serena] |
| **perf** | optional(新) | CC + plugins:[wshobson/application-performance, wshobson/performance-testing-review] + mcp:[chrome-devtools, serena] |

### 工程-AI 平台(新 division `ai-platform`,或挂 engineering)
| 座 | tier | ① 组合 |
|---|---|---|
| prompt-engineer | optional | CC + plugins:[skill-creator] + (CLI)promptfoo + DSPy(挂内网 router/Ollama) |
| agent-builder | optional | CC + plugins:[official/mcp-server-dev, skill-creator] + mcp:[mcp-inspector] |
| llm-app-engineer | optional | CC + skills:[claude-api](复用 OC 已有) + (CLI)Instructor |

### 工程-国际化(engineering)
| i18n-l10n-engineer | optional | CC + mcp:[weblate] + skills:[software-development, i18n-resource-ops(自建)] |

### 质量(engineering)
| 座 | tier | ① 组合 |
|---|---|---|
| qa | core | CC + plugins:[neonwatty/qa-skills] + mcp:[playwright] |
| **perf-tester** | optional(新) | CC + mcp:[k6(Grafana 官方)] + skills:[k6-agent] |
| **a11y-tester** | optional(新) | CC + mcp:[playwright, a11y] + skills:[claude-a11y(airowe)] |
| code-reviewer | optional | CC + plugins:[official/code-review, official/pr-review-toolkit] + mcp:[serena, semgrep] |

### 安全 AppSec(engineering)
| 座 | tier | ① 组合 |
|---|---|---|
| security-lead(升级 security) | core | CC + plugins:[official/security-guidance, semgrep/semgrep] + mcp:[semgrep, zap] |
| sast-scanner | core(tool) | Semgrep OSS(补 CodeQL/Bandit) |
| sca-scanner | core(tool) | Trivy(补 OSV-Scanner/Grype) |
| secret-scanner | core(tool) | Gitleaks(pre-commit)+ TruffleHog(CI 验证) |
| dast-pentester | optional(tool) | OWASP ZAP MCP + Nuclei(仅授权 staging,HITL) |
| privacy-compliance | optional | CC + (CLI)Privado(补 Presidio) |

### DevOps / 基础设施(engineering;拆原 devops 单座)
| 座 | tier | ① 组合 |
|---|---|---|
| release-engineer | core | CC + plugins:[wshobson/cicd-automation] + mcp:[github] |
| platform-engineer | optional | CC + plugins:[wshobson/cloud-infrastructure] + mcp:[terraform, docker](OpenTofu) |
| k8s-operator | optional | CC + plugins:[wshobson/kubernetes-operations] + mcp:[kubernetes(non-destructive)] |
| sre-observability | optional | CC + plugins:[wshobson/observability-monitoring, wshobson/incident-response] + mcp:[grafana] |
| finops | optional | CC + mcp:[opencost] + (CLI)infracost |

### 数据 / ML(data;拆原 data 单座)
| 座 | tier | ① 组合 |
|---|---|---|
| data | optional | CC + plugins:[wshobson/data-engineering] + mcp:[motherduck-duckdb] |
| mlops | optional | CC + plugins:[wshobson/machine-learning-ops] + (CLI)Unsloth(算力=人工门) |
| rag-engineer | optional | CC + mcp:[qdrant] + skills:[rag-engineering(自建)] + LlamaIndex |
| eval-engineer | optional | CC + mcp:[confident-deepeval] + promptfoo + ragas |
| annotator | optional | CC + Argilla(标注+人复核) |

### 分析 / BI(新 division `analytics`)
| 座 | tier | ① 组合 |
|---|---|---|
| analytics-engineer | optional | CC + plugins:[wshobson/data-engineering] + mcp:[dbt, duckdb] |
| bi-dashboard | optional | CC + plugins:[wshobson/business-analytics] + mcp:[metabase] |
| product-analytics | optional | CC + plugins:[wshobson/business-analytics] + mcp:[posthog/umami] |
| experimentation | optional | CC + mcp:[growthbook(warehouse-native)] |

### 产品(product)
| 座 | tier | ① 组合 |
|---|---|---|
| pm | core | CC + plugins:[knowledge-work/product-management] + skills:[ccpm] + mcp:[notion/lark] |
| **ux-researcher** | optional(新) | CC + plugins:[knowledge-work/design](/research-synthesis) + skills:[research] |
| **project-manager** | optional(新) | CC + plugins:[knowledge-work/product-management] + mcp:[brain-mcp kanban] |

### 设计(design)
| designer | optional | CC + plugins:[knowledge-work/design, official/frontend-design] + mcp:[figma-context-mcp, designlang] |

### 域-蒙文(domain)
| 座 | tier | ① 组合 |
|---|---|---|
| mongolist | core | 已有(编码/整形/转写,encoding-review block merge) |
| translator-terminology | optional | CC + mcp:[omegat, weblate] + skills:[terminology-glossary(自建)] |
| mongolian-typesetting-voice | core | CC + mcp:[piper-tts, mongolian-render] + skills:[mongolian-typesetting(自建)] |

### 媒体制作(新 division `media-production`)
| 座 | tier | ① 组合 |
|---|---|---|
| **voice-tts** | core(新) | CC + mcp:[cosyvoice-tts] + skills:[tts-cosyvoice, piper-tts, mntts-mongolian](自建) |
| video-producer | optional | CC + skills:[video-toolkit(Remotion+Manim+ffmpeg)] |
| audio-podcast | optional | CC + mcp:[whisper-cpp] + skills:[ffmpeg-audio, loudness-normalize] |
| image-asset | optional | CC + mcp:[comfyui] + plugins:[comfyui/comfyui-mcp] |

### 文档 / DevRel(新 division `docs-devrel`)
| 座 | tier | ① 组合 |
|---|---|---|
| technical-writer | optional | CC + plugins:[knowledge-work/brand-voice] + skills:[creative](吃 document-skills) |
| docs-engineer | optional | CC + mcp:[docs-mcp-server, playwright](Docusaurus/Starlight/Scalar 自建 skill) |
| devrel | optional | CC + mcp:[docs-mcp-server, a-browser] + (CLI)gh |

### GTM-营销(gtm-marketing)
| 座 | tier | ① 组合 |
|---|---|---|
| content-writer | optional | CC + plugins:[openclaudia, marketingskills, knowledge-work/brand-voice] |
| seo | optional | CC + plugins:[seo-geo/seo-geo, openclaudia] + mcp:[geo-optimizer] |
| **aso** | optional(新,从 seo 拆) | CC + plugins:[aso/aso-skills] |
| social-media | optional | CC + plugins:[openclaudia] + mcp:[xiaohongshu, wechat-oa, douyin](发布=人工门) |
| growth | optional | CC + plugins:[openclaudia] + mcp:[umami] |
| market-researcher | optional | CC + skills:[deep-research] + plugins:[openclaudia] |
| marketing-lead | optional | CC + plugins:[marketingskills, knowledge-work/marketing] |
| **performance-marketer** | optional(新) | CC + plugins:[claude-ads, marketingskills] + mcp:[a-browser] |
| **paid-ads-ops** | optional(新) | CC + plugins:[claude-ads, marketingskills, aso/aso-skills] + mcp:[a-browser] |
| **attribution-analyst** | optional(新) | CC + plugins:[marketingskills] + mcp:[channel-attribution] |
| **ecosystem-community** | optional(新) | CC + plugins:[marketingskills, knowledge-work/marketing] + mcp:[github, discord] |

### GTM-销售 / 客户(gtm-sales / ops-support)
| 座 | tier | ① 组合 |
|---|---|---|
| sales | optional | CC + plugins:[knowledge-work/sales] + mcp:[twenty-crm, lark] |
| **sdr-prospector** | optional(新) | CC + plugins:[knowledge-work/sales] + mcp:[apollo, twenty-crm] |
| support | optional | CC + plugins:[knowledge-work/customer-support] + mcp:[chatwoot, lark] |
| **customer-success** | optional(新) | CC + plugins:[knowledge-work/customer-support] + mcp:[twenty-crm, lark] |
| **community-ops** | optional(新) | CC + plugins:[knowledge-work/marketing] + mcp:[lark, wechat-cs(CowAgent)] |
| **partnerships** | optional(新) | CC + plugins:[knowledge-work/sales] + mcp:[lark, notion] |

### 研究 / 战略(strategy)
| 座 | tier | ① 组合 |
|---|---|---|
| researcher | optional | CC + skills:[deep-research] + mcp:[searxng(自托管无限检索)] |
| **competitive-intel** | optional(新) | CC + plugins:[knowledge-work/sales, knowledge-work/marketing] + mcp:[firecrawl, searxng] |
| **trend-monitor** | optional(新) | CC + mcp:[rssidian, searxng] |
| **knowledge-curator** | optional(新) | CC + mcp:[notebook(brain-mcp 已有), rssidian] |
| **strategy-analyst** | optional(新) | CC + plugins:[knowledge-work/product-management] + mcp:[notebook] |
| **biz-strategy** | optional(新) | CC + plugins:[knowledge-work/product-management, strategy-competitive-analysis] |
| **fundraising-ir** | optional(新) | CC + plugins:[financial-analysis, investment-banking, pitch-deck-mastery] + document-skills(出 pptx) |

### 信任安全(新 division `trust-safety` —— 中老年防诈刚需)
| 座 | tier | ① 组合 |
|---|---|---|
| trust-safety-lead | core(hand:none) | skills:[policy-taxonomy(自建)],派卡+拍板,处置=人工门 |
| content-moderator | core | CC + mcp:[gpt-oss-safeguard(policy-reasoning), llama-guard] + skills:[content-moderation-bilingual(自建)] |
| fraud-risk | core | CC + mcp:[drools, presidio, gpt-oss-safeguard] + skills:[anti-scam-rules(自建)] |
| elder-safety-compliance | optional | CC + mcp:[axe-core, pa11y] + skills:[elder-safety-checklist(自建)] |

### 运营 / 财务 / 法务(ops-finance / ops-legal / ops-admin)
| 座 | tier | ① 组合 |
|---|---|---|
| finance | optional | CC + plugins:[knowledge-work/finance, knowledge-work/small-business] + mcp:[excel] |
| **automation-engineer** | optional(新) | CC + mcp:[n8n](n8n 社区版,上线触发=人工门) |
| **legal-draft-assistant** | optional(新) | CC + plugins:[claude-for-legal/commercial-legal, knowledge-work/legal](签署=Human-only) |
| **admin-assistant** | optional(新) | CC + plugins:[knowledge-work/operations, knowledge-work/small-business] + mcp:[lark, pandoc] |
| **billing-engineer** | optional(新) | CC + plugins:[wshobson/backend-development] + (依赖)微信支付v3/支付宝 SDK + Lago(资金操作=人工门) |
| **ecommerce-ops** | optional(新) | CC + plugins:[knowledge-work/small-business] + (依赖)litemall/mall4j |
| monetization-analyst | → 并入 finance | 扩 finance `does` 含定价实验/LTV/转化 |

### Human-only(不建 agent,真人 + 专业 SaaS)
`founder-ceo` · `legal`(真签字律师)· `accounting`(真做账会计)

---

## 3. Catalog 增量(聚合去重)

### 3.1 新增 marketplaces(`team/bridge/plugins.yaml`)
```yaml
  neonwatty-qa:      {type: github,   repo: neonwatty/qa-skills}            # MIT,6-agent Playwright QA 套件
  ccpm:              {type: github,   repo: automazeio/ccpm}                # spec-driven PRD→epic→task
  voltagent:         {type: github,   repo: VoltAgent/awesome-claude-code-subagents}  # pm/ux 子代理兜底
  openclaudia:       {type: skills,   repo: OpenClaudia/openclaudia-skills} # 63+ MIT 营销/内容 skill(npx skills add)
  claude-ads:        {type: github,   repo: AgriciDaniel/claude-ads}        # MIT,跨平台付费广告审计/优化
  claude-for-legal:  {type: github,   repo: anthropics/claude-for-legal}    # 官方法务套件 Apache-2.0
  financial-services:{type: github,   repo: anthropics/financial-services}  # 官方 Apache-2.0,manifest=claude-for-financial-services
  video-toolkit:     {type: github,   repo: wilwaldon/Claude-Code-Video-Toolkit}
  comfyui:           {type: github,   repo: artokun/comfyui-mcp}            # MCP 兼 CC 插件
  community-a11y:    {type: github,   repo: Community-Access/accessibility-agents}  # 备选,WCAG agents
  pitch-deck:        {type: github,   repo: Stevekaplanai/pitch-deck-mastery-skill}
  # dmp(可选,重型):{type: github, repo: indranilbanerjee/neels-plugins}  # digital-marketing-pro 158 skill
```
说明:`type: skills`(openclaudia / aso / seo-geo / marketingskills 等走 `npx skills add` 或 `npx skillkit install`)非 marketplace,`install-team.sh` 需对 `type: skills` 加安装提示分支(同现有 skillkit 逻辑)。`official/*` 自动可用无需声明。

### 3.2 新增 tool / MCP(`team/tools.yaml`,~45 个,全免费/自托管)
- **工程通用**:`serena`(★全工程默认)、`context7`(低频)、`chrome-devtools`、`github-mcp`、`mcp-inspector`
- **测试/安全**:`k6`、`a11y`、`semgrep-mcp`、`zap`;(CLI,targets:[cc,codex])`trivy` `gitleaks` `trufflehog` `osv-scanner` `privado`
- **DevOps**:`terraform` `docker` `kubernetes` `grafana` `opencost`;(CLI)`opentofu` `kubectl` `helm` `infracost`
- **数据/分析**:`motherduck-duckdb` `postgres` `qdrant` `chroma` `confident-deepeval` `dbt` `metabase` `posthog` `growthbook` `umami`
- **设计/媒体**:`figma-context-mcp` `open-design` `designlang` `excalidraw` `comfyui` `whisper-cpp` `cosyvoice-tts` `piper-tts` `mongolian-render`;(CLI)`ffmpeg` `ffmpeg-normalize`
- **GTM/客户**:`xiaohongshu` `wechat-oa` `douyin` `umami` `twenty-crm` `espocrm` `chatwoot` `apollo` `wechat-cs(CowAgent)` `geo-optimizer` `discord`;(CLI)`channel-attribution` `mcp-google-ads(只读)`
- **研究/运营**:`searxng` `tavily` `firecrawl` `crawl4ai` `rssidian` `weblate` `omegat` `n8n` `excel` `pandoc` `github-projects`
- **信任安全**:`gpt-oss-safeguard` `llama-guard` `shieldgemma` `toxicn` `drools` `presidio` `axe-core` `pa11y`
- **复用已有**(无需新增):`notebook`(brain-mcp 已有 notebook_read/search)、`lark` `playwright` `notion` `gh` `a-browser/a-win/a-cu`

### 3.3 新增自建 skill(项目级,不进 marketplace)
`seat-validator` · `capability-drift-audit` · `capability-intake` · `seat-provision` · `onboarding-smoke` · `i18n-resource-ops` · `terminology-glossary` · `mongolian-typesetting` · `tts-cosyvoice` · `piper-tts` · `mntts-mongolian` · `ffmpeg-audio` · `loudness-normalize` · `rag-engineering` · `eval-engineering` · `policy-taxonomy` · `anti-scam-rules` · `content-moderation-bilingual` · `elder-safety-checklist` · `elder-safety-checklist` · docs 站(docusaurus/starlight/scalar)各一。

---

## 4. 分阶段落地(别一次铺 75 座)

1. **第 0 阶 · 先建元层**:`agent-ops` 的 `seat-validator`(= ADR 0014 Phase3 待办,校验每 role 的 skill `targets` 交集含其 `hand`)+ 把 `serena`/`document-skills` 进 `defaults`。**这是"造团队的团队",先有它后面扩才安全。**
2. **第 1 阶 · 现有 23 座升级装备**:按本文 ①组合,把现有角色的 plugins/mcp 升级(零新角色,纯能力升级 + catalog 加条目)。
3. **第 2 阶 · 高杠杆新座**:`voice-tts`(语音优先产品命脉)、`pm`+`ccpm`(补 spec→ready 卡上游)、`trust-safety` 四座(中老年防诈刚需)、`analytics` 四座。
4. **第 3 阶 · 长尾 optional**:其余按需 spawn。

**配套待办**:核对 roster 注释提到的 `gen-profiles.py` —— 仓库实际只有 `team/scripts/install-team.sh`,该引用可能过时,自建 onboarding skill 应包住 install-team.sh 而非假设不存在的脚本。

---

## 5. 各方向详细附录(每角色 ②③ 备选 + 完整 roster 行 + 来源)

> 以下为 20 个方向的逐项调研原文(每方向含角色清单、3 个排序组合、建议 roster 行、catalog 增量、免费性质与缺口标注、来源链接)。落地某角色前读对应方向。

详细调研按方向归档,见同目录子文件(或本文后续追加):
1. 软件工程核心(架构/后端/前端/全栈/移动/性能)
2. 质量与测试(QA/E2E/性能/可访问性/评审)
3. 安全与合规(AppSec/SAST/SCA/secret/DAST/隐私)
4. DevOps/SRE/基础设施(CI-CD/IaC/k8s/可观测/FinOps)
5. 数据/ML/AI 工程(数据工程/微调/RAG/eval/标注)
6. 产品与设计(PM/用户研究/设计/原型/设计系统)
7. 增长与内容营销(内容/SEO-ASO/社媒/增长/品牌)
8. 销售/BD/客户成功/客服/社区
9. 研究与战略(深研/竞品/趋势/知识管理/战略)
10. 运营/财务/法务/行政/编排
11. 技术写作/文档工程/DevRel
12. 本地化/国际化/传统蒙文专项
13. 数据分析/BI/产品分析/实验
14. 付费增长/广告投放/效果营销
15. 多媒体制作(视频/音频/语音/图像)
16. AI/LLM 应用工程/Prompt·Agent 工程
17. People/HR/Agent-Ops
18. 商业战略/投融资/BD 高层/合作生态
19. 信任与安全/内容审核/风控/适老化合规
20. 商业化工程/支付计费/订阅/电商

> 注:本稿先固化 §1–§4 的总蓝图 + catalog 增量 + 分阶段路线(可执行部分)。§5 的 20 份逐项调研原文较长,
> 落地各方向时按需补全到本附录或拆分到 `docs/super-team/<direction>.md`(避免单文件过大)。

---

## 6. 元信息

- 调研日期:2026-06-11
- 方法:20 方向 × 1 subagent web 深调研,对齐 ADR 0014/0015 team 组织模型
- 真相源:`team/core/roster.yaml` + `team/tools.yaml` + `team/bridge/{engines,plugins}.yaml`
- 关联:ADR 0014(team 抽象简化)、ADR 0009/0010(Hermes-centric)、`card-must-carry-role-for-subagent-routing`(MEMORY)、`hitl-governance-blueprint`(docs/hitl-governance.md)
