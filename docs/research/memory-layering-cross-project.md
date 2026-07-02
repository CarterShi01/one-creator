> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# 跨项目记忆分层 — 设计记录(deep-research 综合)

> 问题:一个 Hermes 大脑 + 一组复用 profile(architect/backend/orchestrator/qa…)跨多项目。
> profile 之间记忆隔离,但**同一 profile 跨多项目时记忆混在一起**(内置记忆扁平、按 profile 隔离、有字数上限,无 project 维度)。
> 已知一条路:项目记忆维护进项目仓。本文回答**另一条:在记忆层 scoping**,并给出两路如何配合。
>
> **方法**:一轮 deep-research(5 角度 / 20 源 / 89 claim → 25 条 3 票对抗核查 → 20 confirmed / 5 killed)+ 本地 Hermes 源码事实。
> 关联:[`CLAUDE.md` 记忆分层](../CLAUDE.md) · [[concurrency-kanban-worktree-first]] · [`notebook-learning-loop.md`](./notebook-learning-loop.md)。

---

## 0. 一句话结论

**两条路互补,不是二选一。** 而且你要的"记忆层解决"**Hermes 原生就给了机制,无需自研**:

> 内置记忆(always-active,跨 profile 共享层)＋ **可插拔 Memory Provider + `sessionStrategy=per-repo/per-directory`**(把同一 profile 的工作**按项目/目录自动切成不同 session**)＋ 项目仓 `AGENTS.md`(人类精选的项目决策快照)。

- **共享层**(技巧/偏好/跨项目约定)→ 留在 Hermes **内置 `MEMORY.md`/`USER.md`** + one-creator repo 声明的 skill/config。可移植性最高、零锁定。
- **项目作用域层**(自动累积的对话/事实)→ 由 provider 的 **per-repo session** 承载。换 workspace 干活,项目上下文不互相污染。
- **项目精选快照**(关键决策)→ 仍进**项目仓 `AGENTS.md`**(随代码走)。

⚠️ **没有任何现成开源框架"原生"提供"共享技巧层 vs 项目上下文层"的显式两分**(研究中三条这类主张被 0-3/1-2 否决)。本方案是用 **Honcho 的 workspace/peer/session + Hermes `sessionStrategy` 组合**出这个两分。

---

## 1. Hermes 原生支持(关键,web 查不到 + 文档确证)〔high, 3-0〕

- **可插拔 Memory Provider**:一次只激活 **1 个**外部 provider,**内置记忆始终并行** → 共享层天然由内置记忆兜底。已列 provider:**Honcho、Mem0、Supermemory、OpenViking、Hindsight、Holographic、RetainDB、ByteRover、Memori**。
- **`sessionStrategy` 配置 = 项目切片的官方机制**:
  | 取值 | 行为 | 对你 |
  |---|---|---|
  | `per-directory`(默认) | basename of `$PWD`,两个目录=两个 session | 按 workspace 目录隔离 |
  | **`per-repo`** | git root 名,子目录共享一个 session(回退 per-directory) | **最贴**:一个项目仓=一个 project session |
  | `per-session` | 每次调用全新 | 不累积 |
  | `global` | workspace 名,所有工作一个 session | 回到"全混"(不要) |

  → **`per-repo`(或 `per-directory`)就是"换 workspace 干活项目上下文不互污"的落地开关。**

来源:`hermes-agent.nousresearch.com/docs/.../memory-providers`(逐字)。

---

## 2. Honcho 参考 provider 怎么切「共享 vs 作用域」〔high, 3-0〕

Honcho 不在内置 MEMORY.md 里加 project namespace,而是靠 **workspace/peer/session 三轴**:
- **Workspace** = 共享层:同一 workspace 下**所有 profile 共享 user identity**;**user peer(人类)跨 profile 共享**;每个 Hermes profile 映射一个 **AI peer**(`hermes` → default;`hermes.<profile>` → 其余)。后端层面 Workspace 提供 *complete data separation*,是隔离不同工作负载的 namespace。
- **Peer** = workspace 内实体,记忆**跨该 peer 所有 session 累积**。
- **Session** = 会话线程,带 **session 专属记忆**;配 `sessionStrategy=per-repo` 即"每项目一个 session"。
- **检索时 scope 路由**〔3-0〕:peer 视角可 **global**(返回跨 session 的共有事实)或 **surgical/per-session**(返回该项目 working representation),并可按 search / token budget / summary 过滤 → 读取时把"共有事实"与"项目内上下文"分开取。

来源:Hermes memory-providers 文档 + `docs.honcho.dev/v2/.../architecture` + `honcho.dev` + `github.com/plastic-labs/honcho`。

---

## 3. 替代 backend 对比(要更强隔离/图谱时)

