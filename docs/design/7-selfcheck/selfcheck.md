---
doc: design
title: "自省 — 系统怎么知道自己没坏，谁来管它"
status: current
canon: selfcheck
owns: []
summary: "一条主线贯穿五档验证：声明与现实一旦对不上就编译失败。生成物带漂移门、每个模块带离线红绿例、端到端分三层、文档标准与注释纪律同样由机器守。默认档位不花钱。"
acceptance_questions:
  - "系统怎么发现自己的某处声明和实际代码对不上了？"
  - "验证一共分几档，哪些是每次改动都跑的、哪些是要花钱的？"
  - "端到端测试分几层，各自验什么？"
  - "每个业务模块的治理工具放在哪，为什么不集中？"
  - "文档和注释也被机器守吗，怎么守？"
last_reconciled: "2026-08-17"
---

# 自省

## 这一枝解决什么问题

这个系统里有大量"两份东西必须一致"的地方：声明与编译产物、文档与代码、契约与实现。
**人工保持一致在迭代快的时候一定会失败**——不是人不认真，是不一致的那一刻没有任何反馈。

所以这一枝只有一条主线：**把"两份东西对不上"变成一次编译失败。** 不是提醒，是红灯。

## 五档

| 档 | 是什么 | 什么时候跑 | 花钱 |
|---|---|---|---|
| 1 | **模块闸** — 十一道 CI 工作流，按改动路径触发 | 每次改动 | 否 |
| 2 | **漂移门** — 生成物必须已提交，源改了没重编就红 | 每次改动 | 否 |
| 3 | **离线红绿例** — 跟代码同目录的 144 份自检 | 每次改动 | 否 |
| 4 | **端到端** — 断言层 / 旅程层 / 全景层三层 | 按需 | 部分是 |
| 5 | **发布闸** — 打包、安装、升级、篡改、回滚的契约 | 发布前 | 否 |

**默认档位不花钱。** 一旦某一档需要成本或人工，它就会被跳过，而被跳过的检查等于不存在。

## 漂移门：生成物必须已提交

凡是"从源编译出来的东西"，都带一个 `--check` 模式：重算一遍，跟仓里的版本比，
不一致就红。

```bash
python3 domain/compiler/build_surfaces.py --check        # 公民公开面
python3 agent-profile/ops/check_drift.py              # agent 身份面
python3 brain-mcp/ops/compile-client-manifest.py      # 可调用工具清单
```

**这条门的作用是让"产物落后于源"无法安静地存在。** 没有它，一个人改了公民的操作
但忘了重编，下游会继续按旧清单工作，而所有测试都是绿的——因为测试测的是旧清单。

同一个思路也守着索引：设计文档的章节表由生成器产出并被 CI diff，
所以**"某一章不在索引里"物理上不可能发生**。

## 离线红绿例跟代码住在一起

144 份自检，散在各模块自己的目录里，不集中放在一个 `tests/` 下。

**判据是改代码的人会不会顺手跑它。** 放在同一个目录里，改完看一眼就跑了；
放在远处的测试目录里，它会慢慢变成"CI 的事"。

**红绿例同时给正例和反例。** 只验"对的输入产生对的输出"，那条规则什么都不做也能通过；
必须同时验"错的输入确实被拒了"，规则才真的存在。

`oc_app/tests/check_infra_procedures.py` 是个漂亮的例子：
**它断言已完成实例的差集恒为空**——如果一条被标记为完成的路径算出来还缺东西，
要么规程写错了，要么它其实没完成。这个自检不需要人去想测试数据，
它从活声明里自己算。

## 端到端分三层

`e2e/` 从真实入口验证，分三层：

| 层 | 验什么 |
|---|---|
| `cases/` | **功能断言** — 单个能力对不对 |
| `journeys/` | **旅程** — 一个人走完一整条路会不会断 |
| `scenarios/` | **全景** — 多面同时在跑时会不会互相踩 |

三层的区别不是粒度，是**失败模式**：功能层抓实现错，旅程层抓衔接处的断裂，
全景层抓并发与相互干扰。

`e2e/run.sh audit` 强制用例目录与实际用例函数对齐——**清单不许和实际测的东西脱节**，
这是同一条主线在测试自己身上的应用。

## 工具跟着各自的公民走，并按职责再分四份

工具不集中成一个大工具箱，因为它的生命周期跟它服务的对象绑定：公民的模型变了，
它的校验器要在同一个提交里跟着改。

每个公民内部再按**这个工具做不做判断**分开：

| 目录 | 做什么 | 做判断吗 |
|---|---|---|
| `<公民>-ops/` | **机械契约层**：校验声明、schema 覆盖、文档漂移、离线红绿例 | **否**，确定性 |
| `governance/` | **深度治理**：体检、传感器、演进流水线与方法论 | **是** |
| `views/` | **读取视图**：从声明生成的投影 | 否，纯派生 |
| `deploy/` | **目标端部署**：起服务、装机（当前只有基础设施用） | 否 |

