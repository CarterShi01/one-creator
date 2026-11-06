---
doc: reference
title: "正交层 + 编排 + 自动化 — 一份给'超级个体'的心智模型"
status: external-package
summary: "一份给'超级个体'的心智模型"
last_reconciled: "2026-07-03"
---

> 📌 **活参考(非现状权威)。** 仍在用的菜单 / 仍成立的机制参考;系统**现状**以 [`design/`](design/) 为准,历史调研在 [`research/`](research/)。

# 正交层 + 编排 + 自动化 — 一份给"超级个体"的心智模型

> 本文 = 把"Hermes 的正交管理层、开源经验怎么嫁接、固定流程在哪定义、怎么动手理解"一次讲清。
> 配套:[`role-team.md`](role-team.md)(角色机制调研)· [`role-team-setup.md`](role-team-setup.md)(立队手册)·
> [`workflow-playbook.md`](workflow-playbook.md)(三轮 deep-research 工作流合成)·
> [`nesting-subagent-vs-profile.md`](nesting-subagent-vs-profile.md)(嵌套/层级:subagent vs profile、delegate vs Kanban)。
> 本文是它们的**导览 + 心智模型**层。
>
> 维护约定:这是"概念对位"文档,不放操作步骤(步骤在上面三份)。概念有变 → 改这里;配方有变 → 改对应专文。

---

## 0. 一张总图(先看这个)

```
底座(永远 1 个)        Hermes 实例 = 整套常驻服务,不为任何项目重启
   │
   ├─ 项目轴(在哪干)    workspace = 当前工作目录(= 某个 repo,terminal.cwd)   每项目 1 个
   ├─ 角色轴(以谁的身份) profile   = 身份/记忆/skill/tool/凭证/模型 一整套       默认 1,换帽子才加
   └─ 协作轴(怎么交接)   Kanban    = 跨角色任务板(SQLite,所有 profile 共享)    每项目 1 块 board

   项目上下文(这是什么项目)= 各 repo 的 CLAUDE.md / roadmap   ← 不是第四根轴,是上下文载体
```

**三轴正交**:可任意组合——同一角色跨多项目、同一项目多角色协作。
出处:`role-team-setup.md:9`(三轴正交表)、`role-team.md:122`(4.1)。

---

## 1. 三轴 + 一座底座(澄清易混的层级)

