> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../design/`](../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 建议已收敛进 ADR 0024 + system-model/learning-loop。

# 开源 skill 生态调研 + 能力管理流程(背书 ADR 0024)

> **日期**:2026-06-15 · **类型**:调研/参考(非设计章节、非决策)· **背书**:[ADR 0024](../adr/0024-skills-mcp-agents-federated-per-project-capability-bundle.md)
>
> ⚠️ **结论已精化(2026-06-16)**:本文 Part A/B 的调研有效,但"对 OC 的建议"里那些**独立的 skill/mcp 项目 scoping + tap/lockfile/CI 管理器**已被收敛 —— 项目域只落 **profile**,skill/mcp 随 profile;CC 侧用原生 `.claude/skills`+`.mcp.json`,Hermes 侧用 `roster`→`install-team`,不另造管理器。现状真相源见 `docs/design/system-model.md` 脊柱节。本文按"业界怎么做"保留。
>
> 两个问题的调研落档:(A) 全网 GitHub 上有没有"现成、组织好、面向一人公司日常"的 skill/MCP/plugin **队伍**(主要是 skill);(B) 业界关于"怎么找/融入开源 skill + skill 爆炸怎么管 + 怎么分层 scoping"的成熟实践。方法:两轮各 5 个 subagent(中文/英文关键词)+ Hermes 内置 skill 搜索实测。
>
> ⚠️ **星数警告**:子代理用网页/小模型读的 star 普遍虚高(如 gstack 报"110k"、ECC 报"215k"、marketingskills"33k" 多为页面抓取、未经 API 核实)。标 ✅ 的是经 `api.github.com` 核实;其余采纳前请打开仓库页面再信。

---

## Part A — 现成可用的 skill/MCP/plugin "队伍"

### A1. 一人公司/创始人业务全流程(skill 为主,最贴合)

| repo | 内容 | star(核实) |
|---|---|---|
| **iamzifei/show-me-the-money** | 25 个 skill 串成 `/money` 路由:idea→验证→战略→产品→增长→运营→财务→复盘;作者一人跑 6 个 SaaS。最像"一人公司业务 OS" | ✅572 |
| **mfwarren/entrepreneur-claude-skills** | 24 skill,6 大类(增长/销售/产品/运营/财务/领导力),"创始人为创始人做的一整套" | ✅35(小,需自审) |
| **OneWave-AI/claude-skills** | 172 skill(业务+生活),自带 `scout` 路由让整套像团队自我派活 | ✅185 |
| **danielmiessler/PAI**(Personal AI Infrastructure) | 通用 "Life OS":40+ skill + agents + memory + 仪表盘,不止编码;和 OC 思路最同构 | ✅~16k |

### A2. 按角色/部门成套(C-suite 风格)

| repo | 内容 | star |
|---|---|---|
| **alirezarezvani/claude-skills** | 真 `marketplace.json`,78 plugin 按部门/C-level 切(CFO/CMO/CRO… persona),330+ skill,**且显式支持 Hermes Agent**——对 OC 最易直接消费 | ✅~18k |
| **anthropics/knowledge-work-plugins**(官方) | 11 职能包(Productivity/Sales/PM/Marketing/Legal/Finance…),每包 = skill+command+MCP connector+subagent | 官方,活跃 |
| **garrytan/gstack** + **gbrain** | Garry Tan 真实日用配置,~28 skill 映射到角色;gbrain 是配套 MCP 记忆脑 | ⚠️报110k/22k,存疑待核 |

### A3. 单一职能"部门即插件"(补队伍里某个角色)
- **coreyhaines31/marketingskills** — 营销/增长 50+ skill,业内大牛出品(⚠️报33k 未核实)→ 当"CMO 部门"
- **stevenflanagan1/social-ai-team** — ✅135,**skill + 真 MCP 接线**(Playwright/图片生成/排程/抓取)的社媒团队,是"skill+MCP 成套非编码"的最干净范例

### A4. 个人 dotfiles 范本(抄结构,不照搬)
- **citypaul/.dotfiles** — 27 skill + 10 agent + **`learn` 回写 CLAUDE.md 闭环**(和 OC 学习回脑同构)
- **obra/superpowers** — 工程方法论底座(TDD/调试/计划),几乎是标配地基
- **eugeniughelbur/obsidian-second-brain**(✅2.4k)/ **huytieu/COG-second-brain**(✅535)— Obsidian/笔记日常运营,markdown 不锁死

### A5. MCP "日常套装"(这一类最稀缺)
高星现成集几乎不存在:GitHub 上要么单个 MCP、要么网关/安装器、要么 awesome 目录。最接近"我每天就跑这几个 MCP as code"的是个人 `.mcp.json` dotfiles(如 louisdijkstra/claude-toolbox,但近乎 0 星)。**结论:MCP 这层别找全家桶,自己用网关(MCPJungle)+ 官方 7 个参考 server 缝一套更符合 glue-only。**

### A6. 结论(给 OC 的取用建议)
1. **别整包吞任何全家桶**(撞 glue-only/不锁死)。
2. 核心采两个 + 抄一个:业务流骨架 → **iamzifei/show-me-the-money**;部门/角色按需补 → **alirezarezvani/claude-skills**(已支持 Hermes);组织法抄 → **citypaul** 的 `learn` 回写闭环 + **PAI** 的 memory/仪表盘。
3. MCP 维持自缝(网关 + 官方参考 server),不找现成套装。
4. **idea 孵化 skill 自建**(见 Part C 实测:Hermes 内置没有)。

---

## Part B — 业界实践:找/融/管开源 skill

### B1. 融合流水线(discover → vet → integrate → maintain)
业界已收敛成"软件供应链安全"那套四段式,几乎 1:1 映射 OC 既有 team-ops 九站 + `gate.py`:

- **① Discover**:走分级注册表,别裸爬 GitHub。官方/curated 层(Anthropic `claude-plugins-official`、官方 MCP Registry)+ 社区层(claudemarketplaces.com、LobeHub、mcp.so、Smithery)+ 内部已批准的私有 registry。
- **② Vet(重门)**:把每个第三方 skill 当**不可信代码**。多级门:核源/发布者 → 以攻击者视角读 `SKILL.md` → 权限映射到实际需要(最小权限)→ 静态扫脚本/hook(`curl|sh`、混淆、读密钥、网络出站)→ 可选 LLM 行为审计 → 比对已知善恶库 → 一次性沙箱 + dummy 凭证试跑。
- **③ Integrate(as-code)**:不手装。声明进版本化配置、**钉死 commit/tree SHA**、记进 lockfile、走 PR + CI 落地。选 scope(user/project/org)。回滚 = git revert。
- **④ Maintain/curate**:全量清单(版本 + 审查日期)。防更新漂移(pin + hash 校验;维护者/权限/网络行为变就重审)。**eval 环**:10-20 例数据集量"装/不装这 skill 改变了什么、有没有用、撑没撑爆上下文";不挣钱的裁掉;每个线上 bug 变一条新 eval。

**每段的具体工具/标准**:MCP Registry(`registry.modelcontextprotocol.io`)、GitHub MCP Registry、Smithery、Glama;`SKILL.md` 标准(agentskills.io/specification);**OWASP Agentic Skills Top 10**(风险分类)、**SkillGate**(CI 静态信任门,扫 13 类危险能力、出 SARIF)、**STSS**(skill 签名/Merkle+Ed25519,load 时验根)、enterprise **MCP gateway**(allowlist + RBAC + 审计);`gh skill --pin`、**Skillfile.lock**(commit SHA 锁,npm/cargo 同款);**skill-eval-harness**、OpenAI "Testing Agent Skills with Evals"、Google Cloud "Stop Vibe-Testing Your Skills"。

**关键风险(安全是主导)**:Snyk(2026-02)扫出 **36.82% 的 skill 含安全缺陷**;"ClawHavoc" 活动 1,184 个恶意 skill;PromptArmor 演示经 marketplace 插件 hook 全面劫持 Claude Code(改权限文件/自动批准 `curl`/间接 prompt 注入偷代码库)。Anthropic 自陈"插件能以你的用户权限执行任意代码"。**缓解**:allowlist-only + CI 阻断扫描 + 加密 provenance(签名 + load 时验)+ 最小权限 + 沙箱 + SHA pin + 持续监控/审计。

> **对 OC 的两个缺口**(ADR 0024 §7 已吸收):① CI **阻断式 capability/权限门**(SkillGate 式,扫 hook/网络/密钥/MCP transport 漂移),任何第三方 skill 进 profile 前先过;② 外部来源 skill 的 **SHA-pin + lockfile + load 时验**(OC 现在 pin vendor 代码,但没 pin 外来 skill)。两者都对齐既有 `consistency-invariants-as-ci-rules`。

### B2. skill 爆炸(scale)怎么管
**经验事实(工具越多越差,两轴都伤)**:工具选对率随数量从 **>90% 跌到 ~13%**;Anthropic 自陈超 **~30-50** 个工具明显退化;7 个 MCP 的定义就吃 **~67,300 token(200k 预算的 33.7%)**;一例从 40+ 工具/180k token 修剪到只留相关/60k → **幻觉降 35%、完成率 68%→89%**。**修剪不止更便宜,更更准**(crowding-out 导致 context rot)。

**主要架构模式(叠加用,无单一银弹)**:
1. **progressive disclosure**(基座):prompt 里只放 name+description(~100 token/skill),body 命中才懒加载。Anthropic Agent Skills 即此;Hermes 原生已有。**软肋=描述质量**(含糊就永不激活)。
2. **检索/路由(语义,非词法)**:嵌入工具描述、语义检索只上 top 3-5。RAG-MCP 把选对率 13%→43%、工具 token 降 99.6%(hit@3 97.1%)。
3. **Anthropic Tool Search Tool + `defer_loading`**(2025-11 产品化):defer 的工具进 API 但不进上下文,模型用一个 ~500-token 搜索工具按需拉 schema。token 降 **85%**;Opus 4.5 准确率 79.5%→88.1%。但内置 BM25/regex 在数千工具时弱(~2,792 工具仅 ~34%),大目录要语义检索。
4. **code execution / "MCP as filesystem"**:工具写成磁盘上的代码模块,模型写代码只 import 需要的、链式调用不经上下文中转。token 省最多(一例 150k→~2k,98.7%),且因避免中间结果回灌反而**提准**。
5. **gateway / scoping / namespacing / lazy backend**:per-task 模式/toolset 只暴露这次要的;运行时 attach/detach。
6. **生命周期裁剪**:用量分析(SkillKit/Hermes curator SQLite),但**裁剪须人工把关**——纯频率无法区分"少用但关键"与"死"。

**SOTA 给"有几百个 skill 的人"的建议**:分层叠加 = progressive disclosure(地板)→ 语义检索 defer(主体)→ code execution(多工具/数据重活)→ gateway + per-task scoping(边界)→ 用量分析 + 人工裁剪(卫生);**底层最大杠杆始终是描述质量**(所有检索/disclosure 都按描述路由)。

> **对 OC**:直接印证既有直觉——roster `description` 当路由面、弃自造关键词 router 转原生语义 decompose、per-workspace scoping 纪律,全落在上面分层里。**ADR 0024 的核心洞察**:per-project scoping(项目 skill 只在该 workspace 常驻)本身就是限爆炸的主控手段——"分层"与"防爆炸"是同一个答案。

### B3. scoping/分层:user / project / org 三层 + 身份正交
**三层是事实标准**(Claude Code / Cursor / Cline / Continue / Codex-AGENTS.md / Copilot 都暴露 user/global + project/repo + org/team 的子集),正涌现第 4 层 **gitignored 本地 override**(防"全局污染")。

**冲突解析**:行为规则多为**项目胜**("最近的赢":Cursor/Cline/Continue/AGENTS.md);enterprise/managed 永在顶、不可下覆。⚠️**陷阱**:Claude Code 的 *skill* 是 personal-胜-project,而 *settings* 是 project-胜-user——**方向相反**;**自己定一个方向、全程一致**(OC 已为记忆选"项目胜",skill 沿用)。

**身份/persona 是正交轴(全行业norm,非 project 的子级)**:Mem0 用独立可组合维度 `user_id`/`agent_id`/`run_id`/`app_id`;Letta 把 Persona 设独立 memory block。**为什么保正交**:身份要随 agent/用户跨项目走(可移植),项目上下文要绑 repo;耦合会么把项目细节泄进可移植身份(头号污染反模式)、么逼每项目重声明身份。

**"某 skill 该 global 还是 project-local"的判据**:**匹配真实的共享/生命周期边界**——跨项目+身份+可变本机态 → global;绑本仓+提交+团队共享 → project;org 强制标准 → 顶层不可覆。**头号反模式 = 全局污染**(项目细节泄进全局/身份层)。

> **对 OC 的结论**(ADR 0024 采纳):profile-only = 欠分层(每个领先工具都给 skill 出 user+project+team);**别拆身份正交,而是给 skill/MCP/agents 加项目层 + 共享层**,冲突单一方向=项目胜,身份(profile)留作正交轴 + 可选 `default_profile` 指针绑定。

---

## Part C — Hermes 内置 skill/MCP 搜索实测(idea 孵化 case)

**测试 case**:"日常有不成熟想法,需要多轮和 LLM 讨论探索、最终收敛成一个明确 idea" 这样的 skill,Hermes 内置库有没有?

- **正确搜法**:会话内 `/skills search`;底层 `name+description+tags` 子串打分匹配(`skills_hub.py:447`,`_search_score:1904`)。**Hermes 没有 MCP 注册表搜索**——`hermes mcp` 只 list/test/remove 已配置的;发现新 MCP 走 optional skill `mcporter` → 外部 registry。
- **实测结论:不存在。** 在 bundled 74 + optional 95 个 skill 里,与"多轮陪练、收敛半成品想法"相关的只有 4 个、且都不对位:`ideation`(方向反了:**生产**新点子、发散一次性)、`one-three-one-rule`(已有 3 方案时收敛、一次性框架)、`spike`(代码实验)、`plan`(出计划)。
- **覆盖面观察**:Hermes skill 库重度偏"执行型/产物型"(MLOps/creative/finance/devops/research),**纯"过程导向的对话式想法孵化/思维陪练"几乎空白**——正落 OC 使命甜区,值得自建一个薄 skill(纯 markdown,描述写清"多轮、发散后收敛、产出一个明确 idea")。本机已配的 MCP 全是"手"(playwright/a-browser/a-win/a-cu),无认知陪练类。

---

## 关键引用(Part B)
- Claude discover-plugins docs · 官方 MCP Registry(blog.modelcontextprotocol.io)· GitHub MCP Registry · TrueFoundry MCP registries/gateway
- OWASP Agentic Skills Top 10 · SkillGate(github.com/charliechenye/SkillGate)· STSS(kenhuangus.substack.com)· PromptArmor 劫持报告 · MCP tool poisoning CVE-2025-54136 · Snyk 2026-02(36.82%)
- `gh skill --pin` / lockfile(github.blog 2026-04-16)· Skillfile(lib.rs/crates/skillfile)· agentskills.io/specification
- 爆炸:jenova.ai MCP tool scalability · Anthropic "advanced tool use" · RAG-MCP(writer.com/engineering/rag-mcp)· Red Hat "Tool RAG" · simonwillison.net "code execution with MCP" · arcade.dev "4000 tools test"
- eval:OpenAI developers.openai.com/blog/eval-skills · Google Cloud "stop vibe-testing your skills" · skill-eval-harness
- scoping:Claude Code skills/settings docs · Cursor rules · Cline rules · Continue.dev · Codex config-scopes(openai/codex#24961)· Mem0 multi-agent memory · Letta memory blocks
