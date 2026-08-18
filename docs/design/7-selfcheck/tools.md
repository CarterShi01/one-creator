---
doc: design
title: "Tools — 一段自动化凭什么留在仓里"
status: current
canon_ref: selfcheck
owns: [tools]
summary: "tools/ 不是分类学，是生命周期的抽屉：CI 闸与它守的规则同寿，发布脚本与目标环境同寿，一次性迁移脚本在迁移完成后必须删除；这条退休规则现在没有任何机器守着，是本章能贡献的真东西。"
last_reconciled: "2026-08-17"
---

# Tools

## 它解决什么问题

一段自动化写下去容易，判断它**什么时候该删掉**很难——没人愿意删一个"看起来还在用"的
脚本，于是仓库里会累积一堆早已完成使命、只是没人去确认这件事的代码。`tools/` 里三类东西
生命周期完全不同，混在一个目录里如果不分清楚，就分不清哪些是可以随时删的。

## 三类，各自的准入与退休判据

| 类 | 例子 | 生命周期 | 判据 |
|---|---|---|---|
| **闸** | `check_comment_hygiene.py`、`assert_comment_only.py`、`verification/check_agent_interface_dependencies.py` | 与被守的规则同寿 | CI 依赖它判红绿，删规则才能删闸 |
| **发布** | `gen-cockpit-artifacts.py`、`publish-cockpit.sh`、`release-cockpit.sh` | 与目标环境同寿 | 产物要送到哪、幂等吗、失败怎么回滚 |
| **一次性迁移** | `migrate_memory_space.py`、`migrate_workitems_to_db.py`、`import_goal_project_objects.py` | 迁完即死 | **迁移目标一旦成为现状，脚本必须删除** |

**一次性迁移脚本在其迁移完成后必须删除**——这是本章唯一真正的不变量，现在没有任何机器
守着它。以 `migrate_workitems_to_db.py` 为例：它的目标是把
[WorkItem](../glossary.md#workitem)（见 [`workitem.md`](../2-citizens/workitem.md)）从 YAML
迁进 `oc.db`；WorkItem 的 [truth](../glossary.md#truth) 声明现在已经是
`truth_kind="sqlite-store"`（`project/workitem/manager.py:201`），迁移目标早已是现状——
这个脚本理论上已经可以删除了，
只是没有闸会提醒任何人这件事。三类里第三类现在有 4 个，这正是这条规则缺失的代价。

## 第四类：运行时被调用的固定逻辑，自带退休条件

`tools/script/` 不是"人手动跑"的东西，是**在运行时被 Brain 或 cron 调用**的确定性业务逻辑
（`tools/script/README.md:1`）。判据很直接：要不要有人在终端敲它？要，放 `tools/` 根；
不要、由系统自己调，放这里。

这个子目录里的 `workflow.py` 是这条纪律最诚实的例子：它自己的 README 明说**"是过渡态，
不是新家"**——workflow 早已从一等概念退役（顶层 `workflows/` 目录、两个 MCP 面、
`workflow-builder` 角色、十个模板里的九个全部删除），留下这一个引擎只因为
`reflux_adapter` 还硬编码依赖它。**退出条件写在文档里**：等 reflux 解耦掉这个依赖，
`workflow.py` 与它的模板 yaml 一并删除，在此之前"不要给它加新模板、不要让新的调用方依赖它"。

这是本章希望所有一次性迁移脚本都能做到、但目前只有这一处真正做到的事：
**不只是"迁完会死"，而是把死的条件写下来，让下一个人不用猜。**

## 自检

```bash
python3 tools/verification/check_agent_interface_dependencies.py   # 顶层依赖方向闸
python3 tools/check_comment_hygiene.py origin/<base-branch>        # 注释纪律(CI 用)
bash storage/storage-ops/run-selftests.sh                          # 含 tools/script/ 的三份自检
```

`tools/script/` 的三份自检（`selftest_workflow_workitem.py` 17 例、`selftest_workflow_graph.py`
10 例、`selftest_workflow_storage_e2e.py`，缺 backlog 二进制时 SKIP）由
`brain-mcp/run-selftests.sh` 一并跑，不单独挂闸。
