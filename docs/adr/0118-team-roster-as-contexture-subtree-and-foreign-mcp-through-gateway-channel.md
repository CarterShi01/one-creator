---
id: "0118"
title: "Team roster 编译成 Contexture 子树；可集中的外部 MCP 统一经 agentgateway + 一个 Channels 回到 Tool 节点"
status: proposed
date: 2026-08-23
decision: "Team 的 37 个 Role 由一个数据驱动的 Contexture Role 子类在构造期从 roster.yaml 建成子树，角色与技能不再作为文件物化到各手；可集中的外部 MCP 叶子全部经 agentgateway 的 per-profile 路由暴露，oc_app 用一个 Channels 句柄连它并把收窄后的目录 re-export 成 Team 角色名下的 Tool 节点；必须与工作树同机的 MCP（serena、codebase-memory）留在手侧原生注册，由 host 持有 grant。按变更频率切分：谁存在进树（周级，重编译 5ms + 重启进程），谁被允许留在 invoke（日级，全活，不碰树）。Distribution 收缩成只分发身份与授权的 stub。"
why: "Team 今天在两个平面上各有一套 role/skill 系统：Contexture 里 15 个域 Role + 1 个 Skill，YAML 里 37 个业务 Role + 30 个 Skill，后者靠自建的 compile→render→package→apply 管线投影到三个 runtime 的原生格式。这正是 Contexture ADR 001/003/005 依次删掉的那条路。同时，per-role 收窄外部工具目录这件事已经由 agentgateway 在网络层做到了（ADR 0044/0047/0060），但它只覆盖 http 叶子，且生成器在 team/ 退役后已经跑不起来、CI 闸的 paths 也已失效。Contexture v0.6.0 把 Channels 升为带生命周期的一等对象，文档范例就是连一个 gateway——ADR 003 当年拒绝的是「框架自己当代理」，并明确写下代理是 a real design、if one is ever wanted it starts from this smaller core。把代理放在 agentgateway、把接缝放在 Channels，可用性/延迟/故障传播/凭据托管四项落在为此而生的组件上，框架保持声明框架，而 ADR 003 列为 genuinely lost 的 per-role subsetting 被拿回来。"
design_refs: ["team", "distribution", "external", "progressive-disclosure"]
deciders: [founder, architect]
tags: [architecture, team, contexture, distribution, agentgateway, progressive-disclosure]
depends_on: ["0044", "0047", "0050", "0060", "0117"]
---

# 0118. Team roster 编译成 Contexture 子树；可集中的外部 MCP 统一经 agentgateway + 一个 Channels

> **一句话（Y-statement）**：在 Team 同时维护「YAML 里 37 个业务角色」和「Contexture 里 15 个域角色」
> 两套 role 系统、并用自建编译链把前者投影到三个 runtime 的处境下，面对角色维度在执行面被摊平、
> 外部工具收窄只覆盖 http 叶子、以及 team/ 退役后生成器与 CI 闸双双失效的问题，我们决定
> **让 roster 在构造期编译成一棵 Contexture 子树、让可集中的外部 MCP 统一经 agentgateway 由一个
> Channels 回到 Tool 节点、并按变更频率把「谁存在」和「谁被允许」分到树与 invoke 两侧**，
> 放弃「继续用文件物化角色与技能」和「让 Contexture 自己当 MCP 代理」两条路，
> 以达成单一真相源、per-role 全覆盖收窄、凭据集中托管与随手数增长为零的接入成本；
> 接受 roster 变更需要重启 oc-app 进程，且与工作树同机的 MCP 永远不进网关。

---

## 1. 决策

### 1.1 roster.yaml 在构造期编译成 Contexture 子树

一个 `TeamRole(Role)` 子类，构造函数读 roster + catalog，跑现有 `resolve_resources`，
把每个角色建成一个 `Role` 挂进 `children`。**没有「每个角色一个源码类」这回事**——
Contexture ADR 013「构造函数即声明」允许构造期从数据建成员，`Contexture.roots` 收的是
零参类工厂，类内部读什么是它自己的事。

