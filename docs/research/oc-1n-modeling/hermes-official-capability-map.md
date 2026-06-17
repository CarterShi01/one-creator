> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../../design/`](../../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 逐篇读官方文档梳理的 Hermes 原生能力地图,作能力背景参考。

# Hermes 官方能力地图(for 1:N)

> 来源:workflow `hermes-official-capability-map`(6 agent / 106 万 token),逐篇读 `reference/hermes-docs/`(官方 NousResearch/hermes-agent `website/docs` @ `526a1e24b`)。
> 这是 OC 1:N 建模的**权威底座**(优先级高于猜源码 / OC 现状)。

## ① 编排 / 路由

| 能力 | 现成度 | 官方姿势 | 文档路径 |
|---|---|---|---|
| **Kanban 看板** = 1:N 编排脊柱 | 原生现成 | 跨 agent 边界 / 须存活重启 / 须人工介入 / 换角色接手 走看板(对比 delegate_task=回合内 RPC)。orchestrator profile(toolset 收窄 kanban/gateway/memory,不能干活)+ worker profile 带 kanban-worker skill。单主机设计。 | features/kanban.md, kanban-tutorial.md |
| **多板 dispatcher**(gateway 内嵌 60s tick) | 原生现成 | 每 tick 扫所有板、parents done→todo 自动促 ready、原子 claim、spawn worker。board=项目边界。HERMES_KANBAN_BOARD 钉死 worker。 | reference/cli-commands.md |
| **Profile-roster LLM 路由(decomposer+triage)** | 原生现成 | **这就是 Hermes 原生路由器**:路由面=profile description(`hermes profile describe`),非独立 router 模块。auto_decompose 默认 on(≤3/tick),unknown 落 default_assignee。印证 OC「roster description 即路由面」。 | features/kanban.md, reference/profile-commands.md |
| **delegate_task(回合内 fan-out)** | 原生现成 | 默认 3 并发,orchestrator 可嵌套(depth=1)。**同步、不持久**:parent 断→child 全杀。durable 用 kanban/cron。child context 须带全。 | features/delegation.md |
| **Goals(/goal Ralph-loop)** | 原生现成 | aux judge 每回合判 done/continue 自动续(20 turn budget)。 | features/goals.md |
| **Cron(60s tick)+ no-agent cron** | 原生现成 | durable 异步触发;每 run 全新 session、**skip_memory**、cronjob toolset 禁用。**必须显式 --board**。no-agent=脚本 stdout 即消息零 token。 | features/cron.md |
| **Webhook 平台** | 扩展点 | gateway HTTP(8644)事件→prompt-template→agent。仅 {field} 模板无条件逻辑;payload 攻击者可控须 sandbox。 | messaging/webhooks.md |
| **API Server Runs API** | 原生现成 | POST /v1/runs→run_id+SSE+stop+approval。webui 风格前端用这个。 | features/api-server.md |
| **AIAgent core loop(一类全平面)** | 原生现成 | 「One AIAgent serves CLI/gateway/ACP/batch/API」硬原则;平台差异在入口不在 agent。 | developer-guide/architecture.md |

**总结**:durable 跨边界=Kanban+dispatcher;回合内 fan-out=delegate_task;路由=profile description 喂 LLM decomposer。OC 已骑在上面。

## ② 联邦记忆 / 学习闭环

| 能力 | 现成度 | 官方姿势 | 路径 |
|---|---|---|---|
| **MEMORY.md(~2200char)+ USER.md(~1375char)** | 原生现成 | **硬字数上限、不自动 compact**(超限报错强制同回合 consolidate);session 起注入的**冻结快照**;write_approval 门。**印证 OC「大脑=有界索引非仓库」**。 | features/memory.md |
| **三层缓存 system prompt 装配** | config-only | prompt_builder.py/system_prompt.py 是**实现代码非配置面**——改它=fork。只能经 SOUL/MEMORY/USER/context-file/skills/config 定制。 | developer-guide/prompt-assembly.md |
| **Context file(.hermes.md>AGENTS.md>CLAUDE.md>.cursorrules,first-match)** | 原生现成 | OC 的 CLAUDE.md 已被原生消费(优先级 3)。**⚠️ .hermes.md/AGENTS.md 胜过 CLAUDE.md**。20k char 截断。 | features/context-files.md |
| **SOUL.md(身份)vs AGENTS.md(项目)分层** | 原生现成 | 跟你走→SOUL(per profile);属项目→AGENTS(per repo)。**原生强制 OC 两层记忆切分**。 | features/personality.md |
| **session_search(SQLite FTS5,含中文 trigram)** | 原生现成 | 有界 memory 之下的**无界免费召回层**(无 LLM ~15-50ms)。board 跨 profile / **sessions 不跨 profile**。 | sessions.md |
| **MemoryProvider plugin** | 扩展点 | **THE 官方联邦记忆/学习回流缝**:on_memory_write 镜像内建写入、sync_turn 给回合上下文。9 现成(Honcho/Mem0/Supermemory…),与内建并行**单选**。Honcho=多 profile 共享一个 user peer(1 user × N hand 建模)。 | features/memory-providers.md |
| **pre_llm_call hook** | 扩展点 | **唯一返回值有意义的 hook**:return {context} 追加到当前回合 user message(非 system prompt→保 cache、临时)。可叠加。**OC 跨工具记忆中途注入的缝**。 | features/hooks.md |
| **post_llm_call hook** | 扩展点 | 官方 sync-to-external-memory hook——**学习闭环回脑的 OC 缝**。 | features/hooks.md |
| **ContextEngine plugin** | 扩展点 | 替换有损压缩器(无损知识 DAG/LCM),单选。 | developer-guide/context-engine-plugin.md |

**学习闭环关键缺口**:cron/subagent/kanban session 全 **skip_memory**——只有人↔Hermes 交互轮 + background_review(~每 10 turn 造 skill)喂学习闭环。**闭合解=post_llm_call hook 或 bridge memory_write**。
**联邦缺口**:跨 profile MEMORY **不原生**(每 profile 隔离);跨 profile 只有 ① install-wide Kanban board ② 外部 memory provider(单选)。多源 fan-out 联邦非原生原语。

## ③ skill / team 能力管理

| 能力 | 现成度 | 官方姿势 | 路径 |
|---|---|---|---|
| **SKILL.md 声明式能力单元** | 原生现成 | 加能力**首选**(vs tool)。「能放进 reference doc 的就是 skill」。drop 进 ~/.hermes/skills/ 新 session 即活。 | developer-guide/creating-skills.md |
| **渐进披露(skills_list→skill_view)** | 原生现成 | session 起注 ~3k tok 索引;用时才加载全文;**用前零 token**。Skill=程序知识(how),Memory=事实(what)。 | guides/work-with-skills.md |
| **agent 自造/自改进 skill(skill_manage)** | 原生现成 | **Hermes 头牌「靠 skill 自我进化」**:解决复杂问题后提议存 skill(含 pitfall)→未来加载→复利。created_by:'agent' 打标。⚠️写到 per-profile ~/.hermes/skills/ 非 repo——复利须 commit 到 tap 或提进 repo。 | guides/work-with-skills.md |
| **Curator(后台 skill 生命周期)** | 原生现成 | 每 7 天管**仅 created_by:'agent'** skill:active→stale(30d)→archived(90d),aux-LLM 合并重叠;**永不删**。**OC「idle 能力下线/skill 治理」的原生答案——骑它别自建 GC**。 | features/curator.md |
| **多源 skill 发现+安装(tap/hub/GitHub/well-known/raw)** | 原生现成 | **直击 OC「定期扫开源 skill 集成」**:`hermes skills tap add owner/repo`、Skills Hub、/.well-known/skills/index.json(开放标准)、raw URL。`hermes skills {search,install,publish,browse,tap add}`。 | developer-guide/creating-skills.md |
| **Skill 安全扫描 + 信任分级** | 原生现成 | hub 装的过扫描器(数据外泄/注入/破坏命令);trust: builtin/official/trusted/community。**community 的 dangerous 硬阻断(--force 也不行)**。**OC 扫开源骑这个门别绕**。 | developer-guide/creating-skills.md |
| **Blueprints(skill 即定时自动化)** | 原生现成 | blueprint skill→装时**建议** cron(绝不静默调度)。OC 的 intel/scout 周期工作流可打包成可分享 blueprint-skill。 | developer-guide/creating-skills.md |
| **Profile distributions(整 agent=git repo)** | 原生现成 | 打包 SOUL+config+skills+cron+mcp.json,`hermes profile install <url>`;update 保留 installer 的 memory/auth。**OC oc-revolution 已用**。 | profile-distributions.md |
| **172 bundled+optional skill 库** | 原生现成 | OC 免费继承的起步库(autonomous-ai-agents/mcp/devops-kanban/watchers/page-agent…)。 | skills/bundled/, optional/ |
| **kanban-orchestrator/worker skill** | 原生现成 | 原生分解+路由 playbook:先 `hermes profile list` 发现真 profile(dispatcher 静默丢 unknown);parents=[...] 门控依赖。 | skills/bundled/devops/ |

**官方姿势**:Skill 系统 = **原生、免 glue 的能力累积引擎**。OC team/skill 治理全骑原生(skill_manage 自造 / curator 生命周期 / tap+hub+well-known 多源 / 扫描器信任门)。

## ④ 工具/手接入与驱动

| 能力 | 现成度 | 官方姿势 | 路径 |
|---|---|---|---|
| **MCP(connect-to + serve-as)** | config-only | **接 N 异构工具账号首选缝,零 Python**:config.yaml mcp_servers(stdio/HTTP/SSE),自动注册 mcp_<server>_<tool>。OAuth2.1 PKCE/mTLS、per-server include/exclude、热重载。`hermes mcp serve` 反向暴露 Hermes 为 MCP。**OC lark/brain/a-* 已用**;per-server OAuth=原生多账号凭证隔离。 | features/mcp.md |
| **Gateway 消息适配器(27+ 平台)** | 原生现成 | 单 gateway 同时跑 27+ bot(**Feishu/Lark/DingTalk/WeCom/Weixin/QQ 全一等公民**)。per-chat session、allowlist、DM pairing。circuit breaker。 | messaging/index.md |
| **Feishu/Lark 适配器** | 原生现成 | 官方 lark-oapi SDK，**websocket 模式**(无公网 URL)。交互卡片→/card 命令事件(=审批 HITL)、文档评论回复、会议自动入、bot-to-bot(**显式支持 A2A 编排**)。一个 app_id 只绑一个实例。**OC lark_notify.py 是薄通知;原生适配器更富双向(卡片/审批)**。 | messaging/feishu.md |
| **hermes send(零 LLM 派发)** | 原生现成 | ops/cron 推状态无 agent loop。**但 Feishu 是 plugin platform→`hermes send --to feishu` 须 live gateway**(OC lark_notify.py 存在的原因)。 | reference/cli-commands.md |
| **Tools/toolsets + 远程 terminal backend** | 原生现成 | 70+ 工具/~28 toolset per-platform 启停。terminal backend: local/docker/ssh/modal/daytona(远程隔离 executor)。**PTY 模式=原生驱动 Codex/CC 等编码 agent**。check_fn:缺 creds 工具静默消失。 | features/tools.md |
| **Tool Search(大目录渐进披露)** | 原生现成 | 工具 schema 超 context 10% 时换 3 bridge 工具(BM25 按需加载)。**1:N 时 N 账号挂多 MCP→保住每回合 token 有界**。 | features/tool-search.md |
| **autonomous-ai-agents skill(手驱动 playbook)** | 原生现成 | 教 Hermes 经 terminal 委派编码给 claude-code(print/tmux PTY/JSON 抽取/session 续/parallel/cost 旋钮)、codex、opencode。**OC 外部手的原生形态,但缺 async+run-id guard+memory 回流→仍是 brain-mcp glue**。 | skills/bundled/autonomous-ai-agents-claude-code.md |
| **长尾 SaaS skill** | 原生现成 | watchers(轮询 RSS/JSON/GitHub 去重→cron)、page-agent(页内 DOM agent)、170+ 集成 skill、browse.sh tap(200+ 站点浏览器自动化)。**直击长尾 SaaS 驱动**。 | skills/optional/ |
| **API Server / ACP / TUI-gateway RPC** | 原生现成 | 都驱同一 AIAgent。**TUI-gateway RPC 控制最全**(steer/branch/compress/spawn_tree/delegation.status/reload.mcp)。`/model` 各面热切。 | developer-guide/programmatic-integration.md |
| **Platform/Image/Video/Web-search/Model provider plugin** | 扩展点 | register_platform 一调接 ~20 集成点;媒体/搜索/推理后端;drop 目录覆盖同名内建。 | developer-guide/adding-platform-adapters.md |

**官方姿势**:接 N 工具=**MCP(config 零 Python)**;接 comms 手=**27+ gateway 适配器(Feishu 一等)**;驱动 agentic 手=**PTY + autonomous-ai-agents skill**;无 API 长尾=**watchers/page-agent/browse.sh skill**。

## ⑤ 扩展点(OC 在哪挂 glue)

| 扩展点 | 接口 | OC 用途 | 路径 |
|---|---|---|---|
| **General plugin** `~/.hermes/plugins/<name>/` | register_tool(+override/check_fn)/register_hook/register_command(/slash)/register_cli_command/register_skill | **OC 主薄-glue 面**:brain-mcp 等价工具、治理 hook、路由工具——不 fork core。handler 返 JSON、不 raise、收 **kwargs。 | guides/build-a-hermes-plugin.md |
| **pre_llm_call hook** | return {context} 追加当前回合 | **联邦记忆/RAG/guardrail 中途注入**(保 cache)。 | features/hooks.md |
| **post_llm_call hook** | 回合后同步 | **学习闭环回脑**(推回 brain memory_write)。 | features/hooks.md |
| **pre_tool_call / pre_approval_request hook** | pre 可 **BLOCK** 工具;审批升级 | **HITL 治理硬门**——否决工具、策略执行、升级。**identity 封号红线挂这里=确定性硬门**。 | features/hooks.md, security.md |
| **MemoryProvider plugin** | on_memory_write/sync_turn/prefetch + 自有工具/CLI;单选 | OC brain-owned 联邦记忆权威(写回 hermes-home)。 | developer-guide/memory-provider-plugin.md |
| **Platform adapter plugin** | register_platform 一调接 ~20 点 | 加新 comms 手;plugin 路径零 core 编辑。 | developer-guide/adding-platform-adapters.md |
| **Model provider plugin** | register_provider;用户 plugin 覆盖内建 | 重指/替换 provider 不 fork(私有/staging)。 | developer-guide/model-provider-plugin.md |
| **ctx.llm(plugin 带外 LLM)** | complete_structured(typed JSON+schema);host 拥有 creds;fail-closed | 廉价路由/分类/triage 侧调用,plugin 不见 token。 | developer-guide/plugin-llm-access.md |
| **Dashboard plugin(theme/UI/FastAPI route)** | YAML theme / IIFE JS slot / /api/plugins/<name>/ | **org-chart/budget/治理 HUD/运维面**;runtime drop-in 不 fork。**OC hermes-webui fork 映到这**。 | features/extending-the-dashboard.md |
| **Gateway/Shell hooks** | 生命周期(startup/session/agent step/command);shell=JSON-over-stdin 零 Python | 桥/notify hook、审计、门控。 | features/hooks.md |
| **secret_sources/(新 secret 后端)** | 一个 module + 一个 CLI handler | Vault/AWS-SM/1Password 做 N 账号密钥。 | secrets/index.md |
| **Custom skill tap / well-known index** | GitHub repo skills/<name>/SKILL.md | OC 策展能力库 / team-as-code skill 源。 | guides/work-with-skills.md |
| **pip entry point** `hermes_agent.plugins` | 分发任意 plugin | 把 OC glue 打包 pip。 | developer-guide/model-provider-plugin.md |

**官方姿势**:`~/.hermes/plugins/` register(ctx) 是**主 Python 扩展面**;记忆回流缝=pre_llm_call(注入)+post_llm_call/MemoryProvider.on_memory_write(回流);接工具=MCP(零 Python);加手=platform adapter;运维=dashboard plugin。**prompt_builder.py 改即 fork,违 glue-only**。

## ⑥ 多账号凭证 / 身份隔离 / 运维 / 不锁死

| 能力 | 现成度 | 官方姿势 | 路径 |
|---|---|---|---|
| **Profiles(一套实例 N 帽子)** | 原生现成 | profile=独立 HERMES_HOME。**state 隔离非文件系统 sandbox**——local backend agent 仍有全 FS 访问;真隔离靠 container/ssh backend 或独立 OS 用户。**精确对齐 OC「profile=帽子非 sandbox」**。board 跨 profile 共享;session/memory per-profile。 | profiles.md |
| **Web dashboard(:9119 机器级,全 profile)** | 原生现成 | sidebar profile 切换器管每个 profile 的 Config(150+字段)/API Keys/Sessions/Cron/Skills/MCP/Webhooks…。**OC 大脑的原生运维/admin 平面**。默认 127.0.0.1 无 auth;非 loopback 触发 auth 门。 | features/web-dashboard.md |
| **Credential pools(同 provider 多 key 轮换)** | 原生现成 | 429 重试后轮换/402 立即/401 refresh。fill_first/round_robin/least_used。自动发现 env+CC creds+PKCE。subagent/cron 继承 pool。 | features/credential-pools.md |
| **40+ provider 多模型热切** | 原生现成 | Nous/Anthropic/Codex/OpenRouter/Gemini/DeepSeek/Qwen/Kimi/GLM/**Tencent TokenHub**/Bedrock + 任意 OpenAI-兼容。`hermes model` vs `/model` 中途切。**直接服务「不锁死」——config.yaml 单一真相一行换**。OC cli-proxy-api/LKEAP 走 custom-endpoint。 | integrations/providers.md |
| **Fallback providers(跨 provider 故障转移)** | 原生现成 | 429/5xx/401 有序跨 provider 转移,turn-scoped。3 层韧性:cred pool→fallback→aux 链。 | features/fallback-providers.md |
| **11 个 auxiliary model slot** | 原生现成 | vision/compression/approval/title/curator/**kanban_decomposer**/triage_specifier/profile_describer/skills_hub/mcp 各独立可换廉价模型。**路由质量可经换 kanban_decomposer 模型调**。 | configuring-models.md |
| **Secrets manager(Bitwarden,可插)** | 扩展点 | 一个 BWS token→N per-provider key 中央轮。加 Vault/AWS-SM=secret_sources 扩展点。 | secrets/index.md |
| **per-MCP-server OAuth/mTLS** | 原生现成 | token 在 ~/.hermes/mcp-tokens/<server>.json。**MCP 工具的原生多账号凭证隔离**。 | reference/mcp-config-reference.md |
| **Security & governance(7 层)** | 原生现成 | 危险命令审批(manual/smart/off)、硬线 UNRECOVERABLE_BLOCKLIST(rm -rf,--yolo 也挡)、gateway allowlist+DM pairing、cron_mode、Tirith+SSRF、env-var passthrough 控制、容器硬化。**approvals.mode + pre_tool_call/pre_approval_request hook=原生 HITL 原语**。 | security.md |

**官方姿势**:身份隔离=profile(真隔离靠 container/ssh/OS 用户);多账号凭证=cred pool+per-MCP OAuth+Bitwarden+secret_sources;不锁死=config.yaml 单一真相+40+ provider 热切+fallback+11 aux slot;运维=:9119 dashboard 管全 profile。
**红线(OC MEMORY)**:订阅 OAuth 当自动化后端被封号——官方文档自身也对 Gemini-CLI/Anthropic-Max 订阅 OAuth-as-backend 标 policy-violation。OC 留在计量 provider(LKEAP)。

## 对 1:N:原生现成 vs 需 OC 自建薄件

**一句话**:Hermes 原生**几乎给全了 1:N 整条脊柱**(编排 Kanban、接手 MCP、comms gateway、能力 skill、身份 profile、模型热切)。OC 真正要自建的薄件只有 **3 类**:
1. **学习闭环回脑**(post_llm_call/MemoryProvider.on_memory_write + pre_llm_call 注入,因 cron/subagent skip_memory)。
2. **async 外部手桥 + run-id guard**(autonomous-ai-agents skill 是同步 shell-out,无持久/守卫)。
3. **roster/contract as-code 一致性**(跨机 git-contract、roster↔面板漂移 CI、skill 复利从 per-profile 提升进 repo tap)。

## glue-only 实现 1:N 最该复用的 5 个原生杠杆
1. **Kanban + 多板 dispatcher + profile-description 路由**(编排脊柱)。
2. **MCP(connect+serve)**=接 N 异构工具账号的零 Python 缝 + per-server OAuth 凭证隔离。
3. **pre_llm_call(注入)+ post_llm_call/MemoryProvider.on_memory_write(回流)**=闭合学习闭环。
4. **Skill 系统(SKILL.md + skill_manage 自造 + curator + tap/well-known 多源 + 扫描信任门)**=免 glue 能力累积引擎。
5. **Profile + distribution + dashboard + provider 热切**=身份/运维/不锁死。
