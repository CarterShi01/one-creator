> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../../design/`](../../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 1:N 建模调研集;结论=Hermes 原生给全脊柱,OC 真薄 glue 只剩三类。

# OC 1:N 模型(官方文档校准版)

> **一脑 N 手 + 记忆复利** —— 一个 Hermes 脑编排 N 个异构工具账号,持跨工具使用记忆并复利。
> 综合自:[hermes-official-capability-map.md](hermes-official-capability-map.md)(WF2,官方文档权威底座)+ [research-synthesis-and-review.md](research-synthesis-and-review.md)(WF1,业界研究+对抗评审)。
> 方法:把 Hermes 当**能力底座**(它能做什么),不锚 OC 现状;Hermes 事实**以官方文档为准**(`reference/hermes-docs/`)。

## 0. 钉定的四约束(脊柱按这个搭)
1. 北极星 = **一脑 N 手 + 记忆复利**(路由任务到最合适工具 + 跨工具联邦记忆复利)。
2. 能力整合 = **混合**(跨工具长期复用的上浮归一 / 其余联邦引用)。
3. 工具驱动 = **分层**(MCP/CLI 自动 → computer-use/桥 → 纯手工只记忆+给指令)。
4. 范围 = **所有 SaaS/生产力工具**(含非 agentic、无 API 长尾)。

## 1. 头号结论(被官方文档大幅校准)

**Hermes 原生几乎给全了 1:N 整条脊柱。** WF1 凭源码猜读以为 OC 要自建一堆子系统(尤其 capability-engine);WF2 读官方文档证明:**收割 / 评估 / 治理 / 路由 / 接手 / 身份 / 不锁死 全是原生现成或官方扩展点**。

| 关切 | Hermes 原生(直接骑) |
|---|---|
| 编排 | Kanban + 多板 dispatcher + **profile-description 喂 LLM decomposer 路由** |
| 接 N 工具 | **MCP(connect+serve,零 Python)** + per-server OAuth 凭证隔离 |
| comms 手 | **27+ gateway 适配器,飞书一等公民**(websocket/卡片审批/bot-to-bot A2A) |
| 驱动 agentic 手 | **PTY + autonomous-ai-agents skill**(原生委派 CC/Codex) |
| 能力累积 | **SKILL.md + skill_manage 自造 + curator 生命周期 + tap/hub/well-known 多源 + 扫描器信任门** |
| 学习闭环缝 | **pre_llm_call(注入)+ post_llm_call/MemoryProvider.on_memory_write(回流)** |
| 身份/运维/不锁死 | profile + distribution + :9119 dashboard + 40+ provider 热切 + fallback + cred pool |

→ **OC 不该造能力累积引擎**:`hermes skills tap add` + Skills Hub + `.well-known/skills/` 就是"定期扫开源 skill 集成";原生**扫描器 + trust 分级**(community dangerous 硬阻断)就是安全门;**curator**就是 skill 生命周期 GC。OC 只需建一个**策展 tap**(自己的 GitHub skills repo)。

## 2. OC 真正要写的薄 glue 只有 3 类

官方文档逐项核对后,Hermes 帮不上、必须 OC 自建的薄件就这三块(其余全骑原生):

1. **学习闭环回脑** —— Hermes 的 cron/subagent/kanban session 全 `skip_memory`,只有人↔脑交互轮喂学习闭环。这是 OC「只用管道没用脑」的结构性根因。**闭合 = 写一个 `post_llm_call` hook / `MemoryProvider` plugin**,把手的高价值结论 `on_memory_write` 回流进 brain(hermes-home),并用 `pre_llm_call` 每回合注入跨工具记忆(非 system prompt,保 cache)。〔现有 reflux 改造成挂这两个官方缝,别再绕 :8642〕
2. **async 外部手桥 + run-id guard** —— 原生 autonomous-ai-agents skill 是**同步 shell-out**(parent 断则 child 全杀),无持久、无 run-id 守卫、无 memory 回流。OC 的 `brain-mcp/bridge.py` 补这一层(已 live)。
3. **as-code 一致性 glue** —— 原生只有 description,没有"声明↔现实漂移即红"的不变式。OC 自建:跨机 git-contract(单主机看板不跨机)、roster↔面板漂移 CI、把 `skill_manage` per-profile 自造的 skill **提升进 repo/tap**(原生写 per-profile 非 repo,复利会漏)。

## 3. 脊柱:一脑 N 手 + 记忆复利环路

```
                    ┌──────────────── 脑 (Hermes 单实例) ────────────────┐
 founder ─"做X"──▶ Triage ──▶ decompose(原生 aux-LLM:拆子任务 + 按         │
 (chat/飞书/Happy)            profile description 路由到 best-fit 手) ──┐   │
                                                                       ▼   │
                    ┌──── 共享看板 (单写者协调总线, 原生) ────┐            │
                    │ 派卡 assignee=角色名 · build_worker_context│            │
                    └──────────────┬──────────────────────────┘            │
                    dispatcher 60s tick 扫所有板 · 原子 claim · spawn worker  │
       ┌────────────────────────────┼───────────────────────────────┐      │
       ▼ L1 MCP-native   ▼ L2 CLI   ▼ L3 API/SDK   ▼ L4 桥/CU   ▼ L5 memory-only
    飞书/N个MCP工具    (gh/git)     (REST)        a-win/a-cu    纯GUI(脑生成SOP→人)
       │  CC/Codex 当 agentic 手:PTY/autonomous-ai-agents skill + [OC]bridge(async+run-id) │
       └─── 执行 → kanban_complete(写 handoff summary) ───┐         │ 人执行→回写
                                                          ▼         ▼
                    ┌──── [OC] 学习回脑(挂官方 hook)────────────────┐
                    │ post_llm_call / MemoryProvider.on_memory_write │  ← 这是关键薄件
                    │   → 写回 brain memory(绕过 skip_memory)        │
                    │ pre_llm_call → 每回合注入跨工具记忆(保 cache)   │
                    └────────────────┬───────────────────────────────┘
                                     ▼
        MEMORY/USER(全局,有界快照) · AGENTS.md(项目) · skill(procedural,curator 治理)
                                     │
                                     └─▶ 投影各工具本地 dotfile(.hermes.md>AGENTS.md>CLAUDE.md,可弃影子)
                                         + 下一轮路由先验(经 profile describe / kanban_decomposer aux slot)
