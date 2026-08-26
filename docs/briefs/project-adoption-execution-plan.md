---
doc: plan
title: "Project Adoption 执行计划与需求追踪"
status: completed
owner: implementation
source_spec: project-adoption-session-reconstruction-spec-and-plan
started_at: "2026-08-26"
last_updated: "2026-08-27"
completed_at: "2026-08-27"
---

# Project Adoption 执行计划与需求追踪

本文是已批准设计的实施账本，不重新定义产品语义。发生歧义时，以
`project-adoption-session-reconstruction-spec-and-plan.md` 为准。

## 1. 切换原则

1. 先冻结协议、状态机与失败样例，再实现本地只读 evidence 链。
2. `/adopt` 先只开放 preview；Project Binding 收口和旧 writer 静态清零前，不开放业务 apply。
3. `/project` 与 `/adopt` 必须共用同一 ticket → manifest → `ProjectBindingApplier` 链；不允许双写或 fallback。
4. 新链具备恢复、回读和 receipt 后，才把旧入口切为零写迁移提示并删除旧可执行路径。
5. 每个 work package 以自动化测试和静态审计共同验收，文档更新不代替运行证据。

## 2. Work packages

| WP | 交付 | 主要落点 | 退出条件 |
|---|---|---|---|
| WP0 | 合同、fixture、追踪表 | `oc_app/modules/project_adoption/contract.py`、测试 fixtures | digest、状态机、取消/失败 checkpoint 负例通过 |
| WP1 | OC Client state、root resolver、Session evidence probe | `distribution/client/` | CC/Codex 增量、containment、rewrite、redaction 测试通过 |
| WP2 | Adoption process state 与只读 preview API | `oc_app/modules/project_adoption/`、Object DB schema | start/get/stage/abort 可恢复，stage diff 与 digest 稳定 |
| WP3 | `/adopt` MCP Prompt 与 Capability | `oc_app/capabilities/commands/`、`project_adoption/` | Prompt live 发布；确认前无业务写和 committed cursor 推进 |
| WP4 | 统一 Project Binding、Client bootstrap、旧链退役 | `oc_app/modules/project/`、`distribution/client/project_binding/`、`distribution/cli/oc` | 普通 Project 与 Adoption 落盘 bytes 相同；旧 writer 静态零命中 |
| WP5 | 跨模块幂等 saga 与双端 checkpoint | `project_adoption/application/workflow.py` | 故障注入逐步恢复；finalize 后 Client CAS；零重复对象 |
| WP6 | Activity 去正文、命令与文档收口 | Activity module/probe、Distribution docs、E2E | `head_line` 全链清零；一条 bootstrap 后只在 Agent 内操作 |

## 3. Cutover 顺序

```text
建立只读 evidence/preview
→ 建 Project Binding ticket/manifest/applier
→ `/project bind|sync` 切到共享链并验证
→ 迁移 Client state 与清除 Activity 正文
→ 静态证明旧 writer/旧 materialize/head_line 为零
→ 开启 Adoption saga write side
→ E2E 验证 finalize/checkpoint/crash recovery
```

任何 gate 失败时，保留 `/adopt` preview，但 apply fail closed；不得回退到 `oc join` 或旧 applier。

## 4. 需求—验证追踪