实测（`one-creator@0ba610c5` 的 roster，`contexture@ff8f443`）：

```
compiled nodes        : 38            build time     : 4.9 ms
sample refs           : team/architect, team/cto, team/team-consult
open("team")          : 8652 bytes    open("team/architect") : 390 bytes
rebuild after upsert  : 4.9 ms        old index untouched    : True
```

判据用框架自己的：Contexture 的 `Role` 定义是 *a responsibility boundary composed from
roles, skills, and tools*；oc-goal case study 定的反例是 *a row of data is not a
responsibility boundary*。Team 角色有路由描述、有装备、有明确的「不做」边界，是前者；
它们由人撰写而不是由数据累积，数量在 O(10¹)，不会把数据规模灌进路由面。

### 1.2 角色正文与技能正文不再物化到手

30 个 `skills/*.md`（101 KB）与 39 个 `roles/*.md`（120 KB）停止随 release 装机，
改为 Skill 节点的 `instructions`，只在 `contexture_open` 时到达。
**这条与「省 token」无关**——Claude Code 的 skill 本来就按 frontmatter 渐进披露。
它买的是三样：删掉一整条为了三份拷贝保持一致而存在的编译链；skill 第一次有了作用域
（今天 CC 的 `skills/` 对所有 subagent 扁平共享）；多接一只手的成本从
「一个 target 描述符 + 一个 renderer 分支 + 一个 lifecycle adapter」降到 `mcp add`。

### 1.3 可集中的外部 MCP 统一经 agentgateway，由一个 Channels 回到 Tool 节点

```
外部 MCP 叶子 ──► agentgateway ──► 一个 Channels 句柄 ──► Team 角色名下的 Tool 节点
   (叶子服务)     per-profile 路由     框架管生命周期        渐进披露 + invoke 时鉴权
                  + mcpAuthorization
```

三层各管一件，边界用 Contexture 自己的 ADR 划：

| 层 | 负责 | 依据 |
|---|---|---|
| agentgateway | 可用性、延迟、故障传播、**凭据托管** | Contexture ADR 003 点名的四项，本就是它的本职 |
| `Channels` | 连接的生命周期（`open`/`enter`/`close`） | `core/model/channels.py`：*what a capability reaches outside its own process* |
| Role / Tool | **披露**（哪个角色看得见）+ **鉴权**（`invoke` 查 principal/squad） | Contexture ADR 011：决定调用者能做什么是 business 的 |

这不是绕过 Contexture ADR 003。该 ADR 拒绝的是**框架自己当代理**，并写明
*The one shape that would have restored the teeth is a proxy … That is a real design*，
以及 *Any proxy or gateway capability. If one is ever wanted, it starts from this smaller core*。
本决策把代理放在框架之外，接缝用框架自己提供的 `Channels`。
ADR 003 列为 *genuinely lost* 的 **per-role subsetting of a foreign catalog** 由此拿回。

### 1.4 与工作树同机的 MCP 永远不进网关（命名例外）

**判据：这个工具是不是必须和被操作的工作树在同一台机器上。**

| 资源 | transport | 去向 | 理由 |
|---|---|---|---|
| context7 · playwright · lark · dify | http | 网关 | 已在网关 |
| **github-mcp** | stdio（`docker run` 包的远程 API 客户端） | **迁网关** | 集中后 PAT 不再分发到每只手 |
| figma-context · a11y-mcp | stdio（API 后端） | 迁网关 | 同上 |
| **serena · codebase-memory** | stdio | **留手侧** | roster 自己写明「咬工作树，只绑代码在其本机的 CC 手」 |

留在手侧的那条线，host 拥有 grant，收窄用各手原生能力
（CC 的 subagent `tools:` frontmatter、Codex 的 `enabled_tools`、Hermes 的 per-profile `tools.include`）。
**这条不被本决策取代，是它的补集。**

### 1.5 按变更频率切分：树管「谁存在」，invoke 管「谁被允许」

