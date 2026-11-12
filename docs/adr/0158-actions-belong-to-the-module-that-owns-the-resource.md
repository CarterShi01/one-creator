---
id: "0158"
title: "动作属于拥有资源的模块：按钮复制一句话，Agent 经 MCP 打开流程；删除集中命令根与目录绑定"
status: accepted
date: 2026-11-12
decision: "OC 的五个一级资源是 agent、project、team、work、message。每个资源模块自己声明三样东西：工具（单次读写）、动作（一段由 Agent 执行的流程）和子模块。动作是该模块 Role 下的普通 Contexture Skill，用 uses 组合本模块的工具和子流程，不新增框架概念。一份动作声明同时生成 Agent 打开的 Skill 和客户端的按钮：按钮只复制一句人能看懂的话，这句话点名动作的 ref，Agent 经 MCP 逐步取得完整流程。集中的 oc 命令根（十条斜杠命令和同名 Prompt）与 Project 目录绑定（binding ticket、oc project apply、Adoption）一并删除。"
why: "OC 不提供模型、没有自主性，一切操作都由用户自己的 Agent 完成；用户需要清楚的使用路径，而不是另一个调度很多 Agent 的应用。旧命令集中在一处，与拥有资源的模块脱节，其中多条依赖已不随接入安装的本机 OC Client，实际走不通。把流程放回拥有资源的模块，资源与动作的关系才能表达出来，模块才能各自编译、测试和演进。"
deciders: [founder, architect]
tags: [actions, mcp, contexture, modules, commands, project-binding, agent]
project: "one-creator"
depends_on: ["0154", "0156", "0157"]
related_to: ["0155"]
design_refs: []
supersedes: null
superseded_by: null
---

# 0158. 动作属于拥有资源的模块

## 决策

1. **五个一级资源**：`agent`、`project`、`team`、`work`、`message`。`agent` 是新增的薄模块，只组合、不持有数据：
   登记与在线状态仍归 Work，定时任务与外部连接仍归 Resident，身份仍归 Account。
2. **一个模块三样东西**：`role.py`（入口）、工具（单次读或写）、`actions.py` + `actions/<name>.md`（动作声明与流程正文）。
3. **动作是 Skill**。声明只有名称、按钮标题、路由说明、给用户的一句话、作用对象和 `uses`。
   `oc_app/capabilities/actions.py` 把声明变成模块 Role 下的 Skill；`action_catalog.py` 汇总后经
   `GET /v1/actions` 给客户端生成按钮。流程正文不下发给客户端。
4. **模块保持独立**：动作的 `uses` 只能绑定本模块的节点，每个模块仍可单独编译和测试；跨模块的步骤写在正文里，
   由 Agent 自己打开那个模块。
5. **一句话而不是一大段提示词**：用户看到并复制的只有一行，例如
   「请用 OC 的 project/organize 整理项目「X」的资料。」。同一句话适用于所有 Agent，不使用斜杠命令或 MCP Prompt。
6. **每个流程以同一段约定开头**：OC 自己不做事；写入前先把改动完整列给用户并取得同意；OC 的工具不能删除内容；
   做完用普通人能懂的话说明改了什么。
7. **删除**：`oc` 命令根（`/do`、`/next`、`/ask`、`/result`、`/learn`、`/adopt`、`/oc`、`/work`、`/project`、`/team`）；
   Project 目录绑定的签发、清单和回执接口，Adoption 模块，旧命令行客户端的 `oc project`、`oc evidence adoption`。
8. **已安装实例的升级**：只删除 Role 或 Skill 不会破坏任何工具绑定，原有兼容性检查发现不了。`graph_admin compatibility`
   新增 `core_nodes_retired`：已接受的图里仍有本次构建不再提供的种子节点时，走现有的核心迁移。

## 首批动作

| 模块 | 动作 |
|---|---|
| project | 存入 `save`、整理 `organize`、合并 `merge`、提炼 `distill`、新建 `create` |
| work | 规划 `plan`、等我处理的 `next`、讲讲结果 `explain`、整理 `tidy` |
| team | 问问团队 `consult`、沉淀能力 `capture` |
| message | 审阅 `review` |
| agent | 盘点 `inventory`、看全部 `overview` |

## 后果

- 好：资源与动作的关系落在代码结构里；新增一个动作只需要一条声明和一份正文；客户端不需要知道任何流程。
- 好：产品不再维护一条依赖本机程序、实际走不通的命令链。
- 代价：增删或改名一个节点仍要重新生成种子图、角色地图、能力清单并更新审阅指纹，这是托管图的固定成本。
- 保留：已应用的目录绑定回执仍由 Workspace 读取和撤销（`ObjectDbProjectBindingRepository` 只留读取侧），
  相关数据表不删除。Workspace 观测与旧命令行客户端的其余部分不在本次范围内。
- 未做：Agent 的技能和工具连接目前没有保存位置，`agent/inventory` 只登记身份和定时任务。