| 概念 | 管什么 | 数量原则 | 关键澄清 |
|---|---|---|---|
| **Hermes 实例** | 整套常驻服务 | **永远 1 个** | "每项目一个实例"是头号反模式(杀掉跨项目复利) |
| **workspace**(项目轴) | 工作目录 | 每项目 1 个 | 切 workspace = 同一个脑换目录干活,不是开第二个脑 |
| **profile**(角色轴) | 身份 + 记忆 + skill + tool + 凭证 + 模型 | 默认 1,换身份才加 | ⚠️ **只隔离状态,不隔离文件系统**(issue #10376),不是安全沙箱 |
| **Kanban**(协作轴) | 跨角色任务流转 | 每项目 1 块 board | 交接 = 一行 SQLite,人和任何 profile 都能读改 |
| **CLAUDE.md / roadmap** | 项目上下文 | 每 repo 一份 | 上下文载体,**不是正交轴** |

> 可视化入口:**hermes-webui 看板**(http://127.0.0.1:8787),和 CLI(`oc chat`)**跑同一个脑**(`README.md:97`)。
> ⚠️ 这套里**没有 "hermes-studio"**;"看流程"看的就是这个看板。

---

## 2. 一个角色(profile)里,什么是"一套独立的"

`profile = 一个独立的 Hermes home`(`~/.hermes/profiles/<name>/`),自带一整套(`role-team.md:28`):

- `config.yaml` / `.env` / `SOUL.md`
- **memories / sessions / skills / cron / state DB**
- **独立的 model 选择、API 凭证、工具启用**

推论(回答两个常问):

- **skill / tool / MCP / A2A 是每角色一套独立的。** MCP、A2A 在 profile 的 `config.yaml` 里声明 → 也是 per-profile。给 backend 接的 MCP,architect 不会自动有。skill 建角色时可 `--clone` 复制基底,**复制后各归各管**,不是实时共享。
- **同一角色跨项目,复用同一套记忆。** 记忆按**角色**切,不按**项目**切。`architect` 无论在哪个项目,用的都是同一份 profile 记忆——这正是"别为每项目建专属 profile"的复利来源(`role-team-setup.md:18`)。

**两条记忆铁律**(`role-team.md:136`):
1. profile 之间**不共享**记忆(各自独立 memory 目录,不共享 USER.md/MEMORY.md)。
2. **项目细节不进 profile 记忆**——跨角色/跨项目共享的项目上下文走 **Kanban 板 + 项目 repo 的 CLAUDE.md**,不灌进全局 MEMORY(头号反模式)。

---

## 3. "别把项目细节塞进角色记忆"——由谁保证?

**目前没有引擎层硬保证。** 写记忆的决策权在 agent 自己手里(模型按系统提示自律),**没有分类器拦截**。靠四道软栏杆 + 人兜底:

| 谁 | 怎么保证 | 强度 |
|---|---|---|
| 系统提示 / 记忆规则(team/core/skills/oc-memory-tiering.md、SOUL.md) | 告诉 agent 只上浮跨任务高价值结论 | 软(会漂) |
| skill(kanban-worker 等) | 引导把交接写进看板/repo | 软 |
| `hermes-home/.gitignore`(`role-team-setup.md:86`) | 只**备份**角色定义,不备份 clone 的 memories | ⚠️ 只管备份,**不管写不写**;脏记忆照样落本地生效 |
| **你(人)** | 审角色记忆、删脏条目 | 唯一硬兜底,但事后 |

> 关键澄清:`.gitignore` **不是闸门**——它只决定推不推到备份,本地 profile 的 `memories/` 照写照用照污染。

**想从"靠自觉"升级成"有栏杆"**(按性价比):
1. **写入侧 hook**(唯一在写入时能拦的):memory-write 的 PreToolUse hook,出现项目名/路径/卡号就拦下提示。
2. **SOUL.md 里钉死**:每个 worker 显式写"我的记忆只存跨项目角色经验"。
3. **定期审计**:cron / `/loop` 周期 diff 各 profile MEMORY,挑疑似项目细节给你过目。

---

## 4. 开源经验怎么嫁接到正交层(核心)

**业界最佳实践(对抗验证后)**:别引入多 agent 框架(CrewAI/AutoGen/MetaGPT,净失败率 41–86.7%,`workflow-playbook.md:15`);可抄的是**方法论**而非框架——而那套方法论 Hermes **已 bundled**。核心方法论 = `obra/superpowers` 的 **plan → TDD → 每任务 fresh subagent → 两段 review → 自验证(把 app 跑起来)→ PR**(`workflow-playbook.md:69`)。

**开源资产按"高度"分解,各落一根轴:**

| 开源资产(高度) | 例子 | 落哪根轴 | 怎么接 |
|---|---|---|---|
| 方法论 / 流程 skill | superpowers、spec-kit、TDD、writing-plans | **角色轴(profile)** | skill per-profile;给 architect/backend/qa 各装相应 skill,换项目自动复用 |
| 执行层"手" | Claude Code(explore→plan→code→test)、Devin 式自验证 | **项目轴(workspace)** | worker 在 `/workspace/<proj>`(worktree)落地;CC 的 CLAUDE.md/hooks 接 repo 上下文 |
| 协作 / 编排模式 | Anthropic fan-out、critic-agent、auto-mode | **协作轴(Kanban)+ delegate_task** | 跨角色走 Kanban;角色内并行小任务走 delegate_task;critic 做成跑便宜档的 qa worker |
| 业务决策支持 | show-me-the-money、solo-founder-toolkit | **你(人)/ 轻量 skill,不自治** | 做成 skill/personality 辅你拍板,别 profile 化;抄结构别抄自报数字 |

**一句话:方法论上 profile,执行上 workspace,编排上 Kanban,经营留人。**

**嫁接铁律**(防破坏正交性):
- 方法论进 skill,不进记忆。
- **写操作单线,只读/调研才 fan-out**(并行 writer 会撕裂任务,`workflow-playbook.md:48`)。
- **用"验证"当门,不用"人"当门**(见 §5)。
- model tiering:便宜模型拆解、贵模型啃硬骨头;prompt caching 省 41–85%。

**三类处理**:① 已 bundled 直接加载(kanban-orchestrator/worker、subagent-driven-development、writing-plans、TDD、requesting-code-review,`workflow-playbook.md:65`);② fork 进来当 skill(spec-kit、solo-founder-toolkit);③ 只抄结构(show-me-the-money 的业务 OS 骨架)。

---

## 5. 全自动化的重点 = profile?——校准

**半对。** profile + skill 是地基(队伍的**能力**),但**"能不能全自动"由另一根东西决定:验证门。**

> 队伍再强,只要每张卡都得你点头(没自动门),就自动不起来。

把 HITL 往上撤的是 **L1→L4 阶梯**(`workflow-playbook.md:33`):用测试/编译/lint/CI/critic 当**自动门**替代人工审批,自治度从 ~20% 爬到 >40%。

| | 给你什么 | 缺了会怎样 |
|---|---|---|
| 构建 profile + 装 skill | 队伍的**能力** | 干得了活,但每步要你盯 |
| 搭验证门(CI/测试/critic) | 队伍的**自动化** | 队伍很强,你还是人肉审批 |

**两道闸永久留人**:merge、对外/花钱/删数据(auto 门 17% 漏报率是硬数据,`workflow-playbook.md:31`)。

→ 结论:**两个都要;"全自动化的重点"严格说是验证门,profile 是前提不是终点。**

---

## 6. 固定流程编排(PM→架构→开发→QA)在哪一层定义?

**Hermes 里它不是一个独立的"工作流定义"层**,拆成两件事:

**① 有哪些步 + 谁先谁后 = 看板上的卡片 + 依赖边(协作轴)** ← 流程的本体
orchestrator 拆卡并**标依赖**(`workflow-playbook.md:77`):架构卡依赖 PM 卡、开发卡依赖架构卡……dispatcher 只起**依赖已满足的 ready 卡** → 顺序靠依赖图自动卡出来,不是循环里写死。流程 = 看板上一张**卡片依赖 DAG**(数据)。

**② 谁产生这张图 = orchestrator + 其 skill + 项目 roadmap**
`kanban-orchestrator` skill 是**通用**的("怎么拆卡/派/标依赖"),**不含**具体配方;具体顺序从项目的 **`roadmap-phaseN.md`** 来(`workflow-playbook.md:91`)。默认下顺序是 orchestrator **每次临时推断**的。

**要"每个项目都固定走这套"——三种确定性递增:**

| 做法 | 流程写在哪 | 确定性 | 业界对位 |
|---|---|---|---|
| **roadmap 模板**(推荐起步) | 每项目固定列 PM→架构→开发→QA 四阶段 | 中(LLM 照读拆卡) | spec-kit |
| **kickoff skill(SOP)** | 把顺序作为显式步骤写进 skill | 较高 | **MetaGPT**(SOP 写进 prompt,`role-team.md:67`)——和此例一模一样 |
| **确定性脚本** | 程序化建出卡片 DAG,不让 LLM 拆 | 最高(代码) | LangGraph(flow = 图) |

**建议**:从 roadmap 模板起步(glue-only、保留灵活、跑顺再升级 kickoff skill / 脚本)。

接回正交层:
```
固定流程剧本 = roadmap 模板(项目轴,放 repo)
   ↓ orchestrator 读它,用 kanban-orchestrator skill(角色轴)拆
卡片 + 依赖边(协作轴/看板)= 流程本体
   ↓ dispatcher 按依赖起 worker
PM/架构/开发/QA 各 profile(角色轴)在 workspace 落地
```

---

## 7. 怎么"动手悟透"(给架构师思维的学法)

**看流程懂"怎么跑";戳边界才悟"为什么这么分"。** 在看板里一次只动一根轴,看什么跟着变:

1. **换 workspace = 同脑换目录**:同 profile,问"在哪个目录"→ 切 workspace 再问。脑/记忆不变,只地点变。
2. **换 profile = 换帽子**:切 profile,问"你是谁、记得什么"。身份/记忆/skill 全变 → 证明 skill/记忆 per-profile。
3. **同角色跨项目复用记忆**(最该亲手验):architect 在项目A 记一条经验;不换 profile 只切项目B,问它记不记得 → 记得。
4. **协作走看板**:建一张卡派给 worker,盯它被 dispatcher 起进程、跑、变 done。

---

## 8. 仍未定、待积累数据(三轮调研都点名)

1. **角色该独立 profile 还是同 profile 下命名 worker**:建议先同一批全局角色 profile 跨项目复用、凭证一致,真要换身份/模型/凭证才拆(`workflow-playbook.md:97`)。
2. **HITL gate 精确位置**:照 L1-L4,merge + 不可逆动作永久留人。
3. **Hermes Swarm 的 gated verifier 是否真降那 41–86% 失败率**:业界没测过,小规模试一张"加 verifier 卡"自己攒数据(`workflow-playbook.md:99`)。

---

## 附:一页速查

- **三轴正交**:workspace(项目)× profile(角色)× Kanban(协作);CLAUDE.md/roadmap 是上下文不是轴;Hermes 实例是唯一底座。
- **per-profile 一套**:skill / tool / MCP / A2A / 记忆 / 凭证 / 模型。
- **记忆按角色切**:同角色跨项目复用;项目细节进 repo+看板,不进 profile 记忆(无硬保证,靠纪律+人)。
- **开源嫁接**:方法论→profile,执行→workspace,编排→Kanban,经营→人。
- **自动化重点**:验证门(L1-L4),不只是 profile;merge/花钱/删数据永久留人。
- **固定流程**:剧本在 roadmap(项目轴)→ orchestrator+skill 拆成 → 看板依赖 DAG(协作轴)。