| backend | scope 模型 | 适合 | 可移植性 / 坑 |
|---|---|---|---|
| **Honcho**(推荐) | workspace / peer / session 三轴 + 软/硬 scope | 本场景最贴;共享+项目两层都能表达 | 中(自有 schema,但 session=项目语义自然)〔3-0〕 |
| **Mem0** | user_id / agent_id / app_id / run_id 四级,**null 默认隔离** | 实体级隔离强 | **无 project 原语** → 只能把项目硬塞进 run_id,语义错配;单记录只挂一个主实体(`user AND agent` 查询返回空);锁进 Mem0 一致化 schema(LLM 选 ADD/UPDATE/DELETE/NOOP),迁出要重抽取〔3-0〕 |
| **Zep/Graphiti** | `group_id` 把知识图谱切隔离 namespace,一实例多图 | **需要跨项目图谱关系**时 | **软约定非沙箱**:靠调用方传 group_id;有实证 bug(#1325 静默返空、#801、未指定回落 `default` 致跨 namespace 泄漏);跨 namespace 读需应用层聚合〔3-0〕 |
| **Letta/MemGPT** | memory block 按引用共享(一改全见) | **共享层**(技巧/偏好实时协调)强 | **不解决项目隔离**:block 是单一共享 namespace 非作用域 namespace,无 project 维度过滤;`project_id` 只是 Letta Cloud 计费容器〔3-0〕 |

→ Mem0/Graphiti 都把"项目"映射到**非 project 原生的维度** + 引入专有 schema,**可移植性低于"留项目仓 + 内置 MEMORY.md"**。

---

## 4. 落地建议(对齐你既有原则)

1. **共享层不动**:技巧/偏好/跨项目约定继续留 Hermes 内置 `MEMORY.md`/`USER.md`(always-active)+ one-creator repo 的 skill/config。**这就是你 CLAUDE.md 已定的"只有跨任务高价值结论上浮"那层。**
2. **开项目作用域层**:`hermes-home/config.yaml` 的 `memory.provider` 接 **Honcho**,设 **`sessionStrategy=per-repo`** → 每个项目仓自动一个 session,项目上下文自动累积且互不污染。
3. **项目精选快照仍进项目仓**:关键决策写项目仓 `AGENTS.md`(人类可读、随代码走)。**provider session = 自动累积侧;项目仓 AGENTS.md = 精选快照侧;互补。**

**两路关系(确认)**〔综合, medium〕:provider 路负责"自动累积的项目对话/事实",项目仓路负责"人类精选的项目决策"。落盘不同(内置/项目仓 = git 友好可移植文本;provider = 其 schema)。**叠加,不替代。**

---

## 5. 诚实边界 / 要实测的(别当成已验证)

- **没有 `hermes honcho setup` 这种专用命令**(此说法被 **0-3 否决**)—— 接 Honcho 走通用 provider 配置,不是某个一键命令。
- **软隔离要纪律**:Graphiti group_id / Mem0 null 默认都是**软约定无强制沙箱**(Graphiti 已有泄漏 bug)。这与你 CLAUDE.md "profile 是状态隔离非文件系统沙箱"的教训一致 —— **真隔离仍靠 workspace/cwd 纪律**。
- **per-repo × git worktree 未实测**〔open〕:你是 [kanban + worktree 并发](并发多项目默认 kanban+worktree)模型;`per-repo` 用 git root 名,**同一仓的多个 worktree 会不会被归并到同一 project session?** 切 worktree 时 session 如何映射?**上 Honcho 前必须实测这一条**,否则并发场景可能串味或漏隔离。
- **共享层 vs Honcho global representation 可能重复/冲突**〔open〕:内置 MEMORY.md 与 Honcho peer global 表征,注入系统提示时谁优先、字数上限怎么在两层分配 —— 需观察。
- **Honcho 文档为 v2(v3 已上线)**;`sessionStrategy` 文档化为 Honcho provider 的配置项(它是 Hermes 参考 provider,故对本方案成立)。
- 所有 backend 能力主张均来自厂商文档/官方 repo/论文(primary),**非独立基准** —— 性能/规模化未验证。
- **被否决(别再信)**:① MemTier 三层映射 shared/project(1-2)+ 其防污染 append-only(0-3);② 某"private/shared 两层"框架原生匹配本问题(0-3);③ Honcho 一键 Hermes 集成命令(0-3)。**结论:现成"两分"框架不存在,得自己组合。**

---

## 附:研究统计与来源

- **统计**:5 角度 · 20 源 · 89 claim → 25 条 3 票对抗核查 · **20 confirmed / 5 killed** · 综合 11 条发现。
- **主要来源**(primary):
  - Hermes memory-providers 文档 — https://hermes-agent.nousresearch.com/docs/user-guide/features/memory-providers
  - Hermes memory-provider 插件开发 — https://hermes-agent.nousresearch.com/docs/developer-guide/memory-provider-plugin
  - Honcho 架构 — https://docs.honcho.dev/v2/documentation/core-concepts/architecture · https://honcho.dev/ · https://github.com/plastic-labs/honcho
  - Mem0 entity-scoped memory — https://docs.mem0.ai/platform/features/entity-scoped-memory · 论文 https://arxiv.org/pdf/2504.19413
  - Graphiti namespacing — https://help.getzep.com/graphiti/core-concepts/graph-namespacing
  - Letta 共享记忆 — https://docs.letta.com/guides/agents/multi-agent-shared-memory · https://docs.letta.com/guides/agents/memory-blocks
  - MemTier(检索 scope 路由可借鉴)— https://arxiv.org/html/2605.03675v3
- **诚实边界**:preprint/厂商文档为主;无社区确证的"Hermes provider 接口做显式 project namespace"第三方实现 → 现状最稳是 Honcho `sessionStrategy`。