| ID | 需求 | 验证 |
|---|---|---|
| R01 | cwd/最近祖先锚由唯一 resolver 决定，`OC_PROJECT` 不改变目录身份 | root resolver 单测；所有消费者静态引用审计 |
| R02 | 当前 Project 外 Session 正文零读取 | path containment 与 reader spy 测试 |
| R03 | Claude Code/Codex metadata-first、head+backfill 增量 | adapter fixture、append/rotate/truncate/rewrite 测试 |
| R04 | 历史内容仅作 evidence，secret/tool/system/reasoning 不进入 pack | normalize/redact 负例 |
| R05 | stage 返回规范 diff，展示与执行绑定同一 digest | digest mutation 与 stale revision 负例 |
| R06 | 取消、失败、preview 不推进 committed cursor | process/checkpoint 状态机测试 |
| R07 | 每项 operation 有稳定 id/request id，重试不重复写 | saga fault injection |
| R08 | server finalize 先于 Client committed CAS，崩溃可快进恢复 | 第 10/11 步 crash test |
| R09 | Project binding 只接受 ticket 拉取的 manifest | 裸 slug/过期票/错 principal/root 负例 |
| R10 | `.oc/project` 最后作为 commit point，journal 可回滚/续做 | 每个文件替换点故障注入 |
| R11 | `.oc/project.json` 仅为缓存，身份来自 anchor/resolver | cache mismatch 测试与消费者审计 |
| R12 | tracked `CLAUDE.md`/`AGENTS.md`/`SOUL.md` 零写 | applier allowlist 与静态 gate |
| R13 | `/project` 与 `/adopt` 共用 payload renderer/applier | digest、最终 bytes、receipt schema 对等测试 |
| R14 | `oc join`、旧 context applier/materialize 不再可写 | CLI 迁移提示测试与静态 gate |
| R15 | Activity `head_line` 从采集、传输、存储、读面和 outbox 删除 | schema migration、payload、zero-match 测试 |
| R16 | `/adopt` 是 live MCP Prompt；非 Prompt Hand 使用同源壳 | command registry/Contexture 测试 |
| R17 | curl bootstrap 一次完成 Client、credential 与 Hand 注册 | clean-account bootstrap E2E |
| R18 | bootstrap 后 Client/Runner/Project/Adoption 只由 Agent 内命令驱动 | journey E2E 无后续人工 shell/env 注入 |
| R19 | no-op 也必须 review 后才消费 evidence | no-op plan/finalize 测试 |
| R20 | legacy state 迁入 `~/.oc/client/` 并留 receipt，旧路径停止写 | migration 幂等与 mtime 测试 |

## 5. 删除清单

- `distribution/cli/oc` 中 `cmd_join` 的任何文件写与 basename fallback；终态删除 `join` 路由。
- `distribution/apply/project_context.py` 的生产写入口。
- `distribution/plan/project_context.py`、`distribution/render/project_context.py` 的 tracked rules degrade。
- `/project materialize` 与 Infra recovery 对旧脚本的引用。
- 将 `.oc/project.json` 当身份来源的读取逻辑。
- Activity 的 `capture_head_line`、`head_line` DTO/schema/repository/read model/UI/outbox 字段和存量值。

## 6. 完成定义

只有在设计 §14 的 21 项验收全部有运行证据、当前文档零陈旧指令、生产 writer gate 通过、且全新账户
bootstrap journey 通过后，本文状态才可改为 `completed`。阶段性代码合入不等于完成。

## 7. 完成记录

2026-08-27 已按 WP0–WP6 完成切换。最终交付包括：Project-scoped Session evidence 与本地增量
checkpoint、冻结且可 review 的 AdoptionPlan、可恢复幂等 saga、服务端 finalized receipt 后的本地 CAS、
`/project` 与 `/adopt` 共用的 Project Binding ticket/manifest/applier，以及 `/oc`、`/runner`、`/project`、
`/adopt` 四个 Agent 内入口。

旧 `oc join`、旧 project context writer/materialize、tracked rules degrade 与 Activity 正文链已退出生产路径。
全新账户 journey 证明：用户只在一次 curl bootstrap 时登录并感知 OC Client；此后 Agent 的 MCP stdio
bridge 自行读取 Client 私有 endpoint/credential，无 PATH、shell profile、token 或人工 CLI 前置步骤。

运行证据由以下 gate 覆盖：`agent_interface_gate.py offline`、clean-account bootstrap journey、Project
Binding fault injection、Adoption contract/saga、Session append/rotate/truncate/rewrite、Client state migration、
writer zero-match、Activity schema/outbox purge，以及 capability/release deterministic rebuild。
