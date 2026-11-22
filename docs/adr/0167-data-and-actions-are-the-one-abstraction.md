---
id: "0167"
title: "数据 + 动作是 OC 唯一的抽象：功能区由动作登记生成，手工操作也是动作"
status: accepted
date: 2026-11-22
decision: "Agent、项目、工作、团队四个一级资源统一成「数据 + 动作」：每个资源由集合与对象两种数据组成，每种数据登记若干动作。动作有两种执行方式——交给 Agent（复制一句话，用户粘贴到自己的任意 Agent 执行）与直接执行（页面调用接口）——登记在同一张表里，带作用位置、分组（New / Use / Organize / Review）、中文说明与顺序。四个资源共用一个页面模板：顶部功能区只显示当前选中数据登记的动作，下方是集合、对象与右栏（Review：等你决定的改动；Activity：谁改了什么与回执）。新设计覆盖不到的老页面与其后端一并删除：意图图、执行工作区、文档保存规则与项目 Git 目标、知识同步的绑定排程与覆盖记录、Agent 能力页、团队的能力优化、能力建设与治理页、团队内置成员的外部工具转发、团队用量账本与建议集、动作 work/next 与 agent/overview。"
why: "OC 经过多次重构，同一份数据有多条路径和多个名字，页面各成一套，「交给 Agent」只是页头一排小按钮，用户形成不了心智。创始人 2026-11-22 裁决：产品只用一个抽象——数据 + 动作；一个功能就是一个动作入口，以后丰富产品就是往动作表里加一行；页面不单独设计功能，是登记表的呈现。删除要大刀阔斧：被新设计覆盖的合入，其余删除。"
deciders: [founder, architect]
tags: [actions, frontend, project, work, team, agent, simplification]
project: "one-creator"
depends_on: ["0158"]
related_to: ["0161", "0163", "0164", "0166"]
design_refs: ["10-application/capabilities", "30-interfaces/http", "30-interfaces/cockpit", "20-modules/portfolio", "20-modules/knowledge", "20-modules/collaboration", "20-modules/work"]
supersedes: null
superseded_by: null
---

# 0167. 数据 + 动作是 OC 唯一的抽象

扩展 [0158](0158-actions-belong-to-the-module-that-owns-the-resource.md)：动作仍归属拥有该资源的模块；
本决策把「动作」从「页头的交给 Agent 按钮」扩展为页面上一切操作的唯一入口。
设计稿见 `docs/briefs/data-action-outside-in-design.md`（含「实施后的更正」一节），实施记录见同目录的实施计划与第二轮待办。

## 决策

1. **一张动作登记表。** 数据类型本轮只有集合、对象两层，不单设登记表：动作的 `target` 为空表示模块的集合，
   `project`、`task`、`agent`、`member` 表示该种对象。动作字段：作用位置、名称、方式（`agent` / `direct`）、
   那句话（交给 Agent 时复制）、中文说明（`hint`）、分组、顺序；直接执行的动作带一个稳定的 `command` 标识
   （`<module>.<name>`），前端按它找到处理，不认识的不显示；暂时做不到的动作用 `available=False` 留在声明里、不进目录。
   直接执行的动作不生成 Skill，不增加 MCP 节点。一条声明只有一个作用位置，所以同名动作在集合与对象上各需一条
   （如 `work/take` 与 `work/take-task`、`project/create` 与 `project/create-sub`）。
2. **目录只做加法。** `GET /v1/actions` 原有六个字段含义不变，新字段附加；不带 `kind` 时只返回交给 Agent 的动作，
   已安装的旧客户端因此不会把直接执行的动作画成复制按钮；功能区请求 `kind=all`。
3. **一个页面模板。** 功能区（New / Use / Organize / Review 四块）在顶部，只显示选中数据的动作，没有的不显示、
   不变灰；交给 Agent 的命令带圆点，悬停显示那句话，点击复制，粘贴到哪个 Agent 由用户决定。
   右栏上半 Review 就地 Accept / Reject / 回答，下半 Activity 显示回执与改动。
   二级页签只留给不是「看某个对象」的事：Agent 的「已连接 · 接入新 Agent」、工作的「看板 · 依赖图」。
   Review 只读自动化已有的「等你」数据与各资源自己的待决定记录，不新建第三套「等我处理的」。
4. **会话与自述。** Agent 的会话在 OC 里只保存概括与提炼结果，不保存对话全文；一段会话就是一次知识同步运行
   （上传正文不超过 64 KiB，不落盘），归档方案在 Review 里批准。冷启动归档只处理用户点名的范围。
   Agent 的自述（会什么、连着什么）是空间文件夹里的一页 `content/agents/connection-<24 位十六进制>/self.md`，
   只有该 Agent 的凭据能写。会话归档与自述写入产生 Agent 资源（`agent://<agent_key>`）的变更；
   由 Agent 凭据写入的，另发一条消息 `agent.change` 供 Activity 显示回执，人自己在页面上的批准不发消息。
5. **团队。** 团队条目称「成员」；内置成员留在列表里，但删除其外部工具转发；新成员与能力变更都以
   `oc.team-graph-draft/1` 草案提出，托管团队拒收其它格式的草案；批准只有一条路径，没有先做审查的批准由服务端补做审查。
   候选成员在名册里以「培养中」出现，由待决定的草案合成，不新建表。
6. **删除。** 清单见设计稿第八节及其更正。表的删除只追加迁移；桌面客户端升级检查的持久表既不删除，
   也不在迁移里删行（`project_member`、`work_board`、`oc_team_record` 因此保留）。
7. **范围。** 自动化页签、连接与身份、系统页签不在本轮范围内；自动化 › 定时页保留，其余页面上的定时相关一律删除。
   常驻上报的后端整体保留，只删 Agent 能力页面。

## 后果

- 好：四个资源同一种形态；页面操作与 Agent 动作同一张表；Runtime MCP 节点 440 → 273，通用 HTTP 路由 138 → 94，
  表 70 → 57（含迁移账本）。
- 代价：删除的功能不再可用；旧客户端访问被删接口会读取失败，服务端与客户端需配合发布。
  后端先于页面落地：四个资源迁到新页面模板是前端阶段（S6）的工作，在它合入之前，页面仍是旧版式。
- 后续：第二轮由内而外的精简，输入是 `docs/briefs/data-action-round2-backlog.md`。