| 变什么 | 频率 | 是树的形状吗 | 需要重启吗 |
|---|---|---|---|
| 加/改/下线角色、改描述、改装备绑定 | 周级 | 是 | 是（重编译 5 ms + 进程重启数秒） |
| **squad：某项目启用了哪些角色/装备** | 日级，按项目按人 | **不是，这是鉴权** | **否，全活** |

依据是 Contexture ADR 016 重切 `server` 时用的同一条判据——按**发生频率**切，不按对象归属切。
squad 落在 ADR 011 划给 business 的那一格，在 `invoke` 里查 `current_principal()`，
`controllers/role.py:9` 的 `_project_scope` 已经是这个形状。

### 1.6 Distribution 收缩成只分发身份与授权

装到手上的从「平均 3 KB 的角色正文 + 全量技能」缩成十几行 stub：

```markdown
---
name: architect
description: <短描述>
model: <roster 声明的型号>              # 今天在投影时被丢掉，补上
tools: [<留在手侧的第三方 mcp，按角色收窄>]   # 今天没有，补上
---
你是架构师。先 contexture_open("team/architect") 读取完整职责与程序。
```

**关键性质：装机内容不再随知识增长。** 今天加一个技能要重编译、重渲染、重打包、重装机、过漂移闸；
之后加一个技能是树里多一个节点，装机侧零字节变化。

---

## 2. 为什么 / 取舍

### 2.1 促成本决策的两处事实更正

**① 现状比先前评估的好：`mcp_grants` 是被执行的。** 早先只追 `distribution/` 一条线得出
「5 个角色的精确权限声明一条都没到达运行时」，是错的。
`external/gateway/agentgateway/config.yaml` 里 frontend 的 12 个 playwright 工具名
逐条落在 route 级 CEL 规则上，14 条 `/<profile>/mcp` 路由，per-role 收窄早在跑。
**本决策是把这条已经验证的线补全并接进 Contexture，不是从零建。**

**② 现状比先前评估的差：这条线现在是断的。** 三项实测：

- `gen-gateway-config.py --selftest` → `ModuleNotFoundError: No module named 'resolver'`
  （第 27 行仍 `sys.path.insert(REPO/"team")`，`team/resolver.py` 在 `120699b1` 被删）；
- `.github/workflows/team-roster-validate.yml` 的 `paths` 仍监听 `team/core/**` 与
  `agent-profile/**`，**两个目录现在都没有任何 git 跟踪文件**，改 roster 不再触发该 workflow；
- 14 条路由里只有 1 条有工具级授权，缺的那批共同原因是
  `leaf_mcp_endpoints` 要求 `transport == http`，而 5 个声明 `mcp_grants` 的角色里 4 个绑 github-mcp（stdio）。

**不幸中的万幸**：按当前 roster 重算一遍生成结果，与磁盘上的 `config.yaml`
**缺失 0 条、多余 0 条、授权漂移 0 处**。生成器修好后应产出字节相同的配置——这正好是一个免费的回归基准。

### 2.2 考虑过并放弃的

| 选项 | 放弃理由 |
|---|---|
| **Team 拆成独立 MCP server** | ref 是一棵树里的路径，拆了就永久失去 `Skill.uses` 跨分支引用；`planning.py:25` 的 assignee 校验与 `work_execution/controllers/role.py:73` 的角色→手放置会从进程内调用变成写路径上的两个网络依赖；`instructions.py` 的 `ROSTER_BUDGET=1200` / `INSTRUCTIONS_LIMIT=2048` 是按 server 分的，两个 server 抢同一只手的开场预算；而拆 server 想要的隔离，一个 root 就够——*the manifest names the doors, never the rooms* |
| **让 Contexture 自己代理外部 MCP** | Contexture ADR 003 已量化删除（2027/5613 行），理由是会把声明框架变成要为可用性、延迟、故障传播、凭据托管负责的基础设施组件。agentgateway 已经是那个组件 |
| **继续用文件物化角色与技能** | 就是 Contexture ADR 001/003/005 依次删掉的那条路：*A generated file is a copy. Contexture serves the answer instead, so there is nothing to drift* |
| **把 squad 也编进树** | 日级、按项目按人变化的东西进树 = 每次开关都要重启；且 Contexture 明确不做按调用者过滤可见性（*a caller who cannot run a capability can still see its card*）。squad 是鉴权，归 invoke |

