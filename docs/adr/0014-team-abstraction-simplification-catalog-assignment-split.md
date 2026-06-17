---
id: "0014"
title: "team 抽象简化:卸自治工厂遗骸 + 目录/分配分离(对齐一个脑·人驱动手·按 profile 打包)"
status: superseded
date: 2026-06-11
deciders: [founder, architect]
consulted: [dev]
informed: [qa, security, pm]
tags: [architecture, team, capability, simplification, profile, catalog, super-team]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 team 抽象简化会话(过度设计审查 + profile-unit 原则)"
trigger: "学完 Hermes 原生机制 + 拍板'按 profile 打包'后,审查 team 抽象有无过度设计/可简化"
supersedes: null
superseded_by: "0016"
depends_on: ["0007", "0009", "0012", "0013"]
related_to: ["0002", "0011"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0016](0016-radical-realignment-to-native-hermes.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0014. team 抽象简化:卸自治工厂遗骸 + 目录/分配分离

> **Y-statement**:在 team 抽象按"转向前的自治多 agent 工厂"(ADR 0002/0007)累积了复杂度、而
> ADR 0009 转向(一个 Hermes 脑 + 人在环 + 人驱动手 + 看板单写者)砍了野心却没砍机器、且即将
> **重建并扩大 super-team** 的背景下,我们决定 **(1) 卸掉多脑连接器 / A2A peer / MCP-pull peer 等
> 转向遗骸,(2) 把"能力目录"与"per-role 分配"分离**(目录保持分开且被复用,分配归一到 roster),
> 放弃"合并能力文件"和"按 capability×target 二维铺设"的过度通用,以达成与"一个脑 + 人驱动手 +
> 按 profile 打包"对齐的**最小模型**,接受需要一次性重排 roster + 配套微调 webui 的代价。

## Context and Problem Statement

重建史(见 `docs/research/learning-hermes-execution-model.md` Part 2 + ADR 0002/0007/0009)显示:team 抽象的
复杂度,大多是在 **ADR 0002/0007 的"自治工厂 + 以 OC 为中心的多脑"** 愿景下建的。**ADR 0009 转向**
回到 Hermes 为中心(一个脑、人触发手、单写者),**把野心砍了一大半,但当时建的机器没跟着砍** ——
于是留下三类过度设计:

- **A 类 · 死重(转向已推翻)**:ADR 0007 的"OC 连接者 / 以 OC 为中心多脑 / 执行器是同级 peer 经
  MCP-pull 自治拉卡 / A2A 外部 agent reserved"。残留在 `brain-mcp/server.py:228-251`、
  `team_tools.py:155-179`、`kanban_tools.py:199`、`selftest_multibrain.py`、`toolhands.yaml:74-80`。
- **B 类 · 规模超前**:ADR 0011 并发安全那套(语义重叠无银弹 / 资源锁 / 幂等 / worktree)、HITL
  L1–L4 自治棘轮 —— 解的是"N 个自治 agent 并发互踩 / 挣自治信任"的 ×10 规模问题,你现在 ×1。
- **C 类 · 铺太散**:同一件事("角色拿哪些能力")声明在 **两处**——`roster.skills`(Hermes 技能名,如
  `software-development`)**和** `plugins.yaml.roles`(CC 插件 slug,如 `wshobson/backend-development`)。

**用户拍板**(本会话):eval **留**;角色**只增不减**(下一步重建并扩大 super-team);A 类**先删**;
能力文件做**"目录/分配分离",不合并目录**。

**profile-unit 原则**(本会话另一拍板,见学习文档 Part 2):一切执行者 = 一个 profile(职业),技能包
**整包物化到一张椅子(执行器)**。这本身就是简化杠杆 —— 它把 ADR 0007 的 **capability×target 二维
铺设矩阵塌成一维 `profile → 座位`**。

## Decision Drivers

- **对齐转向后现实**:一个 Hermes 脑 + 人驱动手(bridge),不是自治 agent 群。
- **为 super-team 扩张优化**:目录(catalog)复用度随角色数线性上升 → 必须 DRY,不能 denormalize。
- **不碰承重核心**:bridge + run-id、`owns`/`does_not` 切卡、`/work`+subagent harness、7 硬门、
  roster 单一真相源、`spawn: leaf/orchestrator`、eval。
- **不破坏展示**:webui Team 面板只读 `roster.yaml` / `plugins.yaml` / `engines.yaml` / `routing.md` /
  `eval/eval-summary.json` 五个文件(`api/team_routes.py:24-30`,缺文件优雅显示空、不崩);kanban 看板
  读 `kanban.db`,与本 ADR 无关。**凡碰这 5 个文件,必须同步改 webui 两行(team_routes 字典 + team.js)。**

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A(选中)目录/分配分离 + 卸遗骸** | 概念最小;DRY 利于 super-team;不碰承重核心 | 需一次性重排 roster + 微调 webui | 低(分阶段,Phase 2 并入重建) |
| B 合并能力文件(揉成一坨) | 文件变少 | **概念没少,且 denormalize 杀复用**——50 角色时 marketplace URL 重复 50 次 | 反 super-team |
| C 维持现状 | 零改动 | 死重持续污染心智模型;两处声明持续漂移 | 中(扩 super-team 时放大) |

## Decision Outcome

**选 A**。"合并文件 ≠ 简化模型":4 个文件背后是 4 个正交概念(role / skill / tool / executor),已是
最小集,合成一坨只是糊住、不减概念。真正的简化是 **catalog vs assignment 分离** + 卸掉转向遗骸 +
用 profile-unit 把二维铺设塌成一维。

## Consequences — 落地条目(分三阶段,按风险排序)

### Phase 1 · A 类卸遗骸(本 ADR 即执行;doc + 外科式代码清理,零行为变更)
- [ ] ADR 0007 加状态横幅:**"连接者 / 多脑 peer / A2A"部分 superseded_by 0009 + 0014**;双身份只保留
      "积攒者(accumulator)",删"链接者(connector)/以 OC 为中心多脑"。
- [ ] 删 `toolhands.yaml:74-80` 的 `external_agents` reserved 段 + `team_manifest` 的 `external_agents`
      输出(`team_tools.py` 代码 `or {}` 兜底,安全)。
- [ ] 把 `brain-mcp/*.py` 注释里的"多脑 / MCP-pull peer / 连接者"改写成转向后现实:**人驱动手经
      bridge 执行;`my_work` = 人挑自己卡的只读查询,不是自治 peer 拉取**。
- [ ] **保留**(服务人驱动路径,不可删):`role_executor` / `roles_for_executor` / `list_for_roles` /
      `my_work` / `team_manifest` / `roster_query`。`selftest_multibrain.py` **重述**为"按 hand 路由 +
      人挑卡",不删覆盖。
- [ ] 跑 brain-mcp selftests 确认全绿。

### Phase 2 · 目录/分配分离(✅ 2026-06-11 已提前安全执行 —— 无损 diff 证明,clean-slate 重建前先把 schema 理干净)
- [x] 概念定:**catalog**(skill/tool/executor 各自目录,声明一次、被复用)vs **assignment**(每个
      profile 在 `roster.yaml` 一处声明 `skills[] / mcp[] / plugins[] / hand`,从目录里挑)。
- [x] `plugins.yaml` 退成**纯 marketplace 目录**(去掉 `shared` / `shared_engineering` / `roles` 三段)。
- [x] per-role 能力分配**全部进 roster**:`role.plugins`(角色专属)+ `defaults.plugins`(全局共享)+
      `defaults.division_plugins`(分部共享)。21 个 CC-hand 角色各加一行 `plugins:`,cto/chief-of-staff
      (hand:none)不加。
- [x] `toolhands.yaml` / `engines.yaml` 保持**纯目录**(未动)。`project.sh` 读 `roster.skills/mcp`(未变)
      生成 subagent frontmatter,**无需改**。
- [x] 配套改 webui(`vendor/hermes-webui`):`static/team.js` 的 `_teamPluginsFor` 改读 roster
      (`defaults.plugins`/`division_plugins`/`role.plugins`);marketplace 查询仍读 plugins.yaml。
      `api/team_routes.py` 仍读同 5 文件、**无需改**。`node -c` 语法过。
- [x] **无损验证**:迁移前抓 23 角色旧解析基线 → 迁移后用新逻辑(读 roster)重算 → **空 diff**。
      selftest team 19/19 · owns 16/16 · multibrain 9/9 · bridge 20/20;`gen-team.sh` 正常生成。
- 备注:原计划与角色重建一起做,但因有逐角色无损 diff 兜底,提前执行更稳——**超大 super-team 重建时
  直接在干净 schema 上写新角色**(一处声明 plugins,plugins.yaml 只增 marketplace)。

### Phase 3 · 座位校验 + B 类归档(后续)
- [ ] **座位校验器**:每 role 的全套 skill 的 `targets` 交集必须含其 `hand`;空集=该 role 跨执行器=
      **响亮报错,必须拆成 per-executor 角色**(沿 commit 234e742"不静默裂库"风格)。
- [ ] `engines.yaml` 升级成显式 **支持+物化矩阵**(`supports: [mcp, skill-kind]` + `installed: bool`);
      projector 只物化"座位已装"的角色,未装的(codex)**响亮列为 pending**,不藏注释里。
- [ ] **B 类归档**:ADR 0011 并发那套 + HITL L1–L4 棘轮,文档标"休眠,规模到再启";**结论保留**
      (单写者 + 手只 report + 7 永久硬门)。**eval 保留**(用户决定,super-team 扩张需要路由校准)。

### 不动的承重核心(删了会出事)
bridge + run-id 守卫、`owns`/`does_not` 切卡、`/work`+subagent harness、7 硬门、roster 单一真相源、
`spawn: leaf/orchestrator` + cto 独占 kanban toolset、eval。

## Links
- Kanban: —(本会话直接决策)
- depends_on: 0007(被本 ADR 部分 supersede 的统一 capability + 连接者)、0009(转向,A 类死重的根因)、
  0012(owns 切卡,Phase 2 的分配载体)、0013(subagent,承重核心)
- related_to: 0002(成本/自治工厂愿景源头)、0011(B 类并发那套)
- 学习篇: `docs/research/learning-hermes-execution-model.md` Part 2(profile-unit + tool 浮/skill 座 + 座位规则)
