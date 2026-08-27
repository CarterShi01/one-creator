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

交付分成一个目标无关 OC Client component 与各 Hand target release。每个 Hand 包只包含：一个由本机
Client bridge 承接的 OC App MCP registration、目标宿主需要的原生 plugin/command 壳、薄
lifecycle adapter、版本和完整性 metadata。Profile、Role、Skill、Tool 和业务正文 live 由 OC App MCP
提供，不复制进 Claude Code、Codex 或 Hermes Home。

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

Client 可变状态统一放在 `~/.oc/client/`：credential reference、安装账本、Adoption candidate/committed
checkpoint、outbox、Project Binding transaction journal 与 migration receipt。Session 正文、Project/Goal/
[WorkItem](../glossary.md#workitem) 业务对象和 Provider 登录凭据不属于 Client authority。旧
`~/.oc/installations/`、`~/.oc/activity/`
由显式幂等 migration 移入 Client 布局并留只含计数/digest 的 receipt。

## 4. 目标差异

Claude Code、Codex、Hermes 的配置格式、plugin 目录和 lifecycle hook 由 target adapter 处理。Hand 的
MCP registration 启动随 release 安装的 stdio bridge；bridge 从 `~/.oc/client/` 私有状态读取 endpoint 与
Hand credential，再转发到同一个 OC App HTTP MCP endpoint。用户不需要在未来的 Agent 进程里 export
`OC_TOKEN`，也不需要让安装器改 shell profile。Hermes 等脑宿主可按其受管运行环境直连。业务 Profile
不因目标不同分叉。

## 5. Project Binding

所有 Project 创建、显式绑定、同步和 Adoption 只走一条链：Project API 读取权威 DTO → OC App 签发绑定
[principal](../glossary.md#principal)、review digest、Project revision、machine 和 root fingerprint 的短时一次性 ticket → Client 直连
OC App 取得 immutable manifest → `ProjectBindingApplier` journal 化应用 cache、git 本机 exclude，最后以
`.oc/project` 为 commit point → 回读并回传 receipt。manifest 只有逻辑 target 和相对路径闭集，不含服务端
指定的本机绝对路径；Applier 不接受裸 slug，也不写 tracked `CLAUDE.md`、`AGENTS.md`、`SOUL.md`。

## 6. 用户入口

人在一台 machine/OS account 上只运行一次官方 curl bootstrap，并在该过程中完成一次登录。bootstrap 安装
Client、保存安全 credential、检测并注册 Hand adapter。之后升级/修复、Runner、Project Binding 与 Adoption
全部从 Agent 内 `/oc`、`/runner`、`/project`、`/adopt` 驱动；保留的 `oc sync/doctor/leave/runner/run/activity`
及 `oc project apply --ticket` 是 Agent/hook 本机协议，不是第二套给人的 shell journey。
Runner 的启动同样由 Agent 编排为“Client 签发所选 Project 范围 credential → Runner 原子写入明确
machine/Hand/workdir 配置 → 启用 service”；停止先写 `enabled:false` 再停 service。credential 不回显，
默认安装态不启用、不领卡。

代码锚点：`tools/distribution/compile_capability_manifest.py:1`、
`distribution/plan/planner.py:1`、`distribution/render/renderer.py:1`、
`distribution/apply/transaction.py:1`、`distribution/model/installed_state.py:1`。
Client 代码锚点：`distribution/client/state/layout.py:1`、`distribution/client/project_root.py:1`、
`distribution/client/mcp_bridge.py:1`、`distribution/client/project_binding/apply.py:1`、
`distribution/client/project_adoption_probe/probe/__main__.py:1`。