### 2.3 重启不是重新部署

`docker-compose.yml` 里 oc-app 挂载 `./oc_app:ro` 并 `restart: unless-stopped`，
roster.yaml 就在这个挂载内。改 roster 的完整代价对比：

| | 今天 | 本决策之后 |
|---|---|---|
| 1 | `team_upsert` 写 YAML | `team_upsert` 写 YAML |
| 2–5 | 重编译 AgentProfileRelease → 重打包 → **每只手** `oc sync` → 每只手还得开新会话（三个 target 的 `session_refresh` 全是 `unsupported`） | — |
| 6 | 重生成 agentgateway config + 重启网关 | 重启 oc-app（数秒，不重建镜像） |
| 7 | 手侧看到 | **下一次 `contexture_open` 就看到** |

第 6 行今天本来就在环里。本决策不新增重启，删掉的是 2–5。

---

## 3. 后果

**好**

- Team 从两套 role/skill 系统收敛成一套；`resolve_resources` 的 selector 引擎从「运行时的门」变成「造树的规则」，语义更纯，代码不动。
- per-role 收窄从 5/37 覆盖（且只 http 叶子）走向可集中叶子的全覆盖。
- GitHub PAT 等凭据从「分发到每只手」收回到网关一处托管。
- 第三方 MCP 的 schema 变更只在网关一处适配。
- 装机内容不再随知识增长；多接一只手 ≈ `mcp add`。

**坏 / 代价**

- roster 变更需要重启 oc-app 进程；`ContextureServer` 的类文档明确 *There is no method here that could add a node to a graph that is already being served*，热换树是结构性禁止的，不要试图绕。
- 网关成为可集中外部工具的**单点**。需要健康检查与降级策略；本决策不解决它，只承认它。
- serena / codebase-memory 永久保留第二条路径，Distribution 不能因此宣称「不再分发能力」。
- 角色卡对任何连上来的 caller 可见（框架不提供可见性过滤）。roster 描述里不得含敏感信息。
- `/team` 这条 slash command 的归属（保留 spec 文件 vs 迁成 Contexture `Prompt`）**不在本决策内**，先双轨。

**需要承重验证的唯一假设**

> agentgateway 能否托管 stdio target（以 github-mcp 为样本）。
> 能 → 1.3 全量成立；不能 → 1.3 缩到只覆盖 http 叶子，github-mcp 一线的收窄回落到 1.4 的手侧路径。
> 本 ADR 无法在仓库内验证——`external/gateway/agentgateway/` 只 vendored 了 compose 与 config，没有网关源码。

**与在飞计划的关系**

`docs/briefs/final-architecture-migration-cleanup-execution-plan.md` 的 Wave 5 第 1 步
（`squad_get/set` 拆成 Project capability selection + Team resource refs + Distribution materialization）
与 Wave 6 第 4 步（Team projector 进入 Team/Distribution 边界）是本决策的落点。
Wave 6 关于「出现至少三个真实重复点后再引入很薄的 `BusinessRole(Contexture Role)`」的约束继续有效：
本决策建的是数据驱动的 `Role` 实例，不是新基类，不持 Field/Store/Manager/reflection。

**改了哪些设计章节（= `design_refs`）**：`team`、`distribution`、`external`、`progressive-disclosure`。
`docs/design/2-citizens/team.md` 当前整篇过时（仍指 `team/manager.py`、`team/resolver.py`、
`team/core/roster.yaml` 三个已不存在的路径），accept 的同一个 PR 必须重写它。

**执行计划**：[`../briefs/team-contexture-subtree-and-gateway-execution-plan.md`](../briefs/team-contexture-subtree-and-gateway-execution-plan.md)