**这条分界是可判定的：一个工具会不会给出"应该怎么做"的建议。** 会 → `governance/`；
只回答"对不对" → `<公民>-ops/`。两者混在一起时，一次确定性校验失败和一条主观建议
在输出里长得一样，而前者必须挡住合并、后者不该。

[Team](../glossary.md#team) 是最清楚的例子：
`oc_app/tests/check_team_domain.py` 与 Contexture contract gate 校验 Profile/Role 声明，
Team 的运行态变更则经 `modules/team` 的 DraftDecision 与人工 PR 审批。
[Project](../glossary.md#project) 同样三分：`project/project-ops/` 守契约、
`oc_app/modules/project/adapters/portfolio_sensors.py` 出诊断；声明事实通过 Project 的公开声明视图装配，命令入口是 `oc_app.hosts.cli.project_portfolio`。

**目标端安装不在这四份里**——那是 [Distribution](../glossary.md#distribution) 的活
（见 [`../4-distribution/distribution.md`](../4-distribution/distribution.md)）。
公民不知道自己会被装到哪里，所以它也不该有装的代码。

这个布局本身有闸守：`tools/verification/check_domain_layout.py:10` 断言七个有
[Manager](../glossary.md#manager) 的公民各自持有机械契约目录，并且退役的目录不会悄悄回来。
**布局约定如果只写在文档里，下一个人不会知道；写成闸，他第一次违反就会被告知。**

## 文档与注释也由机器守

**代码注释只写终态**：ADR 编号与日期戳不进源码，它们在决策档案与提交历史里已经有家；
约束写成祈使句现在时；复述设计文档的压成一行指针。增量由 `tools/check_comment_hygiene.py`
在 CI 上守。

**设计文档同一条规矩**（本目录，见 [`../README.md`](../README.md)）：
只写终态、必须挂活代码锚点、每根枝干恰好一篇 [canon](../glossary.md#canon)、篇数与行数只降不升。
由 `docs/adr/scripts/validate-adr.py` 守。

这两条是同一条纪律的两个应用面：**一份描述现状的东西，一旦开始记录自己怎么变成这样，
就会同时变长和变得不可证伪**——读者无法分辨哪句讲的是活的、哪句讲的是死的。
所以代码注释和设计文档归同一条规矩，都由机器守。

## 一件新事落在哪一枝

上面回答"已有的事归谁管"，这里回答它的逆问题：**一个还不存在的诉求，该往哪一枝加、
改什么声明、过哪道门。** `/brain` 回答"落位"类问题时以此为唯一判据，不另立第二份
（见 [`../5-surfaces/brain-command.md`](../5-surfaces/brain-command.md)）。

| 想加的东西 | 落在哪一枝 | 改什么声明 | 门 |
|---|---|---|---|
| 一类新的业务事实 | `2-citizens/` | 新 Domain 的 model + [Manager](../glossary.md#manager) | `domain/compiler/build_surfaces.py --check` |
| 给已有公民加一个操作 | `2-citizens/` | 该 Manager 的 `OperationSpec` | 同上 + Brain wire fixture |
| 一个新的数据落盘位置 | `1-storage/` | `storage/core/layout.yaml` 增一条 | `custody` 与 `recovery` 必填 |
| 一个新的 agent 身份 | `3-control/` | System Profile（公民派生）或 Business Profile（[Team](../glossary.md#team) 派生） | `agent-profile/ops/compile.py --check` |
| 一个新的业务角色或外部工具 | `2-citizens/` | Team 的 Role / Skill / Resource | **先落 draft，经人工晋级** |
| 一个新的用户命令 | `5-surfaces/` | 命令 spec + `oc.requirements` | 先证明它对应人的一个真实动作 |
| 给已有命令加一项能力 | `5-surfaces/` | 该命令的 `oc.requirements` | `release_resolver` 闭包校验 |
| 一只新的 [Hand](../glossary.md#hand) | `4-distribution/` | renderer + applier 各一 | install / no-op / upgrade / rollback 全绿 |
| **只是想问或查一件事** | **不加东西** | — | 先确认既有面答不了 |

最后一行是 glue-only 总纲的落地形态：**"能不能不加"永远是第一个要问的问题。**

三条不变量约束这张表本身：

1. 新增只能发生在**恰好一枝**。同一个诉求要在两枝各加一半，说明枝的划分错了，先改枝不改诉求。
2. 每一行的"门"必须是**已存在的确定性校验**。没有对应的门，先补门。
3. 本表只说"落在哪"，不说"值不值得做"——后者是 `/ask` 的事。

## 谁来管

系统侧的职责由各公民的 [operator](../glossary.md#operator) 承担
（见 [`../3-control/brain-mcp.md`](../3-control/brain-mcp.md)），
业务侧的职责由 [Team](../glossary.md#team) 的角色承担
（见 [`../2-citizens/team.md`](../2-citizens/team.md)）。

**两者不是同一个东西，也不该合并**：一个管"这个公民的模型该长什么样"，
一个管"这条业务线上的活谁来干"。同名的角色分属两边，是最容易混的一处。
