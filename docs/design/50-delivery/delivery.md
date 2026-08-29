---
doc: design
title: "交付与分发架构"
status: current
summary: "OC Client 是 OC App 在用户 OS account 上的本地 client/collector；Distribution 为它和各 Hand 编译可回滚 release，用户只在一次 curl bootstrap 时感知本地安装。"
canon: delivery
last_reconciled: "2026-08-27"
owns: [distribution]
acceptance_questions:
  - "Distribution 与 OC Client 分别拥有和明确不拥有什么？"
  - "为什么每个 Hand 只需一个 OC App MCP 注册，目标差异又在哪里表达？"
  - "安装事务怎样准备、校验、提交和回滚？"
  - "owned-file ledger 怎样使升级与卸载不破坏用户文件？"
  - "Project Binding 为什么必须由 ticket、manifest、唯一 applier 和 receipt 组成？"
---

# 交付与分发架构

术语索引：[Role](../glossary.md#role)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)、[authority](../glossary.md#authority)、[Managed Unit](../glossary.md#managed-unit)。

OC Client 是 OC App 安装在用户 OS account 上的本地 client/collector，角色类似日志服务的本地采集端：
它能读本机 Agent Session、管理 Hand adapter 和可选 [Runner](../glossary.md#runner)、维护本机恢复状态，
并把有界证据或 receipt 送回 OC App；它不是需要用户日常操作的独立产品，也不是第二套业务
[authority](../glossary.md#authority)。Client 是一个逻辑角色，不要求常驻为 daemon：短动作由
Agent/hook 按需调用 primitive，只有 Runner、
Activity timer 等连续职责才安装显式 service。各 Hand plugin 是同一 Client 的 adapter，不是独立客户端。

Distribution 解决“OC Client 与已编译的 OC App 能力怎样进入不同 [Hand](../glossary.md#hand)”；它不决定业务
能力是什么。上游输入是 [Contexture](../glossary.md#contexture) application 编译出的
`.gen/oc-app-capability-manifest.v2.json`，其中包含 endpoint、transport、公开 operation 和源摘要。

## 1. 交付物

交付分成一个目标无关 OC Client managed unit、两个 machine managed unit（Activity、Runner）与各 Hand target
release。bootstrap 默认 provision 全部 machine managed unit：Activity 的 presence/inventory 默认启用；Runner
安装但配置与原生 service 均保持 disabled，直到 Agent 完成 Project 范围授权并显式启用。

Hand release 只保留宿主无法 live 获取的声明。Claude Code 安装 3 个文件：plugin manifest、`.mcp.json`、
`hooks.json`；Codex 安装 4 个文件：marketplace、plugin manifest、`.mcp.json`、`hooks.json`。没有复制 bridge、
project helper、runner、业务 command/profile 或 lifecycle 脚本。Profile、Role、Skill、Tool 和业务正文由 OC
App MCP live 提供。

## 2. 流水线

```text
Contexture app → capability manifest → Client/Hand release catalog
→ target planner → render staged tree → health/integrity validation
→ atomic commit → installed-state ledger → audit receipt
```

Planner 生成目标无关语义到目标文件的确定性计划；Renderer 只写 staging；Applier 验证 owned files 和
MCP registration 后原子提交。任一步失败都保留原安装或回滚到先前收据。

## 3. 所有权账本

installed-state 记录 release digest、目标、由 OC 拥有的文件、健康判据和回滚信息。升级只覆盖账本中
由 OC 拥有的路径；卸载只删除账本认领且摘要匹配的文件。用户文件、宿主其他 plugin 和 Provider 数据
不在清单中，不能被顺带清理。

Client 可变状态统一放在 `~/.oc/client/`：desired state、workload credential、安装账本、Adoption candidate/committed
checkpoint、outbox、Project Binding transaction journal 与 migration receipt。Session 正文、Project/Goal/
[WorkItem](../glossary.md#workitem) 业务对象和 Provider 登录凭据不属于 Client authority。旧
`~/.oc/installations/`、`~/.oc/activity/`
由显式幂等 migration 移入 Client 布局并留只含计数/digest 的 receipt。

Project Binding 写入项目目录的 `.oc/project.json` 也保留。它是带 revision/digest 的 OC App Project DTO
本地缓存，供离线识别、冲突检测和 Adoption/Binding receipt 使用；`.oc/project` 是最小 identity commit
point。两者都不是 session hook 生成的提示词，也不能由 Distribution 猜测或重建。

Activity 与 Adoption 共用 Client 的 SessionInventory：只共享文件发现、格式识别和 metadata 解析。Activity
永远只形成 metadata-only 全机 inventory；只有显式、项目范围的 Adoption 才读取正文并推进自己独立的
checkpoint/outbox。二者不会共享正文、cursor 或服务端 checkpoint。

## 4. 连接、凭据与目标差异

Claude Code、Codex、Hermes 的配置格式、plugin 目录和 lifecycle hook 由 target adapter 处理。Hand 的
MCP registration 统一执行 `oc mcp proxy --hand <target>`。这个中央 stdio proxy 从 Client 的 Connection
Registry 读取唯一 endpoint 和该 Hand 的 credential，按 MCP Streamable HTTP 转发 initialize/session 与
JSON/SSE response；这正是 Agent 宿主启动本地 stdio MCP server、server 再连接远端 MCP application 的
协作边界。Hermes 等受管脑宿主可按其环境直连。业务 Profile 不因目标不同分叉。

凭据按 workload 分开：`client-device` 只管理本机子 credential，Hand credential 只用于 Agent MCP，
Activity credential 只允许 `/v1/activity/beat|scan`，Runner credential 只允许项目范围 machine API。登录得到
的短期 Account session 不在 bootstrap 后落盘；历史 `access-token`/`account-session` 只作为 migration fallback，
doctor 明示，在线 repair 后淘汰。Activity 不经过 MCP，因为遥测不是 Agent 协作面。

## 5. Project Binding

所有 Project 创建、显式绑定、同步和 Adoption 只走一条链：Project API 读取权威 DTO → OC App 签发绑定
[principal](../glossary.md#principal)、review digest、Project revision、machine 和 root fingerprint 的短时一次性 ticket → Client 直连
OC App 取得 immutable manifest → `ProjectBindingApplier` journal 化应用 cache、git 本机 exclude，最后以
`.oc/project` 为 commit point → 回读并回传 receipt。manifest 只有逻辑 target 和相对路径闭集，不含服务端
指定的本机绝对路径；Applier 不接受裸 slug，也不写 tracked `CLAUDE.md`、`AGENTS.md`、`SOUL.md`。

## 6. 用户入口

人在一台 machine/OS account 上只运行一次官方 curl bootstrap，并在该过程中完成一次登录。bootstrap 安装
Client、保存 workload credential、检测并注册所有 Hand adapter，同时预置 Activity 与 disabled Runner。之后升级/修复、Runner、Project Binding 与 Adoption
全部从 Agent 内 `/oc`、`/runner`、`/project`、`/adopt` 驱动；保留的 `oc sync/doctor/leave/runner/run/activity`
及 `oc project apply --ticket` 是 Agent/hook 本机协议，不是第二套给人的 shell journey。
`sync` 按 `targets.json + desired.json` 协调全部 Hand 和 managed unit，不依赖当前 shell 碰巧是哪只 Hand；
`doctor` 展示 desired/installed/credential 三者差异；`leave --all` 先按账本摘除 adapter/managed unit，再逐个
吊销 workload credential。独立 `activity uninstall`、`runner uninstall` 和 target leave 会把该项 desired
state 改为 absent，后续 sync 不会偷偷装回。

Runner 的启动同样由 Agent 编排为“Client 签发所选 Project 范围 credential → Runner 原子写入明确
machine/Hand/workdir 配置 → 启用 service”；停止先写 `enabled:false` 再停 service。credential 不回显，
默认安装态不启用、不领卡。

代码锚点：`tools/distribution/compile_capability_manifest.py:1`、
`distribution/plan/planner.py:1`、`distribution/render/renderer.py:1`、
`distribution/apply/transaction.py:1`、`distribution/model/installed_state.py:1`。
Client 代码锚点：`distribution/client/state/layout.py:1`、`distribution/client/project_root.py:1`、
`distribution/client/connection.py:1`、`distribution/client/mcp_bridge.py:1`、
`distribution/client/managed_units.py:1`、`distribution/client/session_inventory.py:1`、
`distribution/client/project_binding/apply.py:1`、
`distribution/client/project_adoption_probe/probe/__main__.py:1`。