```

**三段闭合**:① 进→路由(原生 decompose 按 description 选手)② 派→执行(看板派卡 + dispatcher spawn + 手按 driver ladder 执行)③ 回→复利(**OC 学习回脑 hook** 把经验写回脑 → 投影回手 + 喂下轮路由)。

## 4. 对抗评审的硬修正(必须先做,已并入)

WF1 的对抗评审抓到 6 个真问题,校准后的结论:

1. **路由不是"decompose 前插一层"** —— 官方文档确认:decompose 本身就是单 aux-LLM 调用同时拆+按 description 派。要加历史信号有两条干净路:① 经 `profile describe` 把成功率写进 description;② **换 `kanban_decomposer` aux model slot**(原生 11 个可换 aux 之一)。**不 patch `prompt_builder.py`(改即 fork)**。
2. **65-70%<门真因是角色重叠,不是缺历史** —— **先做零代码角色去重**(checkup 混淆矩阵合并 gtm/researcher 等),单独跑 gate 看能否过门,再决定要不要 history 信号。
3. **identity 封号红线 = 确定性硬门** —— 挂 `pre_tool_call` hook(原生可 BLOCK)+ 派卡处 assert:命中 cookie-impersonation 红线 tool 且目标层<L5 直接拒绝降级,**不经 LLM**。封号不可逆(oauth-shim 前科)。
4. **砍自建 capability-engine 安全门** —— 骑原生 skill **扫描器 + trust 分级**;OC 只建策展 tap + 人审上浮。
5. **reflux 别喂 USER.md 用户模型** —— 语义错配(手经验≠用户的话)。reflux 只喂 **skill/procedural 层**(可移植);用户模型深化交 **Honcho**(原生 MemoryProvider,多 profile 共享 user peer = 1 user × N hand)。
6. **TOOL 记忆别造新 LLM 分类的写路径** —— 先只做**读路径**(选中手时按 roster 注入该工具记忆,不给飞书手灌 CC 的);用 context-file(`.hermes.md`/`AGENTS.md` per workspace)+ skill(procedural)承载,写默认 project + 确定性规则(绑 tool endpoint→TOOL)。〔评审质疑"第三 scope 轴"伪正交,故先不急造〕

## 5. 修正后的路线图(高杠杆小工程优先)

| 阶段 | 做什么 | 全骑原生? |
|---|---|---|
| **P0(立即,小)** | ① identity 红线 `pre_tool_call` 硬门 ② 角色去重(checkup 混淆矩阵)再跑 gate ③ TOOL 记忆**读路径**(roster 注入收窄 + context-file 投影) | 原生 hook + 现有 checkup |
| **P1 学习回脑** | reflux 改造成 `post_llm_call` hook / `MemoryProvider` plugin(`on_memory_write` 回写 hermes-home + `pre_llm_call` 注入)——OC 最大缺口的唯一原生闭合缝 | 官方扩展点 |
| **P2 能力累积** | 建 OC 策展 **skill tap**(GitHub repo);`skill_manage` 自造的 skill 提升进 tap;定期扫开源用原生 `hermes skills search/install` + 扫描器门;周期工作流打包成 **blueprint skill** | 全原生(tap/hub/curator/scanner) |
| **P3 接长尾工具** | MCP 优先(config 零 Python);无 MCP 用 watchers/page-agent/browse.sh skill;封号红线→L5 memory-only + SOP 模板;tools.yaml 扩 driver_layer/identity_class 字段 | 原生 MCP + skill,OC 扩 yaml |
| **P4 富化** | 飞书双向卡片审批(起原生 gateway Feishu 适配器,替/补 lark_notify.py);运维 HUD(dashboard plugin);N 撞墙再上 tool-search/向量路由 | 原生适配器 + dashboard plugin |

**横切**:CI 不变式(roster↔description、tools.yaml↔可达性、skill↔上游 sha);大 fan-out 前 `df -h /`;LLM-judge/eval 用本地 cli-proxy-api(非 OAuth,红线)。

## 6. 留给创始人决策的开放问题
1. **学习回脑走 `post_llm_call` hook 还是完整 `MemoryProvider` plugin?** Provider 更重但拿到 on_memory_write/sync_turn/prefetch 全套 + 与 Honcho 并存(单选限制要权衡)。
2. **Honcho 用户模型要不要上?**(多 profile 共享 user peer = 1 user×N hand 建模)per-repo × git worktree 并发未实测,上前必测串味。
3. **能力上浮的自动度?** 联邦编目可全自动;**上浮归一(吃代码)保留人闸**(避免发散 fork + LLM-judge 误负)。
4. **飞书:保留薄 lark_notify.py 通知,还是起原生 gateway 适配器拿双向卡片审批?**(一个 app_id 只绑一个实例,要权衡与现有的关系)
5. **TOOL 记忆何时从"读路径 + context-file"升级到独立 scope 轴?**(评审建议先不造,等读路径不够用)
6. **cookie-impersonation 红线永久硬编码,还是留 identity_class override 旋钮?**(住宅 IP + 官方通道未来若成立)
